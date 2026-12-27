"""Chạy một lần từ start.bat: máy có card NVIDIA thì cài PyTorch CUDA để giọng đọc chạy trên GPU (~20 lần nhanh hơn CPU).

Không có card, driver quá cũ hay cài hỏng thì thôi: app vẫn chạy bằng CPU. Card đời Pascal trở về trước (compute < 7.0)
cần bản cu126; bản cu128 mới chạy được RTX 50.
"""
import subprocess
import sys

TORCH = ["torch==2.8.0", "torchaudio==2.8.0"]


def compute_cap():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=compute_cap,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=20, check=True).stdout.splitlines()[0]
        cap, mem = (float(x) for x in out.split(","))
        return cap, mem / 1024
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def main():
    got = compute_cap()
    if not got:
        print("Không thấy card NVIDIA: giọng đọc chạy bằng CPU")
        return
    cap, mem = got
    if cap < 5.0 or mem < 1.5:
        print(f"Card NVIDIA quá yếu (compute {cap}, {mem:.1f} GB): giọng đọc chạy bằng CPU")
        return
    index = "cu128" if cap >= 7.0 else "cu126"
    print(f"Card NVIDIA compute {cap}, {mem:.1f} GB: cài PyTorch {index} (~3 GB, chỉ một lần)")
    pip = [sys.executable, "-m", "pip", "install"]
    if subprocess.run([*pip, *TORCH, "--index-url", f"https://download.pytorch.org/whl/{index}"]).returncode or \
            subprocess.run([*pip, "vieneu[cuda]==3.8.7"]).returncode:
        print("Cài PyTorch GPU không được: giọng đọc chạy bằng CPU")


if __name__ == "__main__":
    main()
