"""Nối các bước: lấy lời → dịch → đọc → xuất."""
import json
import shutil
from pathlib import Path

from . import config, db, hw, media, separate, speech, subtitles

SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}


def work_dir(vid):
    d = config.WORK / str(vid)
    d.mkdir(exist_ok=True)
    return d


def _load(p):
    return json.loads(p.read_text("utf-8")) if p.exists() else None


def _save(p, obj):
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False), "utf-8")
    tmp.replace(p)


def cues_path(vid, lang):
    return work_dir(vid) / f"cues.{lang}.json"


def load_cues(vid, lang):
    return _load(cues_path(vid, lang))


def save_cues(vid, lang, cues):
    """Bản người dùng sửa: từ đây máy không tự dịch đè lên."""
    _save(cues_path(vid, lang), {"edited": True, "key": None, "cues": cues})


def seconds_for(cues, duration):
    """Thời gian đọc được của mỗi câu: tới lúc câu sau bắt đầu, nhưng không kéo quá 1,5 giây sau khi người gốc nói xong."""
    starts = [c["start"] for c in cues[1:]] + [duration]
    return [max(0.5, min(n, c["end"] + 1.5) - c["start"]) for c, n in zip(cues, starts)]


def transcript(vid):
    """Lời gốc nghe được gần nhất: {"lang", "cues"} hoặc None."""
    ps = sorted(work_dir(vid).glob("transcript2.*.json"), key=lambda p: p.stat().st_mtime)
    return _merged(_load(ps[-1])) if ps else None


def _merged(t):
    return t and {**t, "cues": subtitles.merge_short(t["cues"])}


def transcribe(ctx, v, s, fresh=False):
    """Chỉ nghe lời gốc, không dịch. fresh: nghe lại dù đã có."""
    if not v["has_audio"]:
        raise ValueError("Video không có tiếng để nghe. Hãy nhập file SRT, hoặc tắt cả lồng tiếng lẫn phụ đề.")
    tp = work_dir(v["id"]) / f"transcript2.{s.source_lang}.json"
    t = None if fresh else _load(tp)
    if not t:
        if hw.low_vram():
            hw.release_gpu(speech._madlad)
        ctx.step("Nghe lời thoại", 0.02)
        lang, cues = speech.transcribe(v["path"], s.source_lang, v["duration"], ctx.span(0.02, 0.25, v["duration"]), ctx.check)
        if not cues:
            raise ValueError("Không nghe thấy lời thoại nào. Hãy nhập file SRT, hoặc tắt cả lồng tiếng lẫn phụ đề.")
        t = {"lang": lang, "cues": cues}
        _save(tp, t)
    return _merged(t)


def prepare(ctx, v, s, fresh=False):
    """Trả các câu đã dịch; dùng lại bản cũ nếu hợp."""
    key = [3, s.source_lang, s.translator, s.style]
    old = load_cues(v["id"], s.target_lang)
    if old and not fresh and (old["edited"] or old["key"] == key):
        return old["cues"]
    t = transcribe(ctx, v, s)
    if s.translator == "offline" and hw.low_vram():
        hw.release_gpu(speech.whisper)  # card nhỏ không chứa nổi cả Whisper lẫn model dịch
    ctx.step("Dịch", 0.25)
    texts = speech.translate([c["src"] for c in t["cues"]], t["lang"], s.target_lang, s.translator, s.style, ctx.span(0.25, 0.4), ctx.check,
                             seconds_for(t["cues"], v["duration"]), v["title"])
    cues = [{**c, "text": x} for c, x in zip(t["cues"], texts, strict=True)]
    _save(cues_path(v["id"], s.target_lang), {"edited": False, "key": key, "cues": cues})
    return cues


def out_size(v, s):
    if s.aspect in SIZES:
        return SIZES[s.aspect]
    w, h = v["width"], v["height"]
    if s.upscale and min(w, h) < 1080:
        k = 1080 / min(w, h)
        w, h = round(w * k), round(h * k)
    return w // 2 * 2, h // 2 * 2


def trimmed(v, s):
    """Đoạn giữ lại trên dòng thời gian gốc."""
    a, b = s.trim_start, v["duration"] - s.trim_end
    if b - a < 0.5:
        raise ValueError("Cắt đầu/cuối quá tay, không còn gì để xuất")
    return a, b


def build_command(v, s, has_ass, dub, intro=None, outro=None):
    """Trả (tham số ffmpeg, thời lượng ra). subs.ass, dub.wav và background.flac nằm ở thư mục chạy. intro, outro: kết quả probe.

    Hình và tiếng dựng trên dòng thời gian gốc rồi mới cắt đầu/cuối và đổi tốc độ, nên phụ đề, lồng tiếng không lệch.
    """
    w, h = out_size(v, s)
    start, end = trimmed(v, s)
    cut = s.trim_start or s.trim_end
    dur = (end - start) / s.speed
    inputs, n = ["-i", v["path"]], 1
    f, cur = [], "0:v:0"

    def vf(expr):
        nonlocal cur
        label = f"v{len(f)}"
        f.append(f"[{cur}]{expr}[{label}]")
        cur = label

    if not s.audio_only:
        vf("scale=trunc(iw/2)*2:trunc(ih/2)*2,setsar=1" + (",hflip" if s.mirror else ""))
        if s.cover != "none" and not subtitles.follow_band(s):  # dải đen đi theo phụ đề thì vẽ trong subs.ass
            top = s.cover_top / 100
            ch = min(s.cover_height / 100, 1 - top)
            if s.cover == "box":
                vf(f"drawbox=x=0:y=ih*{top:.4f}:w=iw:h=ih*{ch:.4f}:color=black:t=fill")
            else:
                f.append(f"[{cur}]split[ca][cb]")
                f.append(f"[cb]crop=iw:ih*{ch:.4f}:0:ih*{top:.4f},gblur=sigma=24[cc]")
                f.append(f"[ca][cc]overlay=0:H*{top:.4f}[cd]")
                cur = "cd"
        if s.zoom > 1:
            vf(f"crop=trunc(iw/{s.zoom:.4f}/2)*2:trunc(ih/{s.zoom:.4f}/2)*2,scale={v['width'] // 2 * 2}:{v['height'] // 2 * 2},setsar=1")
        if s.vivid:
            vf("eq=saturation=1.1")
        if s.aspect != "original":
            f.append(f"[{cur}]split[ba][bb]")
            f.append(f"[ba]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},gblur=sigma=30[bg]")
            f.append(f"[bb]scale={w}:{h}:force_original_aspect_ratio=decrease[fg]")
            f.append("[bg][fg]overlay=(W-w)/2:(H-h)/2[be]")
            cur = "be"
        elif s.upscale:
            vf(f"scale={w}:{h}:flags=lanczos,setsar=1")
        if s.logo:
            inputs += ["-i", str(config.ASSETS / s.logo)]
            f.append(f"[{n}:v]scale={max(2, round(w * s.logo_w / 100))}:-1[lg]")
            f.append(f"[{cur}][lg]overlay={round(w * s.logo_x / 100)}:{round(h * s.logo_y / 100)}[le]")
            cur, n = "le", n + 1
        if has_ass:
            vf("ass=subs.ass")
        vf((f"trim=start={start:.3f}:end={end:.3f}," if cut else "") + f"setpts=(PTS-{start:.3f}/TB)/{s.speed:.4f}")

    mix = []

    def af(src, vol):
        f.append(f"[{src}]aresample=48000,aformat=channel_layouts=stereo,volume={vol:.3f}[m{len(mix)}]")
        mix.append(f"[m{len(mix)}]")

    if s.keep_music and v["has_audio"]:
        if s.background_volume > 0:
            inputs += ["-i", "background.flac"]
            af(f"{n}:a", s.background_volume)
            n += 1
    elif v["has_audio"] and s.original_volume > 0:
        af("0:a:0", s.original_volume)
    if dub:
        inputs += ["-i", "dub.wav"]
        af(f"{n}:a", s.voice_volume)
        n += 1
    if s.music:
        inputs += ["-stream_loop", "-1", "-i", str(config.ASSETS / s.music)]
        af(f"{n}:a", s.music_volume)
        n += 1
    if mix:
        trim = f"atrim=start={start:.3f}:end={end:.3f},asetpts=PTS-{start:.3f}/TB," if cut else ""
        f.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=longest,{trim}atempo={s.speed:.4f},alimiter=limit=0.95[aout]")
    if s.audio_only:
        if not mix:
            raise ValueError("Không có tiếng nào để xuất: bật lồng tiếng, âm lượng gốc hoặc nhạc nền")
        return [*inputs, "-filter_complex", ";".join(f), "-map", "[aout]", "-c:a", "libmp3lame", "-b:a", "192k", "-t", f"{dur:.3f}"], dur

    if intro or outro:
        same_v, same_a = "setsar=1,fps=30,format=yuv420p,settb=AVTB", "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"

        def silence(d, label):
            f.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={d:.3f},{same_a}[{label}]")

        def clip(name, info, tag):
            nonlocal n, dur
            inputs.extend(["-i", str(config.ASSETS / name)])
            f.append(f"[{n}:v:0]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,{same_v}[{tag}v]")
            if info["has_audio"]:
                f.append(f"[{n}:a:0]{same_a}[{tag}a]")
            else:
                silence(info["duration"], f"{tag}a")
            n += 1
            dur += info["duration"]
            return f"[{tag}v][{tag}a]"

        vf(f"{same_v},trim=duration={dur:.3f}")
        if mix:
            f.append(f"[aout]atrim=duration={dur:.3f},{same_a}[main]")
        else:
            silence(dur, "main")
        parts = [f"[{cur}][main]"]
        if intro:
            parts.insert(0, clip(s.intro, intro, "in"))
        if outro:
            parts.append(clip(s.outro, outro, "ou"))
        f.append(f"{''.join(parts)}concat=n={len(parts)}:v=1:a=1[allv][aout2]")
        cur, sound = "allv", "[aout2]"
    else:
        sound = "[aout]" if mix else None
    audio = ["-map", sound, "-c:a", "aac", "-b:a", "192k"] if sound else ["-an"]
    return [*inputs, "-filter_complex", ";".join(f), "-map", f"[{cur}]", *audio, *media.encoder(s.quality),
            "-t", f"{dur:.3f}", "-movflags", "+faststart"], dur


def drop_source(jid, v):
    """Xoá video gốc sau khi render, trừ khi còn việc khác có thể cần tới nó. Trả ghi chú."""
    if v["kind"] == "output" or not Path(v["path"]).resolve().is_relative_to(config.DATA.resolve()):
        return ""
    others = db.rows("SELECT params FROM jobs WHERE id!=? AND status IN('queued','running','error','cancelled')", jid)
    if any(json.loads(j["params"]).get("video") == v["id"] for j in others):
        return " (giữ video gốc vì còn việc khác cần)"
    try:
        Path(v["path"]).unlink(missing_ok=True)
    except OSError:
        return " (chưa xoá được video gốc, file đang mở)"
    db.run("DELETE FROM videos WHERE id=?", v["id"])
    return " (đã xoá video gốc)"


def render(ctx, v, s, fresh=False):
    wd = work_dir(v["id"])
    # Lỗi cấu hình phải báo ngay, đừng để nghe, dịch, đọc xong mới biết
    start, end = trimmed(v, s)
    folder = Path(s.out_dir) if s.out_dir else config.OUTPUTS
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise ValueError(f"Không tạo được thư mục lưu {folder}: {e.strerror}") from e
    intro, outro = (media.probe(config.ASSETS / x) if x and not s.audio_only else None for x in (s.intro, s.outro))
    split_voice = s.keep_music and v["has_audio"] and s.background_volume > 0 and not (wd / "background.flac").exists()
    if split_voice:
        ctx.step("Chuẩn bị model tách giọng", 0)
        separate.model(ctx.check)
    cues = prepare(ctx, v, s, fresh) if s.needs_cues else []
    cues = [c for c in cues if c["end"] > start and c["start"] < end]
    late, note = 0, ""
    if s.dub:
        ctx.step("Đọc lồng tiếng", 0.4)
        if hw.low_vram():
            hw.release_gpu(speech.whisper, speech._madlad)
        texts = [c["text"].strip() for c in cues]
        tts = (s.voice_rate, wd / "tts", ctx.span(0.4, 0.6), ctx.check)
        try:
            files = speech.tts_files(texts, s.voice, *tts)
        except speech.VoiceServiceError:
            if s.target_lang != "vi":
                raise
            ctx.step("Giọng online lỗi, đọc lại bằng giọng trên máy", 0.4)
            files = speech.tts_files(texts, speech.VIENEU_VOICE, *tts)
            note = " (giọng online lỗi nên đã dùng giọng trên máy)"
        late = speech.build_dub(cues, files, v["duration"], wd / "dub.wav", ctx.span(0.6, 0.65), ctx.check)
    if split_voice:
        ctx.step("Tách giọng khỏi nhạc", 0.65)
        separate.background(v["path"], wd / "background.flac", v["duration"], ctx.span(0.65, 0.8, v["duration"]), ctx.check)
    p = 0.8 if split_voice else 0.65
    has_ass = not s.audio_only and bool((s.subtitles and cues) or s.brand_text)
    w, h = out_size(v, s)
    if has_ass:
        (wd / "subs.ass").write_text(subtitles.to_ass(cues, w, h, s, v["duration"]), "utf-8")
    ctx.step("Xuất âm thanh" if s.audio_only else "Xuất video", p)
    args, dur = build_command(v, s, has_ass, s.dub, intro, outro)
    ext = ".mp3" if s.audio_only else ".mp4"
    part = wd / f"out.part{ext}"
    try:
        media.ffmpeg([*args, part], dur, ctx.span(p, 0.99, dur), ctx.cancelled, cwd=wd)
        info = None if s.audio_only else media.probe(part)
        out = media.unique(folder, f"{media.safe_name(v['title'])} [{s.target_lang}]", ext)
        shutil.move(part, out)  # thư mục lưu có thể ở ổ khác
    finally:
        part.unlink(missing_ok=True)
    if cues:
        lead = intro["duration"] if intro else 0
        out.with_suffix(".srt").write_text(subtitles.to_srt(
            [{**c, "start": lead + (max(c["start"], start) - start) / s.speed,
              "end": lead + (min(c["end"], end) - start) / s.speed} for c in cues]), "utf-8")
    if info:
        db.add_video(out, out.stem, "output", info, f"video:{v['id']}")
        if s.thumbnail:
            try:
                media.ffmpeg(["-ss", f"{dur * 0.3:.2f}", "-i", out, "-frames:v", "1", "-q:v", "2", out.with_suffix(".jpg")])
            except RuntimeError:
                note += " (không tạo được ảnh bìa)"
    if s.delete_source:
        note += drop_source(ctx.id, v)
    return out.name + note + (f" ({late} câu đọc không kịp, nên rút gọn lời dịch)" if late else "")


def split(ctx, v, seconds):
    ctx.step("Cắt video", 0)
    folder = media.unique(config.CLIPS, media.safe_name(v["title"], 60), "")
    folder.mkdir()
    media.ffmpeg(["-i", v["path"], "-map", "0:v:0", "-map", "0:a:0?", *media.encoder(), "-c:a", "aac",
                  "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-force_key_frames", f"expr:gte(t,n_forced*{seconds})",
                  "-forced-idr", "1", "-f", "segment", "-segment_time", seconds, "-reset_timestamps", "1", "%04d.mp4"],
                 v["duration"], ctx.span(0, 0.98, v["duration"]), ctx.cancelled, cwd=folder)
    n = 0
    for p in sorted(folder.glob("*.mp4")):
        try:
            info = media.probe(p)
        except ValueError:  # mẩu thừa ở cuối, không có khung hình
            continue
        n += 1
        db.add_video(p, f"{v['title']} - phần {n}", "clip", info, f"video:{v['id']}")
    return f"{n} clip"
