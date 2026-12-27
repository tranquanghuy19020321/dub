import json

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import config, db, jobs, media, render, separate, speech, subtitles
from app.main import app
from app.settings import RenderSettings

H = {"host": f"127.0.0.1:{config.PORT}"}
INFO = {"duration": 10.0, "width": 641, "height": 360, "has_audio": True}


@pytest.fixture
def api():
    return TestClient(app, headers=H)  # không chạy lifespan nên không có luồng nền


@pytest.fixture
def vid(tmp_path):
    p = config.DOWNLOADS / f"{tmp_path.name}.mp4"
    p.write_bytes(b"x")
    return db.add_video(p, "Tên", "raw", INFO)


def test_srt_roundtrip():
    c = [{"start": 1.5, "end": 3661.25, "src": "a", "text": "Xin chào"}]
    got = subtitles.from_srt("\ufeff" + subtitles.to_srt(c).replace("\n", "\r\n"))
    assert (got[0]["start"], got[0]["end"], got[0]["text"]) == (1.5, 3661.25, "Xin chào")
    with pytest.raises(ValueError):
        subtitles.from_srt("linh tinh")


def test_split_words():
    c = subtitles.split_words([(0, .5, " Hello"), (.5, 1, " world."), (1.1, 1.5, " Next"), (4, 4.5, " far")])
    assert [x["src"] for x in c] == ["Hello world.", "Next", "far"]
    assert all(x["end"] - x["start"] <= 6 for x in subtitles.split_words([(i, i + 1, "a") for i in range(30)]))


def test_merge_short():
    c = [{"start": 0, "end": 1, "src": "你对王不惑"}, {"start": 1, "end": 2, "src": "做了什么"},
         {"start": 5, "end": 5.5, "src": "他"}, {"start": 9, "end": 12, "src": "只会找我"}]
    got = subtitles.merge_short(c)
    assert [(x["start"], x["end"], x["src"]) for x in got] == [(0, 2, "你对王不惑 做了什么"), (5, 5.5, "他"), (9, 12, "只会找我")]
    assert subtitles.merge_short(got) == got
    assert all(x["end"] - x["start"] <= 7 for x in subtitles.merge_short([{"start": i, "end": i + .5, "src": "a"} for i in range(30)]))


def test_build_dub_places_wavs(tmp_path):
    files = []
    for i in range(3):
        p = tmp_path / f"{i}.wav"
        speech._write_wav(np.full(speech.SR // 2, 0.5, np.float32), speech.SR, 0, p)
        files.append(p)
    cues = [{"start": 0}, {"start": 1}, {"start": 2}]
    assert speech.build_dub(cues, [*files[:2], tmp_path / "none.wav"], 3, tmp_path / "dub.wav", lambda _: None, lambda: None) == 0
    a = speech._read_wav(tmp_path / "dub.wav")
    assert a[int(0.2 * speech.SR)] > 10000 and a[int(1.2 * speech.SR)] > 10000 and not a[int(2.2 * speech.SR)]


def test_vieneu_falls_back_to_cpu_when_gpu_runs_out(tmp_path, monkeypatch):
    import threading

    class Gpu:
        sample_rate = speech.SR

        def infer_batch(self, texts, voice, batch_size):
            raise RuntimeError("CUDA out of memory")

    class Cpu:
        sample_rate = speech.SR

        def infer(self, text, voice):
            return np.full(100, 0.1, np.float32)
    monkeypatch.setattr(speech, "_gpu_tts", Gpu)
    monkeypatch.setattr(speech, "_cpu", lambda i: (Cpu(), threading.Lock()))
    monkeypatch.setattr(speech.hw, "tts_gpu_batch", lambda: 8)
    monkeypatch.setattr(speech.hw, "release_gpu", lambda *_: None)
    monkeypatch.setattr(speech.hw, "tts_cpu_plan", lambda: (3, 2))
    seen = []
    fs = speech.tts_files([f"câu {i}" for i in range(10)] + ["..."], speech.VIENEU_VOICE, 0, tmp_path, seen.append, lambda: None)
    assert all(f.exists() for f in fs[:10]) and not fs[10].exists() and seen[-1] == 1


def test_cpu_plan_fits_machine(monkeypatch):
    from app import hw
    for cores, ram, want in [(2, 3.0, 1), (4, 8.0, 1), (14, 7.6, 3), (16, 3.5, 1)]:
        monkeypatch.setattr(hw, "physical_cores", lambda c=cores: c)
        monkeypatch.setattr(hw, "free_ram_gb", lambda r=ram: r)
        k, th = hw.tts_cpu_plan()
        assert k == want and 1 <= th <= 8


def test_ass_neutralises_tags():
    s = RenderSettings(brand_text="{\\b1}x")
    ev = subtitles.to_ass([{"start": 0, "end": 1, "text": "{\\pos(0,0)}hi\nyo"}], 100, 100, s, 5).split("[Events]")[1]
    assert "{" not in ev and "\\" not in ev


def test_black_band_follows_subtitles():
    cues = [{"start": 0, "end": 1, "text": "hi"}]
    s = RenderSettings(cover="box", cover_pad_x=2, cover_pad_y=1)
    ass = subtitles.to_ass(cues, 1000, 500, s, 5)
    style = next(x for x in ass.splitlines() if x.startswith("Style: Sub")).split(",")
    assert style[5] == "&H00000000" and style[15] == "3"  # hộp đen đặc
    assert r"Sub,,0,0,0,,{\xbord10\ybord5}hi" in ass
    v = {"path": "a.mp4", "width": 640, "height": 360, "duration": 4, "has_audio": True}
    cmd = " ".join(render.build_command(v, s, True, False)[0])
    assert "drawbox" not in cmd
    # Không có phụ đề thì vẫn là dải cố định cả chiều ngang
    assert "drawbox" in " ".join(render.build_command(v, s.model_copy(update={"subtitles": False}), False, False)[0])


def test_place():
    assert speech.place(1, 3, 0, 1) == (1, 1.0)
    at, tempo = speech.place(1, 3, 1.5, 2)
    assert at == 1.5 and 1.3 < tempo < 1.6
    assert speech.place(1, 1.1, 0, 9)[1] == 1.6


def test_batches_keep_order():
    x = [str(i) * 10 for i in range(25)]
    assert sum(speech.batches(x, 50, 60), []) == x


def test_sentences():
    assert speech.sentences("你好,王总?我来了!", "zh") == ["你好，王总？", "我来了！"]
    assert speech.sentences("It costs 3.5 USD. Ok?", "en") == ["It costs 3.5 USD.", "Ok?"]
    assert speech.sentences("", "en") == [""]
    assert speech.sentences("你说 是哪三个字", "zh") == ["你说，是哪三个字。"]


def test_voice_failure_falls_back_for_whole_video(vid, monkeypatch):
    used = []

    def tts(texts, voice, *_):
        used.append(voice)
        if voice != speech.VIENEU_VOICE:
            raise speech.VoiceServiceError("x")
        raise media.Cancelled  # tới đây là đủ, không cần xuất thật
    monkeypatch.setattr(speech, "tts_files", tts)
    render.save_cues(vid, "vi", [{"start": 0, "end": 1, "src": "a", "text": "b"}])
    with pytest.raises(media.Cancelled):
        render.render(jobs.Ctx(10**6), db.video(vid), RenderSettings(voice="vi-VN-HoaiMyNeural"))
    assert used == ["vi-VN-HoaiMyNeural", speech.VIENEU_VOICE]


def test_claude_retries_only_missing_lines():
    asked = []

    def ask(_, payload, __):
        ids = [x["id"] for x in json.loads(payload)["lines"]]
        asked.append(ids)
        return {"lines": [{"id": i, "text": f"t{i}"} for i in ids if len(asked) > 1 or i != 1] + [{"id": 99, "text": "x"}]}
    assert speech._claude(ask, ["a", "b", "c"], [1, 1, 1], "vi", "", "", [], None) == ["t0", "t1", "t2"]
    assert asked == [[0, 1, 2], [1]]


def test_vieneu_voices():
    assert RenderSettings().voice == speech.VIENEU_VOICE
    for v in speech.VIENEU:
        RenderSettings(voice=v)


def test_seconds_for():
    assert render.seconds_for([{"start": 0, "end": 1}, {"start": 2, "end": 3}], 60) == [2, 2.5]


def test_safe_name():
    assert media.safe_name("a/b:c?. ") == "a b c"
    assert media.safe_name("CON") == "_CON"


@pytest.mark.parametrize("bad", [{"music": "../x.mp3"}, {"logo": "C:x"}, {"target_lang": "auto"}, {"sub_color": "red"}, {"speed": 9}])
def test_settings_reject(bad):
    with pytest.raises(ValidationError):
        RenderSettings(**bad)


def test_command_without_any_audio():
    v = {**INFO, "has_audio": False, "path": "a.mp4"}
    args, dur = render.build_command(v, RenderSettings(dub=False, speed=2), False, False)
    assert "-an" in args and dur == 5


def test_edited_cues_survive(vid):
    cues = [{"start": 0, "end": 1, "src": "a", "text": "sửa tay"}]
    render.save_cues(vid, "vi", cues)
    assert render.prepare(None, db.video(vid), RenderSettings(translator="claude")) == cues


def test_channel_diff():
    assert [x["id"] for x in jobs.diff_channel(["a"], [{"id": "c"}, {"id": "b"}, {"id": "a"}])] == ["b", "c"]


def test_cancel_queued_then_retry():
    j = jobs.add("split", "t", {"video": 1, "seconds": 5})
    jobs.cancel(j)
    assert db.one("SELECT status FROM jobs WHERE id=?", j)["status"] == "cancelled"
    assert jobs.retry(j) == 1 and not jobs.Ctx(j).cancelled()


def test_batch_restarts_when_queue_is_empty():
    db.run("UPDATE jobs SET status='done'")
    a, b = (jobs.add("split", "t", {"video": 1, "seconds": 5}) for _ in range(2))
    assert jobs.batch == {a, b}
    jobs.cancel(a)
    jobs.cancel(b)
    c = jobs.add("split", "t", {"video": 1, "seconds": 5})
    assert jobs.batch == {c}
    jobs.cancel(c)


def test_eta(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(jobs.time, "monotonic", lambda: now[0])
    ctx = jobs.Ctx(10**6)
    ctx.step("Xuất video", 0.65)
    f = ctx.span(0.65, 0.99, 200)
    for i in range(21):
        f(i / 100)
        now[0] += 1
    assert jobs.eta[10**6]["last"] and abs(jobs.eta[10**6]["left"] - 80) < 1
    assert "/200 giây · 2.0x" in jobs.activity[-1][2]
    f(0)  # chạy lại từ đầu: không được lấy tốc độ âm
    ctx.step("Khác", 0)
    assert 10**6 not in jobs.eta


def test_progress_api(api):
    assert set(api.get("/api/progress").json()) == {"usage", "eta", "batch", "log"}


@pytest.mark.parametrize("h", [{"host": "evil.com"}, {"origin": "http://evil.com"}, {"sec-fetch-site": "cross-site"}])
def test_foreign_sites_blocked(api, h):
    assert api.post("/api/jobs/clear", headers=h).status_code == 403


def test_api_rejects_bad_input(api, vid):
    assert api.post("/api/download", json={"items": [{"url": "file:///c:/x"}]}).status_code == 400
    assert api.post("/api/upload?kind=video&name=../../x.exe", content=b"x").status_code == 400
    assert api.post("/api/upload?kind=video&name=x.mp4", content=b"junk").status_code == 400
    assert api.put(f"/api/videos/{vid}/cues/vi", json={"cues": [{"start": 2, "end": 1}]}).status_code == 400
    assert api.get(f"/api/videos/{vid}/cues/xx").status_code == 400


def test_delete_only_touches_data_dir(api, tmp_path):
    f = tmp_path / "mine.mp4"
    f.write_bytes(b"x")
    i = db.add_video(f, "ngoài", "raw", INFO)
    assert api.delete(f"/api/videos/{i}").status_code == 200 and f.exists()


def test_delete_blocked_while_queued(api, vid):
    jobs.add("render", "t", {"video": vid, "settings": {}})
    assert api.delete(f"/api/videos/{vid}").status_code == 400


def test_preset_roundtrip(api):
    s = RenderSettings(speed=1.2).model_dump()
    assert api.post("/api/presets", json={"name": "m/1", "settings": s}).status_code == 200
    assert api.get("/api/presets").json()["m/1"]["speed"] == 1.2
    api.post("/api/presets/delete", json={"name": "m/1"})
    assert "m/1" not in api.get("/api/presets").json()


@pytest.mark.parametrize("bad", [{"out_dir": "abc"}, {"intro": "../x.mp4"}, {"sub_font": "X,1"}, {"brand_color": "red"}, {"zoom": 5}])
def test_new_settings_reject(bad):
    with pytest.raises(ValidationError):
        RenderSettings(**bad)


def test_trim_too_much(api, vid):
    s = RenderSettings(trim_start=6, trim_end=6).model_dump()
    assert api.post("/api/render", json={"videos": [vid], "settings": s}).status_code == 400


def test_render_many_languages(api, vid):
    s = RenderSettings().model_dump()
    langs = [{"lang": "vi", "voice": "vi-VN-NamMinhNeural"}, {"lang": "en", "voice": "en-US-AriaNeural"}]
    n = len(db.rows("SELECT id FROM jobs"))
    assert api.post("/api/render", json={"videos": [vid], "settings": s, "langs": [{"lang": "xx", "voice": "a"}]}).status_code == 400
    assert api.post("/api/render", json={"videos": [vid], "settings": s, "langs": langs}).status_code == 200
    got = [json.loads(j["params"])["settings"] for j in db.rows("SELECT params FROM jobs ORDER BY id")[n:]]
    assert [(x["target_lang"], x["voice"]) for x in got] == [("vi", "vi-VN-NamMinhNeural"), ("en", "en-US-AriaNeural")]


def test_assets(api):
    (config.ASSETS / "a.mp3").write_bytes(b"x")
    assert "a.mp3" in api.get("/api/assets").json()["music"]
    assert api.delete("/api/assets/..%5Cstudio.db").status_code == 404
    api.post("/api/presets", json={"name": "dùng", "settings": RenderSettings(music="a.mp3").model_dump()})
    assert api.delete("/api/assets/a.mp3").status_code == 400
    api.post("/api/presets/delete", json={"name": "dùng"})
    assert api.delete("/api/assets/a.mp3").status_code == 200 and not (config.ASSETS / "a.mp3").exists()


def test_open_outputs_never_runs_files(api, tmp_path):
    f = tmp_path / "x.exe"
    f.write_bytes(b"x")
    assert api.post("/api/open-outputs", json={"dir": str(f)}).status_code == 400


def test_source_kept_while_other_jobs_need_it(vid):
    v = db.video(vid)
    j = jobs.add("render", "t", {"video": vid, "settings": {}})
    assert "giữ" in render.drop_source(0, v) and db.video(vid)
    db.run("UPDATE jobs SET status='done' WHERE id=?", j)
    assert "đã xoá" in render.drop_source(0, v)
    with pytest.raises(ValueError):
        db.video(vid)


def _clip(path, size, seconds, audio=True):
    media.ffmpeg(["-f", "lavfi", "-i", f"testsrc=s={size}:d={seconds}:r=25", *(["-f", "lavfi", "-i", f"sine=d={seconds}"] if audio else []),
                  "-pix_fmt", "yuv420p", path])


@pytest.mark.parametrize("opt, size, seconds", [
    ({}, (640, 360), 4),
    ({"trim_start": 1, "trim_end": 1, "speed": 2}, (640, 360), 1),
    ({"upscale": True, "zoom": 1.2, "vivid": True, "mirror": True, "cover": "blur"}, (1920, 1080), 4),
    ({"aspect": "9:16", "brand_text": "@kenh", "brand_run": True, "sub_box": True, "thumbnail": True}, (1080, 1920), 4),
    ({"intro": "in.mp4", "outro": "ou.mp4", "trim_start": 1}, (640, 360), 5.5),
    ({"intro": "in.mp4", "original_volume": 0}, (640, 360), 5),
    ({"intro": "in.mp4", "aspect": "9:16"}, (1080, 1920), 5),
    ({"cover": "box", "cover_pad_x": 3}, (640, 360), 4),
])
def test_real_render(tmp_path, opt, size, seconds):
    _clip(config.ASSETS / "in.mp4", "320x240", 1, audio=False)
    _clip(config.ASSETS / "ou.mp4", "360x640", 1.5)
    src = config.DOWNLOADS / f"{tmp_path.name}.mp4"
    _clip(src, "640x360", 4)
    v = db.video(db.add_video(src, "Thử", "raw", media.probe(src)))
    render.save_cues(v["id"], "vi", [{"start": 0.2, "end": 1.5, "src": "a", "text": "Một"}, {"start": 2, "end": 3.5, "src": "b", "text": "Hai"}])
    out = tmp_path / "ra đây"
    render.render(jobs.Ctx(10**6), v, RenderSettings(dub=False, **{"original_volume": 1, **opt}, out_dir=str(out)))
    f = next(out.glob("*.mp4"))
    info = media.probe(f)
    assert (info["width"], info["height"]) == size and abs(info["duration"] - seconds) < 0.2
    assert f.with_suffix(".jpg").exists() == bool(opt.get("thumbnail"))


def test_real_audio_only(tmp_path):
    src = config.DOWNLOADS / f"{tmp_path.name}.mp4"
    _clip(src, "320x240", 2)
    v = db.video(db.add_video(src, "Tiếng", "raw", media.probe(src)))
    s = RenderSettings(dub=False, original_volume=1, audio_only=True, out_dir=str(tmp_path / "o"))
    render.render(jobs.Ctx(10**6), v, s)
    assert [p.suffix for p in (tmp_path / "o").iterdir()] == [".mp3"]
    with pytest.raises(ValueError):
        render.build_command(v, s.model_copy(update={"original_volume": 0}), False, False)


def test_background_keeps_length_and_timing(tmp_path, monkeypatch):
    """Model giả trả nguyên đầu vào: ghép các đoạn lại phải ra đúng tiếng gốc, không lệch, không hở."""
    import numpy as np
    monkeypatch.setattr(separate, "model", lambda _: None)
    monkeypatch.setattr(separate, "_session", lambda _: lambda x: x)
    src, out = tmp_path / "a.wav", tmp_path / "background.flac"
    media.ffmpeg(["-f", "lavfi", "-i", "aevalsrc=0.4*sin(2*PI*t*(200+40*t)):d=13.7:s=44100", "-ac", "2", src])
    separate.background(src, out, 13.7, lambda _: None, lambda: None)

    def pcm(p):
        raw = tmp_path / (p.stem + ".raw")
        media.ffmpeg(["-i", p, "-f", "f32le", "-ac", "2", raw])
        return np.fromfile(raw, np.float32).reshape(-1, 2)
    a, b = pcm(src), pcm(out)
    assert a.shape == b.shape and abs(b / separate.GAIN - a)[200:-200].max() < 0.02
    assert sorted(p.suffix for p in tmp_path.iterdir()) == [".flac", ".raw", ".raw", ".wav"]


def test_background_cancel_leaves_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(separate, "model", lambda _: None)
    monkeypatch.setattr(separate, "_session", lambda _: lambda x: x)
    src = tmp_path / "a.wav"
    media.ffmpeg(["-f", "lavfi", "-i", "sine=d=8", src])

    def stop():
        raise media.Cancelled
    with pytest.raises(media.Cancelled):
        separate.background(src, tmp_path / "background.flac", 8, lambda _: None, stop)
    assert [p.name for p in tmp_path.iterdir()] == ["a.wav"]


def test_login_cookie_status(tmp_path, monkeypatch):
    from app import login
    monkeypatch.setattr(login, "COOKIES", tmp_path / "c.txt")
    far = 4102444800
    login._save([{"domain": ".youtube.com", "name": "LOGIN_INFO", "value": "x", "path": "/", "secure": True, "httpOnly": True, "expires": far},
                 {"domain": ".bilibili.com", "name": "SESSDATA", "value": "x", "path": "/", "expires": 1},  # hết hạn
                 {"domain": "www.xiaohongshu.com", "name": "a1", "value": "x", "path": "/", "session": True, "expires": -1}])
    st = {k: v["status"] for k, v in login.status()["items"].items()}
    assert st["youtube"] == "ok" and st["bilibili"] == "no" and st["xiaohongshu"] == "unknown" and st["tiktok"] == "free"
    assert not login._match("notyoutube.com", "youtube.com") and login._match(".m.youtube.com", "youtube.com")


def test_keyword_search_only_where_supported():
    from app import download
    with pytest.raises(ValueError):
        download.preview("mèo", 3, search="tiktok")


def test_semi_auto_srt_roundtrip(api, vid):
    from app import render
    t = {"lang": "en", "cues": [{"start": 0.0, "end": 1.0, "src": "Hello", "text": ""}, {"start": 3.0, "end": 4.0, "src": "Bye", "text": ""}]}
    render._save(render.work_dir(vid) / "transcript2.auto.json", t)
    d = api.get(f"/api/videos/{vid}/cues/vi").json()
    assert d["draft"] and d["src_count"] == 2 and [c["text"] for c in d["cues"]] == ["", ""]
    srt = api.get(f"/api/videos/{vid}/srt-src")
    assert "Hello" in srt.text and "filename*=UTF-8''" in srt.headers["content-disposition"]
    vi = srt.text.replace("Hello", "Xin chào").replace("Bye", "Tạm biệt")
    r = api.put(f"/api/videos/{vid}/srt/vi", content=vi.encode()).json()
    assert r == {"count": 2, "matched": True}
    d = api.get(f"/api/videos/{vid}/cues/vi").json()
    assert not d["draft"] and d["edited"] and [(c["src"], c["text"]) for c in d["cues"]] == [("Hello", "Xin chào"), ("Bye", "Tạm biệt")]


def test_delete_job_row_keeps_video(api, vid):
    jid = jobs.add("render", "x", {"video": vid, "settings": RenderSettings().model_dump()})
    assert api.delete(f"/api/jobs/{jid}").status_code == 400  # đang chờ: phải huỷ trước
    jobs.cancel(jid)
    assert api.delete(f"/api/jobs/{jid}").status_code == 200
    assert not db.one("SELECT 1 FROM jobs WHERE id=?", jid) and db.video(vid)


def test_render_uses_imported_srt_without_translator(vid, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("không được gọi bộ dịch")
    monkeypatch.setattr(speech, "translate", boom)
    monkeypatch.setattr(speech, "transcribe", boom)
    for lang, text in (("vi", "Xin chào"), ("en", "Hello")):
        render.save_cues(vid, lang, [{"start": 0.0, "end": 1.0, "src": "你好", "text": text}])
        got = render.prepare(None, db.video(vid), RenderSettings(target_lang=lang, voice="en-US-AriaNeural" if lang == "en" else RenderSettings().voice))
        assert got[0]["text"] == text


# ---------- Douyin ----------
def test_douyin_ids():
    from app import douyin
    assert douyin.aweme_id("https://www.douyin.com/jingxuan?modal_id=7713144276187696393") == "7713144276187696393"
    assert douyin.aweme_id("https://www.douyin.com/video/7713144276187696393?previous_page=x") == "7713144276187696393"
    assert douyin.aweme_id("https://www.iesdouyin.com/share/video/7713144276187696393/") == "7713144276187696393"
    assert douyin.aweme_id("https://www.douyin.com/user/MS4wLjABAAAA") is None
    assert douyin.is_douyin("https://www.douyin.com/x") and not douyin.is_douyin("https://notdouyin.com/x")


def test_douyin_x_gorgon_reference():
    from app import douyin  # giá trị mẫu từ tests/test_xgorgon.py của jiji262/douyin-downloader
    assert douyin.x_gorgon("aweme_id=7712098280662909291&aid=1128&device_id=1", 1764300000) \
        == "0404d0e400019d208d1c1704a5760372721ccf34c46291da37dc"
    assert douyin.x_gorgon("a=1&b=2", 1700000001, cookie="sessionid=abc") == "0404d0e40001117d92271704a58bb48e0041cf34c452cc98ca95"


def test_douyin_sources():
    from app import douyin
    pa = lambda w, h, *u: {"play_addr": {"width": w, "height": h, "url_list": list(u)}, "bit_rate": w}
    a = {"video": {"play_addr": {"uri": "v03"}, "bit_rate": [pa(1282, 720, "https://c/720"), pa(1922, 1080, "https://c/1080", "https://c/playwm")]}}
    s = douyin.sources(a, 1080)
    assert "ratio=1080p" in s[0] and "video_id=v03" in s[0] and s[-1] == "https://c/1080"  # bỏ link có logo
    assert "ratio=720p" in douyin.sources(a, 720)[0] and douyin.sources(a, 720)[-1] == "https://c/720"
    assert "ratio=default" in douyin.sources(a, 2160)[0]
    with pytest.raises(RuntimeError, match="ảnh"):
        douyin.sources({"video": {}, "images": [{}]}, 1080)