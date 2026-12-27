"""Hàng đợi bền trong SQLite, hai luồng: tải (mạng) và xử lý (GPU)."""
import json
import logging
import threading
import time
from collections import deque

from . import db, download, media, render
from .settings import RenderSettings

log = logging.getLogger("dub_studio")
LANES = {"net": ("download",), "gpu": ("analyze", "render", "split")}
_cancel: dict[int, threading.Event] = {}
_wake = {k: threading.Event() for k in LANES}
CHANNEL_EVERY = 30 * 60
LOG_EVERY = 15  # giây giữa hai dòng nhật ký của cùng một bước

# Cho khay tiến trình. Chỉ giữ trong bộ nhớ, tắt app là hết.
activity = deque(maxlen=200)  # [giờ, loại, chữ]
eta: dict[int, dict] = {}  # job -> {"left": giây còn lại của bước này, "last": bước cuối hay không}
batch: set[int] = set()  # các việc GPU thuộc đợt hiện tại; đợt mới bắt đầu khi hàng đợi đã trống


def note(text, kind=""):
    activity.append([time.time(), kind, text])


def human(sec):
    return f"{round(sec)}s" if sec < 90 else f"{round(sec / 60)} phút" if sec < 5400 else f"{sec / 3600:.1f} giờ"


def _join_batch(jid, type_):
    if type_ not in LANES["gpu"]:
        return
    q = ",".join("?" * len(LANES["gpu"]))
    if not db.one(f"SELECT 1 FROM jobs WHERE id<>? AND status IN('queued','running') AND type IN({q})", jid, *LANES["gpu"]):
        batch.clear()
    batch.add(jid)


class Ctx:
    def __init__(self, jid):
        self.id, self.event, self._last = jid, _cancel.setdefault(jid, threading.Event()), 0.0
        self.name, self._logged, self._key, self._marks = "", 0.0, None, deque()

    def cancelled(self):
        return self.event.is_set()

    def check(self):
        if self.event.is_set():
            raise media.Cancelled

    def step(self, name, p):
        self.check()
        db.run("UPDATE jobs SET step=?, progress=? WHERE id=?", name, p, self.id)
        self.name, self._logged, self._key = name, time.monotonic(), None
        eta.pop(self.id, None)
        note(name)

    def progress(self, p):
        if time.monotonic() - self._last > 0.4:
            self._last = time.monotonic()
            db.run("UPDATE jobs SET progress=? WHERE id=?", p, self.id)

    def note(self, text, kind=""):
        note(text, kind)

    def rate(self, speed, left):
        """Tốc độ tải (byte/giây) và số giây còn lại, yt-dlp báo."""
        if left is not None:
            eta[self.id] = {"left": left, "last": True, "speed": speed or 0}

    def span(self, a, b, seconds=None):
        """seconds: độ dài media của bước này, để nhật ký ghi được tốc độ."""
        def f(p):
            self.progress(a + (b - a) * p)
            self._estimate((self.name, a, b), p, seconds)
        return f

    def _estimate(self, key, p, seconds):
        now, m = time.monotonic(), self._marks
        if key != self._key or (m and p < m[-1][1]):
            self._key = key
            m.clear()
        if m and now - m[-1][0] < 0.4:
            return
        m.append((now, p))
        while now - m[0][0] > 30:  # tốc độ của 30 giây gần nhất
            if len(m) <= 2:
                break
            m.popleft()
        dt, dp = now - m[0][0], p - m[0][1]
        if dt < 3 or dp <= 0:
            return
        left = (1 - p) * dt / dp
        eta[self.id] = {"left": left, "last": key[2] >= 0.95}
        if now - self._logged >= LOG_EVERY:
            self._logged = now
            done = f"{p * seconds:.0f}/{seconds:.0f} giây · {dp * seconds / dt:.1f}x thời gian thực" if seconds else f"{p:.0%}"
            note(f"{self.name} {done} · còn ~{human(left)}", "wait")


def add(type_, title, params):
    jid, _ = db.run("INSERT INTO jobs(type,title,params,created) VALUES(?,?,?,?)", type_, title, json.dumps(params), time.time())
    _join_batch(jid, type_)
    _wake[next(k for k, t in LANES.items() if type_ in t)].set()
    return jid


def cancel(jid):
    # Bật cờ trước rồi mới đổi trạng thái: luồng xử lý có vừa nhận việc thì cũng thấy lệnh huỷ
    _cancel.setdefault(jid, threading.Event()).set()
    db.run("UPDATE jobs SET status='cancelled' WHERE id=? AND status='queued'", jid)


def retry(jid):
    j = db.one("SELECT status,type FROM jobs WHERE id=?", jid)
    if not j or j["status"] not in ("error", "cancelled"):
        return 0
    _cancel.pop(jid, None)
    _, n = db.run("UPDATE jobs SET status='queued',progress=0,step='',message='' WHERE id=? AND status IN('error','cancelled')", jid)
    if n:
        _join_batch(jid, j["type"])
    for e in _wake.values():
        e.set()
    return n


def _do(ctx, j):
    p = json.loads(j["params"])
    if j["type"] == "download":
        vid = download.download(ctx, p["url"], p["quality"], p.get("cookies"))
        v = db.video(vid)
        db.run("UPDATE jobs SET title=? WHERE id=?", v["title"], ctx.id)
        if p.get("settings"):
            add("render", v["title"], {"video": vid, "settings": p["settings"]})
        return "Đã vào thư viện"
    v = db.video(p["video"])
    if j["type"] == "split":
        return render.split(ctx, v, p["seconds"])
    s = RenderSettings(**p["settings"])
    if j["type"] == "analyze":
        t = render.transcribe(ctx, v, s, p.get("fresh", False))
        return f"{len(t['cues'])} câu ({t['lang']}). Sang tab Phụ đề: tải SRT gốc đem đi dịch, rồi nhập SRT bản dịch"
    return render.render(ctx, v, s, p.get("fresh", False))


def _worker(lane):
    types = LANES[lane]
    q = f"SELECT * FROM jobs WHERE status='queued' AND type IN({','.join('?' * len(types))}) ORDER BY id LIMIT 1"
    while True:
        _wake[lane].clear()
        j = db.one(q, *types)
        if not j:
            _wake[lane].wait(5)
            continue
        if not db.run("UPDATE jobs SET status='running' WHERE id=? AND status='queued'", j["id"])[1]:
            continue
        status, msg = "done", ""
        note(f"Bắt đầu: {j['title']}", "start")
        try:
            ctx = Ctx(j["id"])
            ctx.check()
            msg = _do(ctx, j)
        except media.Cancelled:
            status = "cancelled"
        except Exception as e:
            log.exception("Job %s lỗi", j["id"])
            status, msg = "error", str(e) or type(e).__name__
        _cancel.pop(j["id"], None)
        db.run("UPDATE jobs SET status=?, message=?, step='', progress=CASE WHEN ?='done' THEN 1 ELSE progress END WHERE id=?",
               status, msg, status, j["id"])
        eta.pop(j["id"], None)
        note({"done": "Xong", "error": "Lỗi", "cancelled": "Đã huỷ"}[status] + f": {j['title']}" + (f" → {msg[:300]}" if msg else ""), status)


# ---------- theo dõi kênh ----------
def diff_channel(seen, items):
    """Video chưa thấy, theo thứ tự cũ → mới (kênh liệt kê mới trước)."""
    known = set(seen)
    return [x for x in reversed(items) if x["id"] not in known]


channel_lock = threading.Lock()


def check_channel(cid):
    with channel_lock:
        c = db.one("SELECT * FROM channels WHERE id=?", cid)
        if not c:
            return
        try:
            _, items = download.preview(c["url"], 20)
            seen = json.loads(c["seen"])
            new = diff_channel(seen, items)
            pending = json.loads(c["pending"]) + new
            # Tự động mà mẫu đã bị xoá thì báo lỗi, giữ video ở mục chờ
            settings = db.preset(c["preset"]) if c["auto"] else None
            err = "Mẫu render không còn, chọn lại mẫu" if c["auto"] and not settings else ""
            if settings:
                for x in pending:
                    add("download", x["title"], {"url": x["url"], "quality": 1080, "settings": settings})
                pending = []
            db.run("UPDATE channels SET seen=?,pending=?,checked=?,error=? WHERE id=?",
                   json.dumps((seen + [x["id"] for x in new])[-1000:]), json.dumps(pending), time.time(), err, cid)
        except Exception as e:
            db.run("UPDATE channels SET checked=?,error=? WHERE id=?", time.time(), str(e)[:300], cid)


def _scheduler():
    while True:
        for c in db.rows("SELECT id FROM channels WHERE checked < ?", time.time() - CHANNEL_EVERY):
            check_channel(c["id"])
        time.sleep(60)


def start():
    db.run("UPDATE jobs SET status='error',message='App bị tắt giữa chừng, bấm Chạy lại' WHERE status='running'")
    batch.update(j["id"] for j in db.rows("SELECT id,type FROM jobs WHERE status='queued'") if j["type"] in LANES["gpu"])
    for lane in LANES:
        threading.Thread(target=_worker, args=(lane,), daemon=True).start()
    threading.Thread(target=_scheduler, daemon=True).start()
