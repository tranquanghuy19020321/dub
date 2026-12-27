"""Tách giọng người khỏi nhạc và tiếng động (UVR MDX-Net Inst HQ 3, chạy bằng CPU qua onnxruntime)."""
import hashlib
import subprocess
import urllib.request

import numpy as np

from . import config, media

URL = "https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/UVR-MDX-NET-Inst_HQ_3.onnx"
SHA256 = "317554b07fe1ea5279a77f2b1520a41ea4b93432560c4ffd08792c30fddf9adc"
# Thông số đi kèm model, đổi là hỏng
SR, N, HOP, BINS, FRAMES, GAIN = 44100, 6144, 1024, 3072, 256, 1.022
SIZE = HOP * (FRAMES - 1)  # số mẫu mỗi lần chạy model
EDGE = SR // 4  # hai mép mỗi đoạn kém chính xác nên bỏ đi
STEP = SIZE - 2 * EDGE
WIN = np.hanning(N + 1)[:-1].astype(np.float32)


def model(check):
    p = config.DATA / "models" / "UVR-MDX-NET-Inst_HQ_3.onnx"
    if p.exists():
        return p
    p.parent.mkdir(exist_ok=True)
    part, digest = p.with_suffix(".part"), hashlib.sha256()
    try:
        with urllib.request.urlopen(URL, timeout=30) as r, part.open("wb") as f:
            while chunk := r.read(1 << 18):
                check()
                digest.update(chunk)
                f.write(chunk)
        if digest.hexdigest() != SHA256:
            raise RuntimeError("Model tách giọng tải về bị hỏng, thử chạy lại")
        part.replace(p)
    except OSError as e:
        raise RuntimeError(f"Không tải được model tách giọng (67 MB), kiểm tra mạng rồi chạy lại: {e}") from e
    finally:
        part.unlink(missing_ok=True)
    return p


def _session(path):
    import onnxruntime
    s = onnxruntime.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    return lambda x: s.run(None, {s.get_inputs()[0].name: x})[0]


def _remove_voice(run, x):
    """x: (2, SIZE) mẫu âm thanh. Trả bản không có giọng, cùng kích thước."""
    padded = np.pad(x, ((0, 0), (N // 2, N // 2)), mode="reflect")
    spec = np.fft.rfft(np.lib.stride_tricks.sliding_window_view(padded, N, axis=1)[:, ::HOP] * WIN, axis=-1)[:, :, :BINS].transpose(0, 2, 1)
    a = np.stack([spec[0].real, spec[0].imag, spec[1].real, spec[1].imag])[None].astype(np.float32)
    a[:, :, :3] = 0
    b = run(a)[0]
    full = np.zeros((2, FRAMES, N // 2 + 1), np.complex64)
    for c in (0, 1):
        full[c, :, :BINS] = (b[2 * c] + 1j * b[2 * c + 1]).T
    frames = np.fft.irfft(full, n=N, axis=-1).astype(np.float32) * WIN
    out, norm = np.zeros_like(padded), np.zeros(padded.shape[1], np.float32)
    for i in range(FRAMES):
        out[:, i * HOP:i * HOP + N] += frames[:, i]
        norm[i * HOP:i * HOP + N] += WIN ** 2
    return (out / np.maximum(norm, 1e-8))[:, N // 2:N // 2 + SIZE] * GAIN


def background(path, out, duration, progress, check):
    """Ghi phần tiếng không có giọng người ra out (.flac). Đọc ghi cuốn chiếu nên video dài không tốn RAM."""
    run = _session(model(check))
    part = out.with_name("part." + out.name)
    raw = ["-f", "f32le", "-ar", str(SR), "-ac", "2"]
    exe = [media.tool("ffmpeg"), "-v", "error", "-y"]
    kw = {"stderr": subprocess.DEVNULL, "creationflags": media.NO_WINDOW}
    # first_pts=0: tiếng bắt đầu trễ hơn hình thì chèn khoảng lặng, khỏi lệch
    src = subprocess.Popen([*exe, "-nostdin", "-i", str(path), "-map", "0:a:0", "-af", "aresample=async=1:first_pts=0", *raw, "-"],
                           stdout=subprocess.PIPE, **kw)
    dst = subprocess.Popen([*exe, *raw, "-i", "-", "-c:a", "flac", "-sample_fmt", "s16", str(part)], stdin=subprocess.PIPE, **kw)
    total = done = 0

    def read(n):
        nonlocal total
        a = np.frombuffer(src.stdout.read(n * 8), np.float32).reshape(-1, 2).T
        total += a.shape[1]
        return np.pad(a, ((0, 0), (0, n - a.shape[1])))

    try:
        buf = np.concatenate([np.zeros((2, EDGE), np.float32), read(STEP + EDGE)], axis=1)
        while done < total:
            check()
            y = _remove_voice(run, buf)[:, EDGE:EDGE + min(STEP, total - done)]
            dst.stdin.write(y.T.astype(np.float32).tobytes())
            done += y.shape[1]
            progress(min(1, done / SR / duration))
            buf = np.concatenate([buf[:, STEP:], read(STEP)], axis=1)
        dst.stdin.close()
        if src.wait() or dst.wait() or not total:
            raise RuntimeError("Không tách được giọng: ffmpeg không đọc được tiếng của video")
        part.replace(out)
    except BrokenPipeError as e:
        raise RuntimeError("Không tách được giọng: không ghi được file, kiểm tra ổ đĩa còn trống không") from e
    finally:
        for p in (src, dst):
            if p.poll() is None:
                p.kill()
                p.wait()
        src.stdout.close()
        part.unlink(missing_ok=True)
