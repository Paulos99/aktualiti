"""API кабинета aktuality.ru: вход, статьи блога, картинки, аналитика.
Работает в Yandex Cloud Functions за API Gateway (api.aktuality.ru)."""
import base64
import io
import json
import logging
import os
import re
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import auth
import content
import metrika
import render
from store import LocalStore, NotFound, S3Store, get_json, put_json

log = logging.getLogger()
log.setLevel(logging.INFO)

DATA = auth.DATA
SITE_BUCKET = os.environ.get("SITE_BUCKET", "aktuality.ru")
LOCAL = os.environ.get("LOCAL") == "1"
COOKIE = "akt_s" if LOCAL else "__Host-akt_s"
ORIGINS = {"https://aktuality.ru", "https://www.aktuality.ru"} | ({"http://localhost:8080"} if LOCAL else set())
MSK = timezone(timedelta(hours=3))

_token = {"v": None}


def _store():
    if os.environ.get("STORE") == "local":
        return LocalStore(os.environ["STORE_ROOT"])
    return S3Store(lambda: _token["v"] or os.environ.get("IAM_TOKEN", ""))


class HttpError(Exception):
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status, self.msg = status, msg


# ---------------- HTTP ----------------
def _resp(status, payload, origin, cookie=None):
    h = {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store", "Vary": "Origin",
         "X-Content-Type-Options": "nosniff"}
    if origin in ORIGINS:
        h.update({"Access-Control-Allow-Origin": origin, "Access-Control-Allow-Credentials": "true",
                  "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS",
                  "Access-Control-Allow-Headers": "Content-Type, X-Akt, Authorization", "Access-Control-Max-Age": "600"})
    if cookie is not None:
        h["Set-Cookie"] = cookie
    return {"statusCode": status, "headers": h, "body": json.dumps(payload, ensure_ascii=False),
            "isBase64Encoded": False}


def _cookie(value, max_age):
    sec = "" if LOCAL else "; Secure"
    return f"{COOKIE}={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}{sec}"


def _get_token(headers):
    # API живёт на другом домене (apigw.yandexcloud.net), поэтому сессия ходит в заголовке Authorization.
    a = headers.get("authorization", "")
    if a[:7].lower() == "bearer ":
        return a[7:].strip() or None
    return _get_cookie(headers)


def _get_cookie(headers):
    raw = headers.get("cookie", "")
    for part in raw.split(";"):
        k, _, v = part.strip().partition("=")
        if k == COOKIE:
            return v
    return None


def _path(event):
    pp = event.get("pathParams") or event.get("params") or event.get("pathParameters") or {}
    if pp.get("proxy") is not None:
        return "/" + pp["proxy"].lstrip("/")
    p = event.get("url") or event.get("path") or "/"
    return p.split("?")[0]


def _body(event):
    b = event.get("body") or ""
    if event.get("isBase64Encoded"):
        b = base64.b64decode(b).decode("utf-8")
    if not b:
        return {}
    try:
        d = json.loads(b)
    except ValueError:
        raise HttpError(400, "Не получилось прочитать запрос")
    if not isinstance(d, dict):
        raise HttpError(400, "Не получилось прочитать запрос")
    return d


def handler(event, context):
    if context is not None and getattr(context, "token", None):
        _token["v"] = context.token.get("access_token")
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    origin = headers.get("origin", "")
    method = (event.get("httpMethod") or "GET").upper()
    if method == "OPTIONS":
        return _resp(204, {}, origin)
    path = _path(event)
    if method != "GET":
        if origin and origin not in ORIGINS:
            return _resp(403, {"error": "Запрос с чужого сайта"}, origin)
        if headers.get("x-akt") != "1":
            return _resp(403, {"error": "Нет заголовка запроса"}, origin)
    ip = ((event.get("requestContext") or {}).get("identity") or {}).get("sourceIp") \
        or headers.get("x-forwarded-for", "").split(",")[0].strip() or "-"
    q = event.get("queryStringParameters") or {}
    try:
        st = _store()
        return route(st, method, path, headers, q, event, origin, ip)
    except HttpError as e:
        return _resp(e.status, {"error": e.msg}, origin)
    except metrika.NoToken:
        return _resp(503, {"error": "Метрика ещё не подключена", "code": "no_metrika"}, origin)
    except Exception:
        log.exception("fail %s %s", method, path)
        return _resp(500, {"error": "Что-то пошло не так. Попробуйте ещё раз через минуту."}, origin)


def route(st, method, path, headers, q, event, origin, ip):
    m = re.match
    # --- без входа ---
    if path == "/auth/login" and method == "POST":
        return login(st, _body(event), origin, ip)
    if path == "/auth/setup" and method == "GET":
        u = auth.check_setup_token(st, q.get("token"))
        if not u:
            raise HttpError(404, "Ссылка устарела или уже использована. Попросите новую.")
        return _resp(200, {"login": u["login"], "name": u.get("name")}, origin)
    if path == "/auth/setup" and method == "POST":
        d = _body(event)
        pw = d.get("password") or ""
        if len(pw) < 10 or len(pw) > 200:
            raise HttpError(400, "Пароль должен быть не короче 10 символов")
        u = auth.use_setup_token(st, d.get("token"), pw)
        if not u:
            raise HttpError(404, "Ссылка устарела или уже использована. Попросите новую.")
        tok = auth.create_session(st, u["login"])
        return _resp(200, {"login": u["login"], "name": u.get("name"), "token": tok}, origin, _cookie(tok, auth.SESSION_TTL))
    if path == "/health":
        return _resp(200, {"ok": True}, origin)

    # --- дальше только со входом ---
    tok = _get_token(headers)
    user = auth.get_session_user(st, tok)
    if not user:
        return _resp(401, {"error": "Нужно войти"}, origin)
    me = {"login": user["login"], "name": user.get("name", user["login"])}

    if path == "/auth/me":
        return _resp(200, me, origin)
    if path == "/auth/logout" and method == "POST":
        auth.drop_session(st, tok)
        return _resp(200, {"ok": True}, origin, _cookie("", 0))
    if path == "/articles" and method == "GET":
        return _resp(200, {"articles": [summary(a) for a in all_articles(st)]}, origin)
    if path == "/articles" and method == "POST":
        now = int(time.time())
        art = {"id": secrets.token_hex(6), "title": "", "lead": "", "cover": None, "blocks": [], "slug": "",
               "seo_title": "", "seo_desc": "", "status": "draft", "author": me, "created": now, "updated": now}
        save_article(st, art)
        return _resp(200, art, origin)
    mm = m(r"^/articles/([a-f0-9]{12})(/publish|/unpublish)?$", path)
    if mm:
        art = get_json(st, DATA, f"articles/{mm.group(1)}.json")
        if not art:
            raise HttpError(404, "Статья не найдена")
        act = mm.group(2)
        if method == "GET" and not act:
            return _resp(200, art, origin)
        if method == "PUT" and not act:
            art = apply_edit(st, art, _body(event), me)
            return _resp(200, art, origin)
        if method == "POST" and act == "/publish":
            return _resp(200, publish(st, art, me), origin)
        if method == "POST" and act == "/unpublish":
            return _resp(200, unpublish(st, art), origin)
        if method == "DELETE" and not act:
            delete_article(st, art)
            return _resp(200, {"ok": True}, origin)
    if path == "/preview" and method == "POST":
        d = _body(event)
        art = edited_copy({"author": me, "created": int(time.time()), "slug": "predprosmotr"}, d)
        art["updated"] = int(time.time())
        others = [a for a in published(st) if a["id"] != d.get("id")]
        return _resp(200, {"html": render.render_article(art, others[:2], preview=True)}, origin)
    if path == "/images" and method == "POST":
        return _resp(200, upload_image(st, _body(event)), origin)
    if path == "/analytics/site" and method == "GET":
        return _resp(200, metrika.site_summary(_days(q)), origin)
    if path == "/analytics/articles" and method == "GET":
        stats = metrika.articles(_days(q))
        arts = [summary(a) for a in published(st)]
        return _resp(200, {"period": stats["period"], "stats": stats["articles"], "articles": arts}, origin)
    raise HttpError(404, "Нет такого адреса")


def _days(q):
    try:
        d = int(q.get("days") or 30)
    except ValueError:
        d = 30
    return d if d in (7, 30, 90) else 30


def login(st, d, origin, ip):
    lg = (d.get("login") or "").strip().lower()
    pw = d.get("password") or ""
    wait = auth.is_locked(st, lg, ip)
    if wait:
        mins = max(1, round(wait / 60))
        raise HttpError(429, f"Слишком много попыток. Попробуйте через {mins} мин.")
    u = auth.get_user(st, lg)
    if not u or not auth.check_password(pw, u.get("password")):
        auth.note_fail(st, lg, ip)
        raise HttpError(401, "Неверный логин или пароль")
    auth.clear_fails(st, lg)
    tok = auth.create_session(st, lg)
    return _resp(200, {"login": u["login"], "name": u.get("name"), "token": tok}, origin, _cookie(tok, auth.SESSION_TTL))


# ---------------- статьи ----------------
def save_article(st, art):
    put_json(st, DATA, f"articles/{art['id']}.json", art)


def all_articles(st):
    keys = st.list(DATA, "articles/")
    with ThreadPoolExecutor(8) as ex:
        arts = [a for a in ex.map(lambda k: get_json(st, DATA, k), keys) if a]
    return sorted(arts, key=lambda a: -a.get("updated", 0))


def published(st):
    arts = [a for a in all_articles(st) if a.get("status") == "published"]
    return sorted(arts, key=lambda a: -(a.get("published_at") or 0))


def summary(a):
    return {k: a.get(k) for k in ("id", "title", "lead", "slug", "status", "author", "cover", "created", "updated",
                                   "published_at", "reading_min")}


def edited_copy(art, d):
    art = dict(art)
    art["title"] = content.plain(d.get("title"))[:200]
    art["lead"] = content.plain(d.get("lead"))[:600]
    art["cover"] = content.clean_img(d.get("cover")) if d.get("cover") else None
    art["blocks"] = content.clean_blocks(d.get("blocks"))
    art["seo_title"] = content.plain(d.get("seo_title"))[:120]
    art["seo_desc"] = content.plain(d.get("seo_desc"))[:300]
    art["reading_min"] = content.reading_minutes(art)
    return art


def unique_slug(st, art, wanted):
    base = content.slugify(wanted or art["title"])
    taken = {a.get("slug") for a in all_articles(st) if a["id"] != art["id"]}
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    return slug


def apply_edit(st, art, d, me):
    art = edited_copy(art, d)
    want = (d.get("slug") or "").strip()
    if want or not art.get("slug") or art.get("status") != "published":
        art["slug"] = unique_slug(st, art, want or art["title"])
    art["updated"] = int(time.time())
    art["edited_by"] = me
    save_article(st, art)
    if art.get("status") == "published":
        write_page(st, art)
        rebuild_index(st)
    return art


def publish(st, art, me):
    if not art.get("title"):
        raise HttpError(400, "Добавьте заголовок, без него статью не опубликовать")
    if not art.get("blocks"):
        raise HttpError(400, "В статье пока нет текста")
    if not art.get("slug"):
        art["slug"] = unique_slug(st, art, art["title"])
    art["status"] = "published"
    art["published_at"] = art.get("published_at") or int(time.time())
    art["updated"] = int(time.time())
    save_article(st, art)
    write_page(st, art)
    rebuild_index(st)
    return art


def unpublish(st, art):
    art["status"] = "draft"
    art["updated"] = int(time.time())
    for s in {art.get("live_slug"), art.get("slug")} - {None, ""}:
        st.delete(SITE_BUCKET, f"blog/{s}/index.html")
    art.pop("live_slug", None)
    save_article(st, art)
    rebuild_index(st)
    return art


def images_of(art):
    out = set()
    for img in [art.get("cover")] + [b for b in art.get("blocks", []) if b.get("type") == "img"]:
        if img:
            out.update(x for x in (img.get("src"), img.get("sm")) if x)
    return out


def delete_article(st, art):
    if art.get("status") == "published":
        unpublish(st, art)
    keep = set()
    for a in all_articles(st):
        if a["id"] != art["id"]:
            keep |= images_of(a)
    for src in images_of(art) - keep:
        st.delete(SITE_BUCKET, src.lstrip("/"))
    st.delete(DATA, f"articles/{art['id']}.json")


def write_page(st, art):
    others = [a for a in published(st) if a["id"] != art["id"]]
    old = art.get("live_slug")
    st.put(SITE_BUCKET, f"blog/{art['slug']}/index.html", render.render_article(art, others[:2]),
           "text/html; charset=utf-8")
    if old and old != art["slug"]:
        st.delete(SITE_BUCKET, f"blog/{old}/index.html")
    if old != art["slug"]:
        art["live_slug"] = art["slug"]
        save_article(st, art)


def rebuild_index(st):
    arts = published(st)
    st.put(SITE_BUCKET, "blog/index.html", render.render_index(arts), "text/html; charset=utf-8")
    st.put(SITE_BUCKET, "blog/sitemap.xml", render.render_sitemap(arts), "application/xml; charset=utf-8")


# ---------------- картинки ----------------
def upload_image(st, d):
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 40_000_000
    raw = d.get("data") or ""
    if "," in raw[:100]:
        raw = raw.split(",", 1)[1]
    try:
        data = base64.b64decode(raw)
    except ValueError:
        raise HttpError(400, "Не получилось прочитать картинку")
    if len(data) > 8 * 1024 * 1024:
        raise HttpError(413, "Картинка слишком большая, нужна до 8 МБ")
    try:
        im = Image.open(io.BytesIO(data))
        im = ImageOps.exif_transpose(im)
    except Exception:
        raise HttpError(400, "Это не похоже на картинку. Подойдут JPG, PNG или WebP.")
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
    kind = d.get("kind") if d.get("kind") in ("cover", "body") else "body"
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
