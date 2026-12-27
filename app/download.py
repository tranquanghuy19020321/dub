import re
import shutil
from pathlib import Path
from urllib.parse import urlparse

from . import config, db, douyin, media


def clean_url(u):
    u = u.strip()
    p = urlparse(u)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError(f"Link không hợp lệ: {u[:100]}")
    if re.fullmatch(r"https?://(www\.|m\.)?youtube\.com/(@[^/?#]+|channel/[^/?#]+|c/[^/?#]+)/?", u):
        u = u.rstrip("/") + "/videos"
    return u


BROWSERS = ("chrome", "edge", "firefox", "brave", "opera", "vivaldi", "chromium")


def cookie_file(path):
    p = Path(path.strip().strip('"'))
    if not p.is_file():
        raise ValueError(f"Không thấy file cookie: {p}")
    return p


def _opts(cookies=None, **kw):
    """cookies: {"browser": ..., "file": ...}. File thắng trình duyệt; không chọn gì thì dùng data/cookies.txt nếu có."""
    o = {"quiet": True, "no_warnings": True, "noprogress": True, "retries": 5, **kw}
    if shutil.which("node"):
        o["js_runtimes"] = {"node": {}}
    c = cookies or {}
    if c.get("file"):
        o["cookiefile"] = str(cookie_file(c["file"]))
    elif c.get("browser"):
        if c["browser"] not in BROWSERS:
            raise ValueError("Trình duyệt không hỗ trợ")
        o["cookiesfrombrowser"] = (c["browser"], None, None, None)
    else:  # mặc định: cookie của cửa sổ đăng nhập, rồi tới data/cookies.txt
        from .login import COOKIES as LOGIN
        f = next((x for x in (LOGIN, config.COOKIES) if x.exists()), None)
        if f:
            o["cookiefile"] = str(f)
    return o


def export_cookies(browser):
    """Chép cookie của trình duyệt đang đăng nhập ra data/cookies.txt."""
    from yt_dlp import YoutubeDL
    if browser not in BROWSERS:
        raise ValueError("Chọn trình duyệt đã đăng nhập trước")
    try:
        with YoutubeDL({"quiet": True, "no_warnings": True, "cookiesfrombrowser": (browser, None, None, None)}) as y:
            jar = y.cookiejar
            if not len(jar):
                raise ValueError(f"Không đọc được cookie nào từ {browser}")
            jar.save(str(config.COOKIES))
            return len(jar)
    except ValueError:
        raise
    except Exception as e:
        raise _err(e) from e


def _err(e):
    s = re.sub(r"\x1b\[[0-9;]*m", "", str(e)).removeprefix("ERROR: ")
    if re.search(r"login|cookies|sign in", s, re.I):
        s = "Trang này đòi đăng nhập: chọn cookie trình duyệt hoặc file cookie rồi thử lại. " + s
    return RuntimeError(s[:600])


def _cookie_broke(cookies, e):
    """Đọc cookie trình duyệt hỏng (Chrome/Edge mới khoá DPAPI): nên tải tiếp không cookie."""
    return bool(cookies and cookies.get("browser") and not cookies.get("file")
                and re.search(r"decrypt|DPAPI|cookie database|could not copy|cookies from", str(e), re.I))


# Nền tảng tìm được theo từ khóa: tiền tố tìm kiếm của yt-dlp
SEARCH = {"youtube": "ytsearch", "shorts": "ytsearch", "bilibili": "bilisearch"}


def preview(url, limit, cookies=None, search=False):
    """search: False, hoặc tên nền tảng để tìm url như từ khóa."""
    try:
        return _preview(url, limit, cookies, search)
    except RuntimeError as e:
        if not _cookie_broke(cookies, e):
            raise
        return _preview(url, limit, None, search)


def _preview(url, limit, cookies, search):
    """Liệt kê video của link/kênh/playlist, không tải. search: url là từ khóa, tìm trên YouTube."""
    from yt_dlp import YoutubeDL
    want = limit
    if search:
        if search is True:
            search = "youtube"
        if search not in SEARCH:
            raise ValueError("Tìm theo từ khóa chỉ có ở YouTube, YouTube Shorts và Bilibili. Nền tảng khác hãy dán link")
        q = " ".join(url.split())[:200]
        if not q:
            raise ValueError("Chưa nhập từ khóa")
        if search == "shorts":  # tìm rộng rồi chỉ giữ video ngắn
            q, limit = q + " #shorts", min(200, limit * 3)
        url = f"{SEARCH[search]}{limit}:{q}"
    else:
        url = clean_url(url)
        if douyin.is_douyin(url) and (aid := douyin.aweme_id(url)):
            a = douyin.detail(aid)
            return douyin.title(a), [douyin.info(a)]
    try:
        with YoutubeDL(_opts(cookies, extract_flat="in_playlist", playlistend=limit)) as y:
            d = y.extract_info(url, download=False)
            entries = list(d["entries"]) if "entries" in d else [d]
    except Exception as e:
        raise _err(e) from e
    out = []
    for e in entries:
        u = e and (e.get("webpage_url") or e.get("url"))
        if u and u.startswith("http"):
            thumbs = e.get("thumbnails") or []
            th = e.get("thumbnail") or (thumbs[-1].get("url") if thumbs else "")
            out.append({"id": f"{e.get('ie_key') or e.get('extractor_key') or ''}:{e.get('id')}", "url": u, "title": e.get("title") or u,
                        "duration": e.get("duration"), "views": e.get("view_count"), "thumb": th or ""})
    if search == "shorts":
        out = [x for x in out if x["duration"] and x["duration"] <= 180]
    return d.get("title") or url, out[:want]


def download(ctx, url, quality, cookies=None):
    try:
        return _download(ctx, url, quality, cookies)
    except RuntimeError as e:
        if not _cookie_broke(cookies, e):
            raise
        ctx.note(f"Không đọc được cookie {cookies['browser']}, tải tiếp không dùng cookie", "wait")
        return _download(ctx, url, quality, None)


def _download_douyin(ctx, aid, quality):
    """yt-dlp đòi cookie mới cho Douyin mà không tự lấy được: gọi thẳng API app (xem douyin.py)."""
    ctx.note("Đang lấy thông tin video từ Douyin…", "wait")
    a = douyin.detail(aid)
    urls = douyin.sources(a, quality)
    t = douyin.title(a)
    path = media.unique(config.DOWNLOADS, f"{ctx.id}-{media.safe_name(t)}", ".mp4")

    def prog(done, total, speed):
        if total:
            ctx.progress(min(0.95, 0.95 * done / total))
            ctx.rate(speed, (total - done) / speed if speed else None)

    try:
        douyin.fetch(urls, path, prog, ctx.check)
    except media.Cancelled:
        raise
    except Exception as e:
        if ctx.cancelled():
            raise media.Cancelled from e
        raise
    return db.add_video(path, t, "raw", media.probe(path), f"https://www.douyin.com/video/{aid}")


def _download(ctx, url, quality, cookies):
    from yt_dlp import YoutubeDL
    url = clean_url(url)
    ctx.step("Tải video", 0)
    if douyin.is_douyin(url) and (aid := douyin.aweme_id(url)):
        return _download_douyin(ctx, aid, quality)

    def hook(d):
        ctx.check()
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if total:
            ctx.progress(min(0.95, 0.95 * d.get("downloaded_bytes", 0) / total))
        if d.get("status") == "downloading":
            ctx.rate(d.get("speed"), d.get("eta"))

    # Tiền tố = mã job nên không bao giờ đè file khác
    tpl = str(config.DOWNLOADS / f"{ctx.id}-%(title).80B.%(ext)s")
    fmt = f"bv*[height<={quality}][vcodec^=avc1]+ba[ext=m4a]/bv*[height<={quality}]+ba/b[height<={quality}]/b"
    ctx.note(f"Đang lấy thông tin video từ {urlparse(url).hostname}…", "wait")
    try:
        with YoutubeDL(_opts(cookies, outtmpl=tpl, format=fmt, merge_output_format="mp4", noplaylist=True, playlist_items="1",
                             windowsfilenames=True, progress_hooks=[hook])) as y:
            d = y.extract_info(url, download=True)
            if "entries" in d:
                d = next(e for e in d["entries"] if e)
            path = Path(d["requested_downloads"][0]["filepath"])
    except Exception as e:
        if ctx.cancelled():
            raise media.Cancelled from e
        raise _err(e) from e
    return db.add_video(path, d.get("title") or path.stem, "raw", media.probe(path), d.get("webpage_url") or url)
