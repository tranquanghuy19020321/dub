"""Tải video Douyin không qua yt-dlp (yt-dlp đòi cookie mới mà không tự lấy được).

Cách làm theo jiji262/douyin-downloader (core/douyin_mobile.py): đăng ký ẩn danh một
thiết bị Android, rồi gọi API app lấy chi tiết video, ký bằng X-Gorgon. Không cần cookie,
không cần đăng nhập.

X-Gorgon (bản 0404) viết lại theo Ivan494/douyin-live-recorder src/signer/gorgon.py:

    MIT License

    Copyright (c) 2026 Ivan494

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.
"""
import binascii
import json
import os
import re
import threading
import time
import uuid
from hashlib import md5
from urllib.parse import urlencode, urlparse

HOSTS = ("douyin.com", "iesdouyin.com")

# ---------- X-Gorgon ----------
_KEY = (0x1E, 0x00, 0xE0, 0xE4, 0x93, 0x45, 0x01, 0xD0)
_N = 0x14  # 5 từ 4 byte: query, body, cookie, 0, khronos
_PREFIX = "0404{:02x}{:02x}0001".format(_KEY[7], _KEY[3])


def _table():
    t, carry = list(range(256)), None
    for i in range(256):
        v = 0 if i == 0 else carry if carry else t[i - 1]
        if v == 0x55 and i != 1 and carry != 0x55:
            v = 0
        idx = (v + i + _KEY[i % 8]) % 256
        carry = idx if idx < i else None
        t[i] = t[idx]
    return tuple(t)


_TABLE = _table()


def _rev8(v):
    return int(f"{v:08b}"[::-1], 2)


def _md5_4(s):
    return list(md5(s.encode()).digest()[:4]) if s else [0] * 4


def x_gorgon(query, khronos, body="", cookie=""):
    """query: chuỗi truy vấn đúng như sẽ gửi; khronos: giây, cũng gửi trong header X-Khronos."""
    p = list(md5(query.encode()).digest()[:4]) + _md5_4(body) + _md5_4(cookie) + [0] * 4 + list(int(khronos).to_bytes(4, "big"))
    work, out, prev = list(_TABLE), list(p), 0
    for i in range(_N):
        prev = (_TABLE[i + 1] + prev) % 256
        work[i + 1] = work[prev]
        out[i] = p[i] ^ work[(work[prev] * 2) % 256]
    for i in range(_N):
        sw = ((out[i] & 0xF) << 4) | (out[i] >> 4)
        out[i] = ~(_rev8(sw ^ out[(i + 1) % _N]) ^ _N) & 0xFF
    return _PREFIX + bytes(out).hex()


# ---------- nhận link ----------
def is_douyin(url):
    h = (urlparse(url).hostname or "").lower()
    return any(h == x or h.endswith("." + x) for x in HOSTS)


def aweme_id(url):
    """Mã video trong link: /video/ID, /note/ID, ?modal_id=ID (trang Đề xuất, Tìm kiếm...), /share/video/ID.
    Link rút gọn v.douyin.com được mở ra trước. Không phải video lẻ (kênh, playlist) thì trả None."""
    if (urlparse(url).hostname or "").lower() == "v.douyin.com":
        url = _expand(url)
    m = re.search(r"[?&#]modal_id=(\d{8,})", url) or re.search(r"/(?:share/)?(?:video|note|slides)/(\d{8,})", url)
    return m and m.group(1)


def _expand(url):
    import httpx
    with httpx.Client(timeout=10, follow_redirects=False, headers={"User-Agent": _UA}) as c:
        for _ in range(5):
            r = c.get(url)
            loc = r.headers.get("location")
            if not loc:
                return str(r.url)
            url = str(r.url.join(loc))
            if is_douyin(url) and (urlparse(url).hostname or "") != "v.douyin.com":
                return url
    return url


# ---------- API app ----------
_V = 390500
_UA = (f"com.ss.android.ugc.aweme/{_V} (Linux; U; Android 13; zh_CN; Pixel 6; Build/TQ3A.230805.001; "
       "Cronet/TTNetVersion:6b6f6e6e 2024-04-10 QuicVersion:47946d2a 2024-03-28)")
_Q = {"aid": "1128", "app_name": "aweme", "version_code": str(_V), "version_name": "39.5.0", "device_platform": "android",
      "os": "android", "os_version": "13", "ssmix": "a", "language": "zh", "channel": "wandoujia_aweme",
      "device_type": "Pixel 6", "device_brand": "google", "resolution": "1080*2400", "dpi": "420", "host_abi": "arm64-v8a",
      "manifest_version_code": str(_V), "update_version_code": str(_V), "ac": "wifi", "app_type": "normal"}
_device, _lock = None, threading.Lock()


def _headers(query, khronos, body=""):
    h = {"User-Agent": _UA, "X-Gorgon": x_gorgon(query, khronos, body), "X-Khronos": str(khronos),
         "sdk-version": "2", "passport-sdk-version": "203226"}
    if body:
        h["Content-Type"] = "application/json; charset=utf-8"
        h["X-SS-STUB"] = md5(body.encode()).hexdigest().upper()
    return h


def _now():
    t = time.time()
    return int(t), str(int(t * 1000))


def _register(c):
    """Đăng ký ẩn danh một thiết bị Android, dùng lại cho mọi lần tải tới khi bị từ chối."""
    cdid, oud = str(uuid.uuid4()), binascii.hexlify(os.urandom(8)).decode()
    k, rt = _now()
    q = urlencode({**_Q, "cpu_support64": "true", "cdid": cdid, "openudid": oud, "ts": str(k), "_rticket": rt})
    head = {"display_name": "抖音", "aid": 1128, "channel": _Q["channel"], "package": "com.ss.android.ugc.aweme",
            "app_version": "39.5.0", "version_code": _V, "manifest_version_code": _V, "update_version_code": _V,
            "os": "Android", "os_version": "13", "os_api": 33, "device_model": "Pixel 6", "device_brand": "google",
            "cpu_abi": "arm64-v8a", "density_dpi": 420, "resolution": "1080x2400", "language": "zh", "region": "CN",
            "tz_name": "Asia/Shanghai", "cdid": cdid, "openudid": oud, "clientudid": str(uuid.uuid4()), "req_id": str(uuid.uuid4())}
    body = json.dumps({"magic_tag": "ss_app_log", "header": head, "_gen_time": k}, ensure_ascii=False, separators=(",", ":"))
    # Chữ ký tính trên đúng chuỗi query này nên phải gửi nguyên văn, không để thư viện mã hoá lại
    r = c.post("https://log.snssdk.com/service/2/device_register/?" + q, content=body.encode(), headers=_headers(q, k, body))
    d = r.json() if r.status_code == 200 and r.content else {}
    did, iid = str(d.get("device_id_str") or ""), str(d.get("install_id_str") or "")
    if not did.strip("0") or not iid.strip("0"):
        raise RuntimeError(f"Douyin không cấp mã thiết bị (HTTP {r.status_code}), thử lại sau")
    return {"device_id": did, "iid": iid, "cdid": cdid, "openudid": oud}


def detail(aid):
    """Thông tin video (aweme_detail) từ API app."""
    import httpx
    global _device
    with httpx.Client(timeout=15, follow_redirects=False) as c:
        for _ in range(2):
            with _lock:
                if _device is None:
                    _device = _register(c)
                dev = _device
            k, rt = _now()
            q = urlencode({**_Q, "aweme_id": aid, "is_guest_mode": "0", "minor_status": "0", **dev, "ts": str(k), "_rticket": rt})
            r = c.get("https://api.amemv.com/aweme/v1/aweme/detail/?" + q, headers=_headers(q, k))
            if r.status_code != 200:
                raise RuntimeError(f"Douyin trả lỗi HTTP {r.status_code}, thử lại sau")
            try:
                d = r.json()
            except ValueError:  # 200 mà rỗng: thiết bị bị từ chối, đăng ký cái khác
                with _lock:
                    if _device is dev:
                        _device = None
                continue
            a = d.get("aweme_detail")
            if d.get("status_code") or not isinstance(a, dict) or str(a.get("aweme_id")) != str(aid):
                why = (d.get("filter_detail") or {}).get("detail_msg") or d.get("status_msg") or ""
                raise RuntimeError(f"Douyin không trả video {aid}: đã xoá, để riêng tư hoặc bị chặn. {why}".strip())
            return a
    raise RuntimeError("Douyin từ chối yêu cầu, thử lại sau ít phút")


# ---------- chọn chất lượng ----------
def _clean(url):
    return not re.search(r"playwm|watermark=1|dy-water|owner_watermark", url, re.I)


def streams(a):
    """[(cạnh ngắn, bitrate, [link...])] từ tốt tới kém, bỏ bản có logo."""
    v = a.get("video") or {}
    out = []
    for b in v.get("bit_rate") or []:
        pa = b.get("play_addr") or {}
        urls = [u for u in pa.get("url_list") or [] if u and _clean(u)]
        w, h = pa.get("width") or 0, pa.get("height") or 0
        if urls:
            out.append((min(w, h) if w and h else 0, b.get("bit_rate") or 0, urls))
    if not out:  # không có danh sách mức chất lượng: dùng link mặc định
        pa = v.get("play_addr") or {}
        urls = [u for u in pa.get("url_list") or [] if u and _clean(u)]
        if urls:
            out.append((min(v.get("width") or 0, v.get("height") or 0), 0, urls))
    return sorted(out, key=lambda x: (x[0], x[1]), reverse=True)


_PLAY = ("https://aweme.snssdk.com", "https://www.douyin.com")


def sources(a, quality):
    """Link tải theo thứ tự thử. Trước hết là /aweme/v1/play/ với ratio: danh sách bit_rate API trả
    lúc có lúc không có mức 1080p, còn play luôn cho h264 đúng mức xin. Quá 1080 thì xin bản gốc
    (ratio=default, nặng gấp nhiều lần). Cuối cùng mới tới link CDN trong bit_rate."""
    v = a.get("video") or {}
    uri = (v.get("play_addr") or {}).get("uri") or v.get("vid")
    s = streams(a)
    if not uri and not s:
        if a.get("images"):
            raise RuntimeError("Link này là bài đăng ảnh, không có video")
        raise RuntimeError("Douyin không trả link video nào")
    ratio = "default" if quality > 1080 else next((f"{r}p" for r in (1080, 720, 540) if r <= quality), "540p")
    out = [f"{h}/aweme/v1/play/?" + urlencode({"video_id": uri, "ratio": ratio, "line": "0", "is_play_url": "1",
                                                "watermark": "0", "source": "PackSourceEnum_PUBLISH"})
           for h in _PLAY] if uri else []
    best = next((x for x in s if x[0] <= quality), s[-1] if s else None)
    return out + (best[2] if best else [])


def title(a):
    t = re.sub(r"\s*#\S+", "", a.get("desc") or "").strip()  # bỏ hashtag
    return t or f"douyin {a.get('aweme_id')}"


def info(a):
    """Một dòng xem trước, cùng dạng download.preview trả về."""
    v, st = a.get("video") or {}, a.get("statistics") or {}
    cover = ((v.get("cover") or v.get("origin_cover") or {}).get("url_list") or [""])[0]
    return {"id": f"Douyin:{a['aweme_id']}", "url": f"https://www.douyin.com/video/{a['aweme_id']}", "title": title(a),
            "duration": round((v.get("duration") or 0) / 1000) or None, "views": st.get("play_count"), "thumb": cover}


def fetch(urls, path, on_progress, check):
    """Tải về path, thử lần lượt các máy chủ. on_progress(done, total, speed); check() ném lỗi nếu bị huỷ."""
    import httpx
    head = {"User-Agent": _UA, "Referer": "https://www.douyin.com/", "Accept": "*/*"}
    part = path.with_name(path.name + ".part")
    last = None
    for u in urls:
        try:
            with httpx.stream("GET", u, headers=head, timeout=httpx.Timeout(30, read=60), follow_redirects=True) as r:
                if r.status_code != 200:
                    last = f"HTTP {r.status_code}"
                    continue
                total, done, t0 = int(r.headers.get("content-length") or 0), 0, time.monotonic()
                with part.open("wb") as f:
                    for chunk in r.iter_bytes(1 << 20):
                        check()
                        f.write(chunk)
                        done += len(chunk)
                        on_progress(done, total, done / max(time.monotonic() - t0, 1e-3))
                if total and done < total:
                    last = "tải thiếu"
                    continue
            part.replace(path)
            return
        except httpx.HTTPError as e:
            last = type(e).__name__
        finally:
            part.unlink(missing_ok=True)
    raise RuntimeError(f"Không tải được file video từ Douyin ({last})")
