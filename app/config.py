import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("DUB_STUDIO_DATA", ROOT / "data"))
DOWNLOADS, CLIPS, OUTPUTS, WORK, ASSETS = (DATA / n for n in ("downloads", "clips", "outputs", "work", "assets"))
for _p in (DOWNLOADS, CLIPS, OUTPUTS, WORK, ASSETS):
    _p.mkdir(parents=True, exist_ok=True)
DB = DATA / "studio.db"
COOKIES = DATA / "cookies.txt"  # tuỳ chọn, định dạng Netscape
PORT = int(os.environ.get("DUB_STUDIO_PORT", "8765"))
CLAUDE_MODEL = "claude-opus-5-5"

# mã: (tên, mã Google dịch, tiền tố giọng Edge)
LANGS = {
    "vi": ("Tiếng Việt", "vi", "vi-"), "en": ("Tiếng Anh", "en", "en-"), "zh": ("Tiếng Trung", "zh-CN", "zh-CN"),
    "ja": ("Tiếng Nhật", "ja", "ja-"), "ko": ("Tiếng Hàn", "ko", "ko-"), "th": ("Tiếng Thái", "th", "th-"),
    "id": ("Tiếng Indonesia", "id", "id-"), "es": ("Tiếng Tây Ban Nha", "es", "es-"), "fr": ("Tiếng Pháp", "fr", "fr-"),
    "de": ("Tiếng Đức", "de", "de-"), "pt": ("Tiếng Bồ Đào Nha", "pt", "pt-"), "ru": ("Tiếng Nga", "ru", "ru-"),
}
