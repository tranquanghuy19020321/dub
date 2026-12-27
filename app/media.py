"""Bọc ffmpeg/ffprobe."""
import functools
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Cancelled(Exception):
    pass


def tool(name):
    p = shutil.which(name)
    if not p:
        raise RuntimeError(f"Không tìm thấy {name}. Cài bằng: winget install Gyan.FFmpeg")
    return p


def probe(path):
    r = subprocess.run([tool("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                       capture_output=True, creationflags=NO_WINDOW)
    d = json.loads(r.stdout or b"{}")
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    if not v:
        raise ValueError("File không có hình hoặc bị hỏng")
    w, h = v["width"], v["height"]
    rot = next((s["rotation"] for s in v.get("side_data_list", []) if "rotation" in s), 0)
    if abs(int(rot)) % 180 == 90:
        w, h = h, w
    dur = float(d.get("format", {}).get("duration") or v.get("duration") or 0)
    if dur <= 0:
        raise ValueError("Không đọc được thời lượng video")
    return {"duration": dur, "width": w, "height": h,
            "has_audio": any(s.get("codec_type") == "audio" for s in d["streams"])}


def ffmpeg(args, duration=None, on_progress=None, cancelled=None, cwd=None):
    cmd = [tool("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-v", "error", "-progress", "pipe:1", *map(str, args)]
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, cwd=cwd, creationflags=NO_WINDOW)
        try:
            for line in p.stdout:
                if cancelled and cancelled():
                    raise Cancelled
                m = re.match(rb"out_time_us=(\d+)", line)
                if m and duration and on_progress:
                    on_progress(min(1, int(m[1]) / 1e6 / duration))
            p.wait()
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
            p.stdout.close()
        if p.returncode:
            err.seek(0)
            raise RuntimeError("ffmpeg lỗi: " + err.read().decode("utf-8", "replace")[-1200:])


@functools.cache
def _nvenc():
    """NVENC có chạy được thật không."""
    try:
        ffmpeg(["-f", "lavfi", "-i", "color=s=320x240:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"])
        return True
    except RuntimeError:
        return False


def encoder(quality="balanced"):
    i = ("high", "balanced", "small").index(quality)
    if _nvenc():
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", ("18", "21", "28")[i], "-b:v", "0", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", ("17", "20", "26")[i], "-pix_fmt", "yuv420p"]


def safe_name(s, n=80):
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", s)
    s = re.sub(r"\s+", " ", s)[:n].strip(" .") or "video"
    return "_" + s if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)", s.split(".")[0]) else s


def unique(folder: Path, stem, ext):
    p, i = folder / f"{stem}{ext}", 2
    while p.exists():
        p, i = folder / f"{stem} ({i}){ext}", i + 1
    return p
