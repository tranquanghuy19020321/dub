"""Phụ đề: SRT, ASS, ngắt câu. Câu = {start, end, src, text}. Hàm thuần, không I/O."""
import re


def ts(t):
    ms = max(0, round(t * 1000))
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def to_srt(cues):
    return "\n".join(f"{i}\n{ts(c['start'])} --> {ts(c['end'])}\n{c['text']}\n" for i, c in enumerate(cues, 1))


_TIME = re.compile(r"(?:(\d+):)?(\d+):(\d+)[,.](\d{1,3})\s*-->\s*(?:(\d+):)?(\d+):(\d+)[,.](\d{1,3})")


def from_srt(s):
    out = []
    for block in re.split(r"\n\s*\n", s.lstrip("﻿").replace("\r\n", "\n").strip()):
        lines = block.split("\n")
        for i, line in enumerate(lines):
            m = _TIME.search(line)
            if not m:
                continue
            g = m.groups()
            a, b = (int(x[0] or 0) * 3600 + int(x[1]) * 60 + int(x[2]) + int(x[3].ljust(3, "0")) / 1000 for x in (g[:4], g[4:]))
            text = re.sub(r"<[^>]+>", "", " ".join(lines[i + 1:])).strip()
            if text and b > a:
                out.append({"start": a, "end": b, "src": text, "text": text})
            break
    if not out:
        raise ValueError("File SRT không có câu hợp lệ")
    return sorted(out, key=lambda c: c["start"])


def split_words(words, max_dur=6.0, max_gap=0.35):
    """Gom từ [(start, end, text)] thành câu: ngắt ở dấu câu, khoảng lặng hoặc khi quá dài."""
    out, cur = [], []

    def flush():
        text = "".join(w[2] for w in cur).strip()
        if text:
            out.append({"start": cur[0][0], "end": max(cur[-1][1], cur[0][0] + 0.2), "src": text, "text": ""})
        cur.clear()

    for w in words:
        if cur and (w[0] - cur[-1][1] > max_gap or w[1] - cur[0][0] > max_dur):
            flush()
        cur.append(w)
        n, word = w[1] - cur[0][0], w[2].strip()
        if (word.endswith(tuple(".!?。！？…")) and n > 0.8) or (word.endswith(tuple(",;，；、")) and n > 2.5):
            flush()
    if cur:
        flush()
    return out


def merge_short(cues, min_dur=1.5, max_dur=7.0, max_gap=0.8):
    """Gộp mẩu quá ngắn vào câu kề bên. Whisper hay cắt một câu thành mẩu 1-2 tiếng: dịch từng mẩu thì mất ý,
    đọc từng mẩu thì giọng đọc lảm nhảm. Mẩu ngắn ghép với câu kề sát nó hơn (khoảng lặng ngắn hơn thường là
    cùng một người nói). Gộp lại nhiều lần vẫn cho cùng kết quả."""
    out = [dict(c) for c in cues]
    while True:
        def gap(j):  # khoảng lặng giữa câu j và j+1 nếu gộp được, không thì None
            g = out[j + 1]["start"] - out[j]["end"]
            return g if g <= max_gap and out[j + 1]["end"] - out[j]["start"] <= max_dur else None
        want = set()
        for i, c in enumerate(out):
            if c["end"] - c["start"] < min_dur:
                opts = [(g, j) for j in (i - 1, i) if 0 <= j < len(out) - 1 and (g := gap(j)) is not None]
                if opts:
                    want.add(min(opts)[1])
        if not want:
            return out
        res, i = [], 0
        while i < len(out):
            if i in want and i + 1 < len(out):
                a, b = out[i], out[i + 1]
                res.append({**a, "end": b["end"], "src": f"{a['src']} {b['src']}"})
                i += 2
            else:
                res.append(out[i])
                i += 1
        out = res


def _color(rgb, opacity=1.0):
    return f"&H{round(255 * (1 - opacity)):02X}{rgb[5:7]}{rgb[3:5]}{rgb[1:3]}".upper()


def _esc(s):
    return s.replace("\\", "＼").replace("{", "(").replace("}", ")").replace("\r", "").replace("\n", " ")


def follow_band(s):
    """Dải đen đi theo phụ đề thay cho dải cố định cả chiều ngang."""
    return s.cover == "box" and s.subtitles


def to_ass(cues, w, h, s, duration):
    """s: RenderSettings. Cỡ chữ và lề tính theo khung hình xuất ra."""
    size = max(8, round(min(w, h) * s.sub_size / 100))
    side = round(w * 0.06)
    bsize, gap = max(8, round(min(w, h) * s.brand_size / 100)), side // 2
    edge = max(2, size // 4) if s.sub_box else max(1, size // 14)
    # Dải đen che chữ gốc đi theo phụ đề: hộp đen đặc, chỉ hiện khi có chữ, rộng vừa chữ cộng phần đệm
    band = follow_band(s)
    box = band or s.sub_box
    back = "&H60000000" if s.sub_box and not band else "&H00000000"
    pad = rf"{{\xbord{round(min(w, h) * s.cover_pad_x / 100)}\ybord{round(min(w, h) * s.cover_pad_y / 100)}}}" if band else ""
    align = {"tl": 7, "tr": 9, "bl": 1, "br": 3, "c": 5}[s.brand_pos]
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Sub,{s.sub_font},{size},{_color(s.sub_color)},&H00FFFFFF,{back},&H80000000,-1,0,0,0,100,100,0,0,{3 if box else 1},{edge},0,2,{side},{side},{round(h * (100 - s.sub_y) / 100)},1
Style: Brand,{s.brand_font},{bsize},{_color(s.brand_color, s.brand_opacity)},&H00FFFFFF,{_color('#000000', s.brand_opacity)},&H80000000,-1,0,0,0,100,100,0,0,1,1,0,{align},{gap},{gap},{gap},1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""

    def t(x):
        cs = max(0, round(x * 100))
        return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"

    ev = []
    if s.subtitles:
        for i, c in enumerate(cues):
            end = min(c["end"], cues[i + 1]["start"]) if i + 1 < len(cues) and cues[i + 1]["start"] > c["start"] else c["end"]
            if c["text"].strip():
                ev.append(f"Dialogue: 0,{t(c['start'])},{t(end)},Sub,,0,0,0,,{pad}{_esc(c['text'])}")
    if s.brand_text and s.brand_run:
        # Chạy từ phải sang trái, 12 giây một lượt
        an, y = {"t": (7, gap), "b": (1, h - gap), "c": (4, h // 2)}[s.brand_pos[0]]
        end_x = -round(len(s.brand_text) * bsize * 0.8)
        for k in range(int(duration // 12) + 1):
            ev.append(f"Dialogue: 1,{t(k * 12)},{t(k * 12 + 12)},Brand,,0,0,0,,{{\\an{an}\\move({w},{y},{end_x},{y})}}{_esc(s.brand_text)}")
    elif s.brand_text:
        ev.append(f"Dialogue: 1,{t(0)},{t(duration + 1)},Brand,,0,0,0,,{_esc(s.brand_text)}")
    return head + "\n".join(ev) + "\n"
