from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import config

Font = Literal["Arial", "Tahoma", "Segoe UI", "Verdana", "Times New Roman", "Impact"]


class RenderSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_lang: str = "auto"
    target_lang: str = "vi"
    translator: Literal["offline", "google", "claude", "claude_code"] = "offline"
    style: str = Field("", max_length=500)
    dub: bool = True
    voice: str = Field("vi-vieneu-ngoc-huyen", pattern=r"^[A-Za-z0-9-]+$")
    voice_rate: int = Field(0, ge=-50, le=100)
    voice_volume: float = Field(1.4, ge=0.5, le=2.5)  # giọng lồng tiếng; trên 1 là to hơn bản đọc gốc
    original_volume: float = Field(0.12, ge=0, le=1)
    keep_music: bool = False  # bỏ giọng người, giữ nhạc và tiếng động của video gốc
    background_volume: float = Field(1.0, ge=0, le=1)
    music: str = ""
    music_volume: float = Field(0.2, ge=0, le=1)
    subtitles: bool = True
    sub_size: float = Field(5.0, ge=2, le=12)
    sub_color: str = Field("#FFFFFF", pattern=r"^#[0-9a-fA-F]{6}$")
    sub_y: float = Field(92, ge=10, le=100)
    sub_font: Font = "Arial"
    sub_box: bool = False
    cover: Literal["none", "blur", "box"] = "none"
    cover_top: float = Field(80, ge=0, le=98)
    cover_height: float = Field(12, ge=2, le=60)
    # Dải đen ôm theo phụ đề: phần đệm quanh chữ, % cạnh ngắn khung hình
    cover_pad_x: float = Field(1.5, ge=0, le=10)
    cover_pad_y: float = Field(0.5, ge=0, le=10)
    aspect: Literal["original", "9:16", "16:9", "1:1"] = "original"
    mirror: bool = False
    speed: float = Field(1.0, ge=0.5, le=2)
    zoom: float = Field(1.0, ge=1, le=2)
    vivid: bool = False
    trim_start: float = Field(0, ge=0, le=36000)
    trim_end: float = Field(0, ge=0, le=36000)
    intro: str = ""
    outro: str = ""
    logo: str = ""
    logo_x: float = Field(3, ge=0, le=100)  # % khung hình, tính từ góc trên trái
    logo_y: float = Field(3, ge=0, le=100)
    logo_w: float = Field(14, ge=2, le=100)
    brand_text: str = Field("", max_length=80)
    brand_pos: Literal["tl", "tr", "bl", "br", "c"] = "tr"
    brand_run: bool = False
    brand_font: Font = "Arial"
    brand_color: str = Field("#FFFFFF", pattern=r"^#[0-9a-fA-F]{6}$")
    brand_size: float = Field(3.5, ge=1, le=12)
    brand_opacity: float = Field(0.7, ge=0.1, le=1)
    out_dir: str = Field("", max_length=200)  # rỗng: data/outputs
    quality: Literal["high", "balanced", "small"] = "balanced"
    upscale: bool = False
    audio_only: bool = False
    thumbnail: bool = False
    delete_source: bool = False

    @field_validator("target_lang", "source_lang")
    @classmethod
    def _lang(cls, v, info):
        if v not in config.LANGS and not (info.field_name == "source_lang" and v == "auto"):
            raise ValueError("ngôn ngữ không hỗ trợ")
        return v

    @field_validator("music", "logo", "intro", "outro")
    @classmethod
    def _asset(cls, v):
        if v and (any(c in v for c in '/\\:') or not (config.ASSETS / v).is_file()):
            raise ValueError("không tìm thấy file đã tải lên")
        return v

    @field_validator("out_dir")
    @classmethod
    def _dir(cls, v):
        v = v.strip().strip('"')
        if v and not Path(v).is_absolute():
            raise ValueError("thư mục lưu phải là đường dẫn đầy đủ, ví dụ D:\\Video")
        return v

    @property
    def needs_cues(self):
        return self.dub or (self.subtitles and not self.audio_only)
