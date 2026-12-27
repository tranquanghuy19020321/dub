import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from . import config, db, download, hw, jobs, login, media, monitor, render, speech, subtitles
from .settings import RenderSettings


@asynccontextmanager
async def lifespan(_):
    jobs.start()
    # Ghi sức máy vào log để biết máy này chạy bước nào bằng gì; nạp PyTorch mất vài giây nên làm ở luồng riêng
    threading.Thread(target=lambda: logging.getLogger("dub_studio").info("Máy: %s", hw.describe()), daemon=True).start()
    yield


STARTED = time.time()
app = FastAPI(title="Dub Studio", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
HOSTS = {f"127.0.0.1:{config.PORT}", f"localhost:{config.PORT}"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
ASSET_EXT = {"clip": VIDEO_EXT, "music": {".mp3", ".m4a", ".wav", ".aac", ".ogg", ".flac"}, "logo": {".png", ".jpg", ".jpeg", ".webp"}}


@app.middleware("http")
async def local_only(req: Request, call_next):
    """Chặn trang web lạ điều khiển app (CSRF, DNS rebinding)."""
    origin = req.headers.get("origin")
    if req.headers.get("host") not in HOSTS or (origin and origin.removeprefix("http://") not in HOSTS) \
            or (req.method != "GET" and req.headers.get("sec-fetch-site", "same-origin") != "same-origin"):
        return JSONResponse({"detail": "Bị chặn"}, 403)
    r = await call_next(req)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers.setdefault("Cache-Control", "no-cache")
    return r


@app.exception_handler(ValueError)
@app.exception_handler(RuntimeError)
async def _bad(_, e):
    return JSONResponse({"detail": str(e)}, 400)


def _busy(vid):
    return any(json.loads(j["params"]).get("video") == vid for j in db.rows("SELECT params FROM jobs WHERE status IN('queued','running')"))


# ---------- chung ----------
@app.get("/api/meta")
async def meta():
    try:
        voices = await speech.voices()
    except Exception:
        logging.getLogger("dub_studio").warning("Không tải được danh sách giọng")
        voices = [*speech.local_voices(), {"id": "vi-VN-HoaiMyNeural", "gender": "Nữ"}, {"id": "vi-VN-NamMinhNeural", "gender": "Nam"}]
    return {"langs": {k: {"name": n, "voice": p} for k, (n, _, p) in config.LANGS.items()}, "voices": voices,
            "defaults": RenderSettings().model_dump(), "outputs": str(config.OUTPUTS), "started": STARTED}


class FolderIn(BaseModel):
    dir: str = ""


@app.post("/api/open-outputs")
def open_outputs(b: FolderIn | None = None):
    p = Path(b.dir) if b and b.dir else config.OUTPUTS
    if not p.is_dir():  # chỉ mở thư mục, không bao giờ chạy file
        raise ValueError("Thư mục lưu chưa có, render một video trước đã")
    os.startfile(p)


_PICK = ("import sys,tkinter as t;from tkinter import filedialog as f;sys.stdout.reconfigure(encoding='utf-8');"
         "r=t.Tk();r.withdraw();r.attributes('-topmost',1);print(f.askdirectory(parent=r,title='Chọn thư mục lưu'))")


@app.post("/api/pick-folder")
def pick_folder():
    r = subprocess.run([sys.executable, "-I", "-c", _PICK], capture_output=True, creationflags=media.NO_WINDOW)
    if r.returncode:
        raise ValueError("Không mở được cửa sổ chọn thư mục, hãy gõ đường dẫn")
    p = r.stdout.decode("utf-8").strip()
    return {"dir": str(Path(p)) if p else ""}


# ---------- tải ----------
class CookieIn(BaseModel):
    browser: str = ""
    file: str = Field("", max_length=1000)


class PreviewIn(BaseModel):
    url: str = Field(max_length=2000)
    limit: int = Field(30, ge=1, le=200)
    search: str = ""  # tên nền tảng: url là từ khóa tìm trên đó
    cookies: CookieIn | None = None


@app.post("/api/preview")
def api_preview(b: PreviewIn):
    title, items = download.preview(b.url, b.limit, b.cookies and b.cookies.model_dump(), b.search or False)
    return {"title": title, "items": items}


def _platform(key):
    if key not in login.PLATFORMS:
        raise HTTPException(404, "Không có nền tảng này")
    return key


@app.get("/api/platforms")
def platforms():
    return login.status()


@app.post("/api/platforms/refresh")
def platforms_refresh():
    login.refresh()
    return login.status()


@app.post("/api/platforms/{key}/login")
def platform_login(key: str):
    login.login(_platform(key))
    return login.status()


@app.post("/api/platforms/{key}/logout")
def platform_logout(key: str):
    login.logout(_platform(key))
    return login.status()


class BrowserIn(BaseModel):
    browser: str


@app.post("/api/cookies/export")
def api_export_cookies(b: BrowserIn):
    return {"count": download.export_cookies(b.browser), "file": str(config.COOKIES)}


class Item(BaseModel):
    url: str
    title: str = ""


class DownloadIn(BaseModel):
    items: Annotated[list[Item], Field(min_length=1, max_length=200)]
    quality: int = Field(1080, ge=144, le=4320)
    settings: RenderSettings | None = None
    cookies: CookieIn | None = None


@app.post("/api/download")
def api_download(b: DownloadIn):
    s = b.settings.model_dump() if b.settings else None
    c = b.cookies.model_dump() if b.cookies else None
    if c and c["file"]:
        download.cookie_file(c["file"])  # báo sai đường dẫn ngay, không đợi tới lúc tải
    todo = [(x.title or x.url, {"url": download.clean_url(x.url), "quality": b.quality, "settings": s, "cookies": c}) for x in b.items]
    for title, p in todo:
        jobs.add("download", title, p)


async def _receive(req: Request, path: Path):
    part = path.with_name(path.name + ".part")
    try:
        with part.open("wb") as f:
            async for chunk in req.stream():
                await run_in_threadpool(f.write, chunk)
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)


@app.post("/api/upload")
async def upload(req: Request, kind: str, name: str):
    name = Path(name.replace("\\", "/")).name
    ext = Path(name).suffix.lower()
    stem = media.safe_name(Path(name).stem)
    if kind == "video":
        if ext not in VIDEO_EXT:
            raise ValueError("Chỉ nhận file video: " + ", ".join(sorted(VIDEO_EXT)))
        path = media.unique(config.DOWNLOADS, stem, ext)
        await _receive(req, path)
        try:
            info = await run_in_threadpool(media.probe, path)
        except ValueError:
            path.unlink()
            raise
        return {"id": db.add_video(path, stem, "raw", info, "upload")}
    if ext not in ASSET_EXT.get(kind, ()):
        raise ValueError("Loại file không hỗ trợ")
    path = media.unique(config.ASSETS, stem, ext)
    await _receive(req, path)
    if kind == "clip":
        try:
            await run_in_threadpool(media.probe, path)
        except ValueError:
            path.unlink()
            raise
    return {"name": path.name}


# ---------- nhạc, logo, intro/outro ----------
@app.get("/api/assets")
def assets():
    files = sorted(p.name for p in config.ASSETS.iterdir() if p.is_file())
    return {k: [n for n in files if Path(n).suffix.lower() in ext] for k, ext in ASSET_EXT.items()}


def _asset(name):
    if not any(name in x for x in assets().values()):
        raise HTTPException(404, "Không tìm thấy file")
    return config.ASSETS / name


@app.get("/api/assets/{name}")
def asset_file(name: str):
    return FileResponse(_asset(name))


@app.delete("/api/assets/{name}")
def delete_asset(name: str):
    p = _asset(name)
    keys = ("music", "logo", "intro", "outro")
    for j in db.rows("SELECT params FROM jobs WHERE status IN('queued','running')"):
        s = json.loads(j["params"]).get("settings") or {}
        if any(s.get(k) == name for k in keys):
            raise ValueError("File đang được dùng trong hàng đợi")
    for preset, s in presets().items():
        if any(s.get(k) == name for k in keys):
            raise ValueError(f"Mẫu “{preset}” đang dùng file này")
    p.unlink()


class AudioFrom(BaseModel):
    video: int


@app.post("/api/assets/from-video")
def audio_from_video(b: AudioFrom):
    v = db.video(b.video)
    if not v["has_audio"]:
        raise ValueError("Video này không có tiếng")
    p = media.unique(config.ASSETS, media.safe_name(v["title"], 60), ".m4a")
    tmp = config.WORK / f"music{v['id']}.m4a"
    try:
        media.ffmpeg(["-i", v["path"], "-map", "0:a:0", "-vn", "-c:a", "aac", "-b:a", "192k", tmp])
        tmp.replace(p)
    finally:
        tmp.unlink(missing_ok=True)
    return {"name": p.name}


# ---------- thư viện ----------
@app.get("/api/videos")
def videos():
    return db.rows("SELECT id,title,kind,duration,width,height,has_audio,created FROM videos ORDER BY id DESC")


@app.get("/api/videos/{vid}/file")
def video_file(vid: int):
    p = db.video(vid)["path"]
    if not Path(p).exists():
        raise HTTPException(404, "File không còn trên máy")
    return FileResponse(p)


@app.get("/api/videos/{vid}/frame")
def frame(vid: int):
    v = db.video(vid)
    p = render.work_dir(vid) / "frame.jpg"
    if not p.exists():
        with tempfile.TemporaryDirectory(dir=config.WORK) as t:
            media.ffmpeg(["-ss", f"{v['duration'] * 0.3:.2f}", "-i", v["path"], "-frames:v", "1", "-vf", "scale=480:-2", f"{t}/f.jpg"])
            try:
                os.replace(f"{t}/f.jpg", p)
            except PermissionError:  # yêu cầu khác vừa tạo xong cùng ảnh này
                if not p.exists():
                    raise
    return FileResponse(p, headers={"Cache-Control": "max-age=3600"})


@app.delete("/api/videos/{vid}")
def delete_video(vid: int):
    if _busy(vid):
        raise ValueError("Video đang nằm trong hàng đợi")
    p = Path(db.video(vid)["path"])
    ours = p.resolve().is_relative_to(config.DATA.resolve())
    if ours:
        p.unlink(missing_ok=True)
    db.run("DELETE FROM videos WHERE id=?", vid)
    return {"deleted": ours}


# ---------- xử lý ----------
class LangVoice(BaseModel):
    lang: str
    voice: str


class RenderIn(BaseModel):
    videos: Annotated[list[int], Field(min_length=1, max_length=500)]
    settings: RenderSettings
    langs: Annotated[list[LangVoice], Field(max_length=12)] = []  # mỗi ngôn ngữ ra một video; rỗng: theo settings
    analyze_only: bool = False
    fresh: bool = False


@app.post("/api/render")
def api_render(b: RenderIn):
    vs = [db.video(i) for i in b.videos]
    base = b.settings.model_dump()
    try:
        todo = [RenderSettings(**{**base, "target_lang": x.lang, "voice": x.voice}) for x in b.langs] or [b.settings]
    except ValidationError as e:
        raise ValueError("Ngôn ngữ hoặc giọng đọc không hợp lệ") from e
    if b.analyze_only:  # bán tự động: chỉ nghe lấy lời gốc, mỗi video một lần dù chọn nhiều ngôn ngữ
        for v in vs:
            jobs.add("analyze", v["title"], {"video": v["id"], "settings": b.settings.model_dump(), "fresh": b.fresh})
        return
    for v in vs:
        render.trimmed(v, b.settings)
    for v in vs:
        for s in todo:
            jobs.add("analyze" if b.analyze_only else "render", v["title"] + (f" [{s.target_lang}]" if len(todo) > 1 else ""),
                     {"video": v["id"], "settings": s.model_dump(), "fresh": b.fresh})


class SplitIn(BaseModel):
    video: int
    seconds: int = Field(ge=5, le=3600)


@app.post("/api/split")
def api_split(b: SplitIn):
    jobs.add("split", db.video(b.video)["title"], b.model_dump())


@app.get("/api/jobs")
def list_jobs():
    return db.rows("SELECT id,type,title,status,step,progress,message,created FROM jobs ORDER BY id DESC LIMIT 300")


@app.get("/api/progress")
def progress():
    return {"usage": monitor.history(), "eta": dict(jobs.eta), "batch": sorted(jobs.batch), "log": list(jobs.activity)}


@app.post("/api/jobs/clear")
def clear_jobs(type: str = ""):
    if type:
        db.run("DELETE FROM jobs WHERE status IN('done','error','cancelled') AND type=?", type)
    else:
        db.run("DELETE FROM jobs WHERE status IN('done','error','cancelled')")


@app.delete("/api/jobs/{jid}")
def delete_job(jid: int):
    if not db.run("DELETE FROM jobs WHERE id=? AND status IN('done','error','cancelled')", jid)[1]:
        raise ValueError("Việc đang chạy hoặc đang chờ: huỷ trước đã")


@app.post("/api/jobs/{jid}/cancel")
def cancel_job(jid: int):
    j = db.one("SELECT status FROM jobs WHERE id=?", jid)
    if j and j["status"] in ("queued", "running"):
        jobs.cancel(jid)


@app.post("/api/jobs/{jid}/retry")
def retry_job(jid: int):
    if not jobs.retry(jid):
        raise ValueError("Chỉ chạy lại được việc lỗi hoặc đã huỷ")


# ---------- phụ đề ----------
class Cue(BaseModel):
    start: float = Field(ge=0, le=360000)
    end: float = Field(ge=0, le=360000)
    src: str = Field("", max_length=2000)
    text: str = Field("", max_length=2000)


class CuesIn(BaseModel):
    cues: Annotated[list[Cue], Field(min_length=1, max_length=20000)]


def _lang(lang):
    if lang not in config.LANGS:
        raise ValueError("Ngôn ngữ không hỗ trợ")
    return lang


@app.get("/api/videos/{vid}/cues/{lang}")
def get_cues(vid: int, lang: str):
    db.video(vid)
    d, t = render.load_cues(vid, _lang(lang)), render.transcript(vid)
    src = {"src_lang": t["lang"] if t else None, "src_count": len(t["cues"]) if t else 0}
    if d:
        return {**d, **src, "draft": False}
    # Chưa có bản dịch: hiện lời gốc, cột dịch để trống
    return {"edited": False, "cues": [{**c, "text": ""} for c in t["cues"]] if t else [], **src, "draft": True}


@app.put("/api/videos/{vid}/cues/{lang}")
def put_cues(vid: int, lang: str, b: CuesIn):
    db.video(vid)
    cues = sorted((c.model_dump() for c in b.cues), key=lambda c: c["start"])
    for i, c in enumerate(cues, 1):
        if c["end"] <= c["start"]:
            raise ValueError(f"Câu {i}: giờ kết thúc phải sau giờ bắt đầu")
    render.save_cues(vid, _lang(lang), cues)


@app.put("/api/videos/{vid}/srt/{lang}")
async def put_srt(vid: int, lang: str, req: Request):
    db.video(vid)
    cues = subtitles.from_srt((await req.body()).decode("utf-8", "replace"))
    # Bản dịch của chính SRT gốc (cùng số câu): giữ lời gốc để còn so
    t = render.transcript(vid)
    if t and len(t["cues"]) == len(cues):
        cues = [{**c, "src": o["src"]} for c, o in zip(cues, t["cues"])]
    render.save_cues(vid, _lang(lang), cues)
    return {"count": len(cues), "matched": bool(t and len(t["cues"]) == len(cues))}


@app.get("/api/videos/{vid}/srt-src")
def get_src_srt(vid: int):
    """Lời gốc ra SRT để đem đi dịch ở nơi khác."""
    v, t = db.video(vid), render.transcript(vid)
    if not t:
        raise HTTPException(404, "Chưa nghe lời gốc. Vào tab Render, chọn Bán tự động rồi Nghe lấy SRT")
    name = quote(f"{media.safe_name(v['title'], 60)}.{t['lang']}.srt")
    return PlainTextResponse(subtitles.to_srt([{**c, "text": c["src"]} for c in t["cues"]]),
                             headers={"Content-Disposition": f"attachment; filename=\"video{vid}.{t['lang']}.srt\"; filename*=UTF-8''{name}"})


@app.get("/api/videos/{vid}/srt/{lang}")
def get_srt(vid: int, lang: str):
    d = render.load_cues(vid, _lang(lang))
    if not d:
        raise HTTPException(404, "Chưa có phụ đề")
    return PlainTextResponse(subtitles.to_srt(d["cues"]), headers={"Content-Disposition": f'attachment; filename="video{vid}.{lang}.srt"'})


# ---------- mẫu, giọng ----------
class PresetIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    settings: RenderSettings


class PresetName(BaseModel):
    name: str


@app.get("/api/presets")
def presets():
    return {r["name"]: json.loads(r["settings"]) for r in db.rows("SELECT * FROM presets ORDER BY name")}


@app.post("/api/presets")
def save_preset(b: PresetIn):
    db.run("INSERT OR REPLACE INTO presets VALUES(?,?)", b.name, b.settings.model_dump_json())


@app.post("/api/presets/delete")
def delete_preset(b: PresetName):
    db.run("DELETE FROM presets WHERE name=?", b.name)


class TtsIn(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    voice: str = Field(pattern=r"^[A-Za-z0-9-]+$")
    rate: int = Field(0, ge=-50, le=100)


@app.post("/api/tts")
def api_tts(b: TtsIn):
    with tempfile.TemporaryDirectory(dir=config.WORK) as t:
        p = speech.tts_files([b.text], b.voice, b.rate, Path(t), lambda _: None, lambda: None)[0]
        if not p.exists():
            raise ValueError("Không có chữ nào để đọc")
        return Response(p.read_bytes(), media_type="audio/wav" if p.suffix == ".wav" else "audio/mpeg")


# ---------- kênh ----------
class ChannelIn(BaseModel):
    url: str
    preset: str = ""
    auto: bool = False


def _check_auto(b):
    if b.auto and not db.preset(b.preset):
        raise ValueError("Muốn tự động thì phải chọn một mẫu render")


@app.get("/api/channels")
def channels():
    out = []
    for c in db.rows("SELECT * FROM channels ORDER BY id DESC"):
        c.pop("seen")
        out.append({**c, "pending": json.loads(c["pending"])})
    return out


@app.post("/api/channels")
def add_channel(b: ChannelIn):
    _check_auto(b)
    url = download.clean_url(b.url)
    if db.one("SELECT id FROM channels WHERE url=?", url):
        raise ValueError("Đang theo dõi kênh này rồi")
    title, items = download.preview(url, 20)
    if not items:
        raise ValueError("Không đọc được video nào từ kênh này")
    db.run("INSERT INTO channels(url,title,seen,pending,auto,preset,checked) VALUES(?,?,?,'[]',?,?,?)",
           url, title, json.dumps([x["id"] for x in items]), int(b.auto), b.preset, time.time())


@app.put("/api/channels/{cid}")
def edit_channel(cid: int, b: ChannelIn):
    _check_auto(b)
    db.run("UPDATE channels SET auto=?,preset=? WHERE id=?", int(b.auto), b.preset, cid)


@app.post("/api/channels/{cid}/check")
def check_channel(cid: int):
    jobs.check_channel(cid)


@app.post("/api/channels/{cid}/download")
def download_pending(cid: int):
    with jobs.channel_lock:
        c = db.one("SELECT * FROM channels WHERE id=?", cid)
        if not c:
            raise ValueError("Không tìm thấy kênh")
        for x in json.loads(c["pending"]):
            jobs.add("download", x["title"], {"url": x["url"], "quality": 1080, "settings": None})
        db.run("UPDATE channels SET pending='[]' WHERE id=?", cid)


@app.delete("/api/channels/{cid}")
def delete_channel(cid: int):
    db.run("DELETE FROM channels WHERE id=?", cid)


app.mount("/", StaticFiles(directory=config.ROOT / "web", html=True), name="web")


def main():
    import uvicorn
    logging.basicConfig(level=logging.INFO)
    if not os.environ.get("DUB_STUDIO_NO_BROWSER"):
        threading.Timer(1.5, webbrowser.open, [f"http://127.0.0.1:{config.PORT}"]).start()
    uvicorn.run(app, host="127.0.0.1", port=config.PORT, log_level="warning")


if __name__ == "__main__":
    main()
