"""Đăng nhập nền tảng: mở Edge/Chrome với hồ sơ riêng của app, đọc cookie qua DevTools.

Đọc qua DevTools nên không vướng mã hoá DPAPI của Chrome/Edge. Cookie của hồ sơ này
được chép ra data/login_cookies.txt cho yt-dlp, 2 giây một lần khi cửa sổ còn mở.
"""
import json
import logging
import os
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

from . import config

log = logging.getLogger("dub_studio")
PROFILE = config.DATA / "browser"
COOKIES = config.DATA / "login_cookies.txt"

# key: (tên, trang đăng nhập, miền, cookie chứng tỏ đã đăng nhập, cần đăng nhập không)
# Cookie rỗng: không đoán được nên báo "chưa rõ" khi có cookie của miền đó.
PLATFORMS = {
    "douyin": ("Douyin", "https://www.douyin.com/", "douyin.com", ("sessionid",), True),
    "bilibili": ("Bilibili", "https://passport.bilibili.com/login", "bilibili.com", ("SESSDATA",), True),
    "xiaohongshu": ("Xiaohongshu", "https://www.xiaohongshu.com/explore", "xiaohongshu.com", (), True),
    "tiktok": ("TikTok", "https://www.tiktok.com/login", "tiktok.com", ("sessionid",), False),
    "youtube": ("YouTube", "https://accounts.google.com/ServiceLogin?service=youtube&continue=https%3A%2F%2Fwww.youtube.com%2F",
                "youtube.com", ("LOGIN_INFO", "SAPISID", "__Secure-3PSID"), True),
    "facebook": ("Facebook", "https://www.facebook.com/login", "facebook.com", ("c_user",), True),
    "instagram": ("Instagram", "https://www.instagram.com/accounts/login/", "instagram.com", ("sessionid",), True),
}

_lock = threading.Lock()
_proc: subprocess.Popen | None = None
_port = 0


def browser_exe():
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        for rel in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
            if base and (p := Path(base) / rel).is_file():
                return p
    raise RuntimeError("Không thấy Edge hay Chrome trên máy để mở trang đăng nhập")


def is_open():
    return _proc is not None and _proc.poll() is None


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _launch(url, headless=False):
    port = _free_port()
    args = [str(browser_exe()), f"--user-data-dir={PROFILE}", f"--remote-debugging-port={port}", "--remote-allow-origins=http://127.0.0.1",
            "--no-first-run", "--no-default-browser-check"]
    if headless:
        args += ["--headless=new", "--disable-gpu"]
    p = subprocess.Popen([*args, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        if p.poll() is not None:
            raise RuntimeError("Trình duyệt tắt ngay khi mở. Đóng cửa sổ đăng nhập cũ của app rồi thử lại")
        try:
            _ws(port)
            return p, port
        except OSError:
            time.sleep(0.15)
    p.kill()
    raise RuntimeError("Trình duyệt không trả lời")


def _ws(port):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2) as r:
        return json.load(r)["webSocketDebuggerUrl"]


def _cdp(port, *calls):
    """Gọi lần lượt các lệnh DevTools mức trình duyệt, trả kết quả từng lệnh."""
    from websockets.sync.client import connect
    out = []
    with connect(_ws(port), max_size=None, open_timeout=5) as ws:
        for i, (method, params) in enumerate(calls, 1):
            ws.send(json.dumps({"id": i, "method": method, "params": params}))
            while True:
                m = json.loads(ws.recv(timeout=10))
                if m.get("id") == i:
                    if "error" in m:
                        raise RuntimeError(m["error"].get("message", "Lỗi DevTools"))
                    out.append(m.get("result", {}))
                    break
    return out


def _save(cookies):
    lines = ["# Netscape HTTP Cookie File", "# Dub Studio: cookie của cửa sổ đăng nhập, đừng gửi cho ai", ""]
    for c in cookies:
        d = c["domain"]
        exp = 0 if c.get("session") or c.get("expires", -1) < 0 else int(c["expires"])
        lines.append("\t".join([("#HttpOnly_" if c.get("httpOnly") else "") + d, "TRUE" if d.startswith(".") else "FALSE",
                                c.get("path") or "/", "TRUE" if c.get("secure") else "FALSE", str(exp), c["name"], c["value"]]))
    tmp = COOKIES.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(COOKIES)


def _snapshot(port):
    _save(_cdp(port, ("Storage.getCookies", {}))[0]["cookies"])


def _watch(p, port):
    global _proc
    while p.poll() is None:
        try:
            _snapshot(port)
        except Exception:
            pass  # đang đóng cửa sổ: giữ bản chép lần trước
        time.sleep(2)
    with _lock:
        if _proc is p:
            _proc = None
    log.info("Đã đóng cửa sổ đăng nhập, cookie đã lưu")


def login(key):
    global _proc, _port
    url = PLATFORMS[key][1]
    with _lock:
        if is_open():
            _cdp(_port, ("Target.createTarget", {"url": url}))  # cửa sổ đã mở: thêm tab
            return
        PROFILE.mkdir(parents=True, exist_ok=True)
        _proc, _port = _launch(url)
        threading.Thread(target=_watch, args=(_proc, _port), daemon=True).start()


def _with_browser(fn):
    """Chạy fn(port) trên cửa sổ đang mở, hoặc mở ngầm hồ sơ một lát."""
    with _lock:
        if is_open():
            return fn(_port)
        if not PROFILE.exists():
            return None
        p, port = _launch("about:blank", headless=True)
        try:
            return fn(port)
        finally:
            close(p, port)


def close(p, port):
    """Đóng êm để trình duyệt kịp ghi cookie xuống đĩa; kill thì mất thay đổi."""
    try:
        _cdp(port, ("Browser.close", {}))
    except Exception:
        pass  # trình duyệt tắt trước khi kịp trả lời
    try:
        p.wait(15)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait(5)


def refresh():
    _with_browser(_snapshot)


def logout(key):
    dom = PLATFORMS[key][2]

    def drop(port):
        cs = _cdp(port, ("Storage.getCookies", {}))[0]["cookies"]
        keep = [c for c in cs if not _match(c["domain"], dom)]
        params = [{k: c[k] for k in ("name", "value", "domain", "path", "secure", "httpOnly", "sameSite", "expires") if k in c and not (k == "expires" and c.get("session"))} for c in keep]
        _cdp(port, ("Storage.clearCookies", {}), ("Storage.setCookies", {"cookies": params}))
        _save(keep)
    _with_browser(drop)


def _match(domain, dom):
    d = domain.lstrip(".")
    return d == dom or d.endswith("." + dom)


def _read():
    """[(miền, tên, hết hạn)] từ file đã chép."""
    if not COOKIES.exists():
        return []
    out = []
    for line in COOKIES.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("#HttpOnly_"):
            line = line[len("#HttpOnly_"):]
        elif line.startswith("#") or not line.strip():
            continue
        f = line.split("\t")
        if len(f) == 7:
            out.append((f[0], f[5], int(f[4]) if f[4].isdigit() else 0))
    return out


def status():
    now, cs, opened = time.time(), _read(), is_open()
    items = {}
    for key, (name, _, dom, auth, need) in PLATFORMS.items():
        mine = [(n, e) for d, n, e in cs if _match(d, dom) and (e == 0 or e > now)]
        if auth and any(n in auth for n, _ in mine):
            st = "ok"
        elif opened:
            st = "open"
        elif not auth and mine:
            st = "unknown"
        else:
            st = "no" if need else "free"
        items[key] = {"name": name, "status": st}
    return {"open": opened, "items": items}
