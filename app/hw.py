"""Đo sức máy để mỗi bước tự chọn chạy GPU hay CPU, bao nhiêu luồng, lô cỡ nào.

App chạy trên nhiều máy khác nhau: không đoán theo tên card, mà đo cái đang có (nhân, RAM trống, VRAM trống) lúc cần.
"""
import ctypes
import functools
import gc
import logging
import os
import sys

log = logging.getLogger("dub_studio.hw")


@functools.cache
def physical_cores():
    """Số nhân thật (không tính siêu phân luồng). Không đọc được thì đoán một nửa số luồng."""
    n = os.cpu_count() or 2
    if sys.platform == "win32":
        try:
            k = ctypes.windll.kernel32
            size = ctypes.c_ulong(0)
            k.GetLogicalProcessorInformationEx(0, None, ctypes.byref(size))  # RelationProcessorCore
            buf = ctypes.create_string_buffer(size.value)
            if k.GetLogicalProcessorInformationEx(0, buf, ctypes.byref(size)):
                cores, off = 0, 0
                while off < size.value:
                    cores += 1
                    off += int.from_bytes(buf.raw[off + 4:off + 8], "little")  # Size của từng bản ghi
                return max(1, cores)
        except (OSError, AttributeError):
            pass
    return max(1, n // 2)


def free_ram_gb():
    if sys.platform != "win32":
        try:
            return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**30
        except (ValueError, OSError, AttributeError):
            return 4.0

    class Mem(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong), *((x, ctypes.c_ulonglong) for x in
                    ("total", "avail", "ptotal", "pavail", "vtotal", "vavail", "xavail"))]
    m = Mem()
    m.len = ctypes.sizeof(Mem)
    return m.avail / 2**30 if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)) else 4.0


@functools.cache
def torch_cuda():
    """PyTorch có chạy được trên card này không: có driver, có bản CUDA hợp, chạy thử một phép tính được."""
    try:
        import torch
        if not torch.cuda.is_available():
            return False
        (torch.ones(8, device="cuda") * 2).sum().item()  # card quá cũ so với bản PyTorch thì lỗi ở đây
        return True
    except Exception as e:  # noqa: BLE001 - lỗi gì cũng là không dùng được GPU
        log.info("Không dùng PyTorch GPU: %s", e)
        return False


def vram_gb():
    """(trống, tổng) GB của card NVIDIA thứ nhất, theo driver nên tính cả app khác đang chiếm. Không có thì (0, 0)."""
    try:
        import ctranslate2
        if not ctranslate2.get_cuda_device_count():
            return 0.0, 0.0
    except Exception:  # noqa: BLE001
        return 0.0, 0.0
    if torch_cuda():
        import torch
        free, total = torch.cuda.mem_get_info()
        return free / 2**30, total / 2**30
    try:  # chưa cài PyTorch: hỏi thẳng driver
        lib, dev = ctypes.CDLL("nvml.dll"), ctypes.c_void_p()
        mem = (ctypes.c_ulonglong * 3)()
        if lib.nvmlInit_v2() or lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(dev)) or lib.nvmlDeviceGetMemoryInfo(dev, mem):
            return 0.0, 0.0
        return mem[1] / 2**30, mem[0] / 2**30
    except (OSError, AttributeError):
        return 0.0, 0.0


# ---------- giọng đọc VieNeu ----------
TTS_GB_PER_CHUNK = 0.025  # đo trên RTX 3060: lô 32 cần ~0,9 GB, lô 96 ~2,5 GB
TTS_GPU_BASE_GB = 0.8  # model + phần đệm của PyTorch
TTS_MAX_BATCH = 32  # to hơn không nhanh thêm
TTS_CPU_GB = 1.2  # RAM mỗi bản model trên CPU


def tts_gpu_batch():
    """Số câu mỗi lô trên GPU theo VRAM đang trống; 0 là nên đọc bằng CPU."""
    if not torch_cuda():
        return 0
    bs = min(TTS_MAX_BATCH, int((vram_gb()[0] - TTS_GPU_BASE_GB) / TTS_GB_PER_CHUNK))
    return bs if bs >= 4 else 0


def tts_cpu_plan():
    """(số bản model chạy song song, số luồng mỗi bản). Đọc trên CPU nghẽn ở băng thông RAM nên thêm luồng cho một
    bản gần như không nhanh hơn; 2-3 bản song song nhanh thêm ~20%, mỗi bản tốn ~1,2 GB RAM."""
    cores = physical_cores()
    k = max(1, min(3, cores // 4, int((free_ram_gb() - 2) / TTS_CPU_GB)))
    return k, max(1, min(8, cores // k))


# ---------- nghe, dịch ----------
def whisper_plan():
    """(model, thiết bị, kiểu số, luồng CPU) cho faster-whisper."""
    free, total = vram_gb()
    if total >= 2.5:
        # Card ít VRAM: int8 giảm một nửa bộ nhớ, chậm hơn chút nhưng vẫn hơn CPU nhiều
        return "large-v3-turbo", "cuda", "float16" if total >= 6 else "int8_float16", 0
    cores = physical_cores()
    return ("medium" if cores >= 12 else "small"), "cpu", "int8", cores


def low_vram():
    """Card nhỏ: phải trả VRAM của model bước trước rồi mới nạp model bước sau."""
    return 0 < vram_gb()[1] < 8


def release_gpu(*caches):
    """Bỏ các model đã nạp (hàm @functools.cache) để lấy lại VRAM."""
    for c in caches:
        c.cache_clear()
    gc.collect()
    if torch_cuda():
        import torch
        torch.cuda.empty_cache()


def describe():
    free, total = vram_gb()
    return {"cores": physical_cores(), "threads": os.cpu_count(), "free_ram_gb": round(free_ram_gb(), 1),
            "vram_free_gb": round(free, 1), "vram_gb": round(total, 1), "torch_cuda": torch_cuda(),
            "tts_gpu_batch": tts_gpu_batch(), "tts_cpu_plan": tts_cpu_plan(), "whisper": whisper_plan()}
