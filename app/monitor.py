"""CPU, GPU, mạng của máy, đọc thẳng từ Windows và driver NVIDIA nên không cần cài thêm gì. Không đọc được thì trả None."""
import ctypes
import struct
import threading
import time
from collections import deque

HISTORY = 90  # số mẫu, mỗi giây một mẫu
_lock = threading.Lock()
_hist = deque(maxlen=HISTORY)
_last = {"t": 0.0, "cpu": None, "net": None}
_gpu_dev = None


def _cpu_times():
    t = [ctypes.c_ulonglong() for _ in range(3)]
    if not ctypes.windll.kernel32.GetSystemTimes(*map(ctypes.byref, t)):
        raise OSError
    idle, kernel, user = (x.value for x in t)
    return idle, kernel + user  # kernel đã gồm idle


def _net_bytes():
    """Byte vào, ra của card mạng đang nối Internet (bộ đếm 32 bit)."""
    ip, i = ctypes.windll.iphlpapi, ctypes.c_ulong()
    if ip.GetBestInterface(ctypes.c_ulong(0x08080808), ctypes.byref(i)):
        raise OSError
    row = ctypes.create_string_buffer(860)  # MIB_IFROW
    struct.pack_into("<I", row, 512, i.value)
    if ip.GetIfEntry(row):
        raise OSError
    return i.value, struct.unpack_from("<I", row, 552)[0], struct.unpack_from("<I", row, 576)[0]


def _gpu():
    """% bận của GPU, tính cả khối nén video (NVENC)."""
    global _gpu_dev
    if _gpu_dev is None:
        try:
            lib, dev = ctypes.CDLL("nvml.dll"), ctypes.c_void_p()
            if lib.nvmlInit_v2() or lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(dev)):
                raise OSError
            _gpu_dev = lib, dev
        except (OSError, AttributeError):
            _gpu_dev = False
    if not _gpu_dev:
        return None
    lib, dev = _gpu_dev
    use, enc, period = (ctypes.c_uint * 2)(), ctypes.c_uint(), ctypes.c_uint()
    if lib.nvmlDeviceGetUtilizationRates(dev, use):
        return None
    lib.nvmlDeviceGetEncoderUtilization(dev, ctypes.byref(enc), ctypes.byref(period))
    return min(100, max(use[0], enc.value))


def _try(f):
    try:
        return f()
    except (OSError, AttributeError):
        return None


def history():
    """Các mẫu [cpu %, gpu %, mạng byte/giây], cũ trước; mỗi lần gọi lấy thêm tối đa một mẫu."""
    with _lock:
        now = time.monotonic()
        dt = now - _last["t"]
        if dt < 0.8:
            return list(_hist)
        cpu, net = _try(_cpu_times), _try(_net_bytes)
        c0, n0 = _last["cpu"], _last["net"]
        _last.update(t=now, cpu=cpu, net=net)
        if dt > 10:  # lâu không ai xem: số đo trung bình cả quãng đó vô nghĩa
            _hist.clear()
            return []
        c = n = None
        if cpu and c0 and cpu[1] > c0[1]:
            c = round(100 * (1 - (cpu[0] - c0[0]) / (cpu[1] - c0[1])))
        if net and n0 and net[0] == n0[0]:
            n = round((sum((a - b) % 2**32 for a, b in zip(net[1:], n0[1:]))) / dt)
        _hist.append([c, _gpu(), n])
        return list(_hist)
