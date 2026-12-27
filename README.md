# Dub Studio

Tải video → nghe → dịch → lồng tiếng → in phụ đề → xuất. Chạy trên máy, giao diện web tại http://127.0.0.1:8765.

## Chạy
Bấm đúp `start.bat`. Cửa sổ đen là app: đóng nó là tắt app.
Máy khác: cài Python 3.11+ và ffmpeg (`winget install Gyan.FFmpeg`), rồi `start.bat` tự cài phần còn lại.
Lần đầu dùng, app tải model nghe (~1,6 GB) và model dịch (~3 GB). Bật **Giữ nhạc, bỏ giọng gốc** thì tải thêm model tách giọng (67 MB).

### Bản cửa sổ (Wails)
Mở `DubStudio.exe`. Đóng cửa sổ là tắt app; log ở `data\app.log`. File exe phải nằm trong thư mục này (cần `.venv` và `app/`), muốn để ngoài Desktop thì tạo shortcut. Máy mới phải chạy `start.bat` một lần trước để cài thư viện.
Build lại: `desktop\build.bat` (cần Go và Wails v2). Chỉ cần khi sửa `desktop/`, sửa `app/` hay `web/` thì không.

## Dùng
1. **Tải ngay**: dán link, hoặc **File đã tải → Thêm video từ máy**.
2. **File đã tải**: tick video → **Render các video đã chọn**.
3. **Render**: chỉnh cấu hình → **Render ngay**. Muốn tự dịch (ChatGPT hay nơi khác) thì chọn **Bán tự động** → **Nghe lấy SRT**. Sang tab **Phụ đề** bấm **Tải SRT gốc**, dịch file đó, rồi **Nhập SRT bản dịch**. Xong về **Tự động** và render.
4. Xem ở tab **Đã render**; file nằm ở `data\outputs`, hoặc thư mục lưu đã chọn.

Trang đòi đăng nhập: xuất cookies định dạng Netscape thành `data\cookies.txt`. File này tương đương mật khẩu, đừng gửi cho ai.

## Bộ dịch
| Bộ dịch | Ghi chú |
|---|---|
| Ngoại tuyến | Mặc định. MADLAD-400, miễn phí. Tên riêng và xưng hô hay sai, nên duyệt lại |
| Google | Dịch vụ web không chính thức, hay bị giới hạn |
| Claude Code | Hay nhất. Gọi Claude Code trên máy, trừ hạn mức tài khoản đang đăng nhập; lời thoại được gửi lên Claude |
| Claude API | Tính phí. Cần `ant auth login` hoặc biến môi trường `ANTHROPIC_API_KEY` |

## Giọng đọc
Tiếng Việt mặc định là **Ngọc Huyền** (VieNeu-TTS v3 Turbo, Apache 2.0): chạy trên máy.

### Tự chỉnh theo sức máy (`app/hw.py`)
App đo máy lúc chạy, không cần chỉnh tay; dòng `Máy: {...}` trong log cho biết máy đang chạy bước nào bằng gì.
| Bước | Có card NVIDIA | Chỉ có CPU |
|---|---|---|
| Nghe | large-v3-turbo; card dưới 6 GB dùng int8 cho đỡ VRAM | small (12 nhân thật trở lên: medium), dùng hết nhân |
| Dịch ngoại tuyến | GPU nếu còn trống ≥ 4 GB VRAM | CPU, dùng hết nhân |
| Đọc (VieNeu) | Theo lô, cỡ lô theo VRAM trống (tối đa 32); tràn VRAM thì giảm lô, vẫn tràn thì chuyển CPU | 1–3 bản model song song theo số nhân và RAM trống |
| Ghép tiếng | Song song mọi luồng CPU | như bên trái |
| Xuất video | NVENC | x264 |

Card dưới 8 GB: model bước trước được bỏ khỏi VRAM trước khi nạp model bước sau.
Lần đầu `start.bat` thấy card NVIDIA thì tự cài PyTorch CUDA (~3 GB, `app/gpu_setup.py`). Muốn cho nó dò lại thì xoá `.venv\gpu-checked`.
Đo trên RTX 3060 + i5-14600KF: đọc GPU ~45 lần thời gian thực, CPU ~2,5 lần.

Các giọng online dùng Edge TTS: miễn phí, cần mạng, không chính thức nên có lúc chập chờn. App tự thử lại; vẫn lỗi thì tiếng Việt được đọc lại cả video bằng Ngọc Huyền, ngôn ngữ khác thì báo lỗi để bấm **Chạy lại**.

## Cấu trúc
| File | Việc |
|---|---|
| `app/main.py` | API, chỉ nghe ở 127.0.0.1 |
| `app/jobs.py` | Hàng đợi, theo dõi kênh |
| `app/monitor.py` | Đo CPU, GPU, mạng cho khay tiến trình |
| `app/render.py` | Nối các bước, lệnh ffmpeg |
| `app/speech.py` | Nghe, dịch, đọc |
| `app/separate.py` | Tách giọng người khỏi nhạc |
| `app/download.py` | yt-dlp |
| `app/douyin.py` | Tải Douyin không cần cookie (API app, ký X-Gorgon), vì yt-dlp đòi cookie mới |
| `app/subtitles.py` | SRT, ASS, ngắt câu |
| `web/` | Giao diện |
| `desktop/` | Vỏ Wails: mở backend Python, hiện giao diện trong cửa sổ |

Test: `.venv\Scripts\python -m pytest`
