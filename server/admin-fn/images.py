"""Картинки статей: приём из base64 или по ссылке, проверка, сжатие в WebP и выкладка в бакет сайта."""
import base64
import io
import ipaddress
import os
import re
import secrets
import socket
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from store import NotFound

SITE_BUCKET = os.environ.get("SITE_BUCKET", "aktuality.ru")
MSK = timezone(timedelta(hours=3))
MAX_BYTES = 8 * 1024 * 1024
OWN_RE = re.compile(r"^(?:https?://(?:www\.)?aktuality\.ru)?(/blog/img/[a-z0-9/_-]+\.webp)$")
UA = "Mozilla/5.0 (compatible; AktualityBot/1.0; +https://aktuality.ru/)"


class ImgError(Exception):
    pass


def decode_data(raw):
    """data:image/...;base64,... или голый base64 -> байты."""
    raw = (raw or "").strip()
    if raw.startswith("data:"):
        head, _, raw = raw.partition(",")
        if ";base64" not in head:
            raise ImgError("картинка в data: должна быть в base64")
    raw = re.sub(r"\s+", "", raw)
    if len(raw) > MAX_BYTES * 4 // 3 + 16:
        raise ImgError("картинка больше 8 МБ")
    try:
        return base64.b64decode(raw, validate=True)
    except ValueError:
        raise ImgError("не получилось прочитать base64")


def _check_host(url):
    u = urllib.parse.urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ImgError("ссылка должна начинаться с http:// или https://")
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80))
    except OSError:
        raise ImgError(f"сайт {u.hostname} не найден")
    if os.environ.get("LOCAL") == "1" and os.environ.get("IMG_FETCH_ANY_IP") == "1":
        return  # локальный стенд за прокси с адресами 198.18.x.x
    for i in infos:
        ip = ipaddress.ip_address(i[4][0])
        if not ip.is_global:
            raise ImgError("ссылка ведёт во внутреннюю сеть, такую картинку не скачать")


class _Redir(urllib.request.HTTPRedirectHandler):
    max_redirections = 4

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_host(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_Redir)


def fetch(url):
    _check_host(url)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "image/webp,image/jpeg,image/png,image/*;q=0.8"})
    try:
        with _opener.open(req, timeout=15) as r:
            n = r.headers.get("Content-Length")
            if n and n.isdigit() and int(n) > MAX_BYTES:
                raise ImgError("картинка больше 8 МБ")
            data = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        raise ImgError(f"сайт ответил ошибкой {e.code}, картинку не скачать")
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError):
        raise ImgError("сайт с картинкой не ответил")
    if len(data) > MAX_BYTES:
        raise ImgError("картинка больше 8 МБ")
    return data


def store_image(st, data, kind="body"):
    """Байты картинки -> WebP в бакете сайта. Возвращает {src, sm?, w, h}."""
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 40_000_000
    if len(data) > MAX_BYTES:
        raise ImgError("картинка больше 8 МБ")
    try:
        im = Image.open(io.BytesIO(data))
        if im.format not in ("JPEG", "PNG", "WEBP", "GIF", "MPO", "AVIF", "HEIF"):
            raise ImgError("формат не подходит, нужны JPG, PNG или WebP")
        im = ImageOps.exif_transpose(im)
    except ImgError:
        raise
    except Exception:
        raise ImgError("это не похоже на картинку, подойдут JPG, PNG или WebP")
    if im.width < 200 or im.height < 120:
        raise ImgError(f"картинка слишком маленькая ({im.width}×{im.height}), нужна хотя бы 800 px по ширине")
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
    maxw = 1600 if kind == "cover" else 1440
    stamp = datetime.now(MSK).strftime("%Y%m")
    name = secrets.token_hex(6)
    out = {}
    for suffix, w in (("", maxw), ("-sm", 800)):
        if suffix and im.width <= 900:
            continue
        cur = im
        if im.width > w:
            cur = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        buf = io.BytesIO()
        cur.save(buf, "WEBP", quality=80, method=5)
        key = f"blog/img/{stamp}/{name}{suffix}.webp"
        st.put(SITE_BUCKET, key, buf.getvalue(), "image/webp", "public, max-age=31536000, immutable")
        if suffix:
            out["sm"] = "/" + key
        else:
            out.update({"src": "/" + key, "w": cur.width, "h": cur.height})
    return out


def own_image(st, url):
    """Картинка уже лежит у нас в /blog/img/: узнаём размер и малую копию."""
    from PIL import Image
    m = OWN_RE.match(url or "")
    if not m:
        return None
    path = m.group(1)
    try:
        data = st.get(SITE_BUCKET, path.lstrip("/"))
    except NotFound:
        raise ImgError("такой картинки на aktuality.ru нет")
    im = Image.open(io.BytesIO(data))
    out = {"src": path, "w": im.width, "h": im.height}
    if im.width > 900 and not path.endswith("-sm.webp"):
        out["sm"] = path[:-5] + "-sm.webp"
    return out


def resolve(st, spec, kind="body"):
    """spec: {url} или {data}. Возвращает {src, sm?, w, h}."""
    url = (spec.get("url") or "").strip()
    if url:
        own = own_image(st, url)
        if own:
            return own, False
        return store_image(st, fetch(url), kind), True
    return store_image(st, decode_data(spec.get("data")), kind), True


def drop(st, img):
    for k in ("src", "sm"):
        if img.get(k):
            st.delete(SITE_BUCKET, img[k].lstrip("/"))
