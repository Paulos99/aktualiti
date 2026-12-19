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

import article_json as aj
import auth
import briefs
import content
import images
import mcp
import metrika
import render
from store import LocalStore, NotFound, S3Store, get_json, put_json

log = logging.getLogger()
log.setLevel(logging.INFO)

DATA = auth.DATA
SITE_BUCKET = os.environ.get("SITE_BUCKET", "aktuality.ru")
LOCAL = os.environ.get("LOCAL") == "1"
COOKIE = "akt_s" if LOCAL else "__Host-akt_s"
ORIGINS = {"https://aktuality.ru", "https://www.aktuality.ru"} | ({"http://localhost:8080", "http://127.0.0.1:8080"} if LOCAL else set())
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
    if method != "GET" and path != "/mcp":
        if origin and origin not in ORIGINS:
            return _resp(403, {"error": "Запрос с чужого сайта"}, origin)
        if headers.get("x-akt") != "1":
            return _resp(403, {"error": "Нет заголовка запроса"}, origin)
    ip = ((event.get("requestContext") or {}).get("identity") or {}).get("sourceIp") \
        or headers.get("x-forwarded-for", "").split(",")[0].strip() or "-"
    q = event.get("queryStringParameters") or {}
    try:
        st = _store()
        if path == "/mcp":
            return mcp_endpoint(st, method, headers, event)
        return route(st, method, path, headers, q, event, origin, ip)
    except aj.ArticleErrors as e:
        n = len(e.errors)
        return _resp(400, {"error": f"В статье {n} {_plural(n, 'ошибка', 'ошибки', 'ошибок')}", "errors": e.errors,
                           "warnings": e.warnings}, origin)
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
    if path == "/blog/views" and method == "GET":
        return blog_views_get(st, q, origin)
    if path == "/blog/view" and method == "POST":
        return blog_view_inc(st, _body(event), origin)
    if path == "/health":
        return _resp(200, {"ok": True}, origin)

    # --- брифы заказчиков: публичная отправка ---
    mb = m(r"^/public/briefs/([a-z0-9-]{3,61})(/file)?$", path)
    if mb and method == "POST":
        b = briefs.find(st, DATA, mb.group(1))
        if not b:
            raise HttpError(404, "Такого брифа нет")
        raw = event.get("body") or ""
        if len(raw) > (briefs.MAX_FILE * 4 // 3 + 4096 if mb.group(2) else briefs.MAX_BODY * 2):
            raise HttpError(413, "Слишком большой запрос")
        upload = bool(mb.group(2))
        if not briefs.rate_ok(st, DATA, ip, "up" if upload else "sub", briefs.RATE_UPLOAD if upload else briefs.RATE_SUBMIT):
            raise HttpError(429, "Слишком много запросов. Попробуйте через час.")
        d = _body(event)
        code, out = briefs.upload(st, DATA, b, d) if upload else briefs.submit(st, DATA, b, d)
        return _resp(code, out, origin)
    mb = m(r"^/public/briefs/([a-z0-9-]{3,61})/config$", path)
    if mb and method == "GET":
        cfg = briefs.get_config(st, DATA, mb.group(1))
        if not cfg or not briefs.find(st, DATA, mb.group(1)):
            raise HttpError(404, "Такого брифа нет")
        return _resp(200, briefs.public_config(cfg), origin)
    mb = m(r"^/public/briefs/([a-z0-9-]{3,61})$", path)
    if mb and method == "GET":
        b = briefs.find(st, DATA, mb.group(1))
        if not b:
            raise HttpError(404, "Такого брифа нет")
        rec = get_json(st, DATA, f"briefs/answers/{b['slug']}") or {}
        return _resp(200, {"company": b["company"], "submitted": bool(rec.get("submits")), "updated_at": rec.get("updated_at")}, origin)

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
    if path == "/import/check" and method == "POST":
        doc = _body(event).get("article")
        errors, warnings, stats = aj.validate(doc)
        out = {"ok": not errors, "errors": errors, "stats": {"images": stats.get("images", 0)}}
        if not errors:
            art = aj.to_internal(doc, aj.resolve_images(st, doc, preview=True))
            art.update({"author": me, "created": int(time.time()), "updated": int(time.time()),
                        "slug": doc.get("slug") or content.slugify(art["title"])})
            art["reading_min"] = content.reading_minutes(art)
            out["html"] = render.render_article(art, [], preview=True)
            out["summary"] = {"title": art["title"], "slug": art["slug"], "reading_min": art["reading_min"]}
        return _resp(200, out, origin)
    if path == "/import" and method == "POST":
        art, warnings = create_from_doc(st, _body(event).get("article"), me, "json")
        return _resp(200, {"article": art, "warnings": warnings}, origin)
    if path == "/agent" and method == "GET":
        return _resp(200, {"token": auth.agent_info(st, user), "mcp_url": mcp_url(headers)}, origin)
    if path == "/agent/token" and method == "POST":
        tok = auth.create_agent_token(st, user["login"])
        info = auth.agent_info(st, auth.get_user(st, user["login"]))
        return _resp(200, {"token": info, "secret": tok, "mcp_url": mcp_url(headers)}, origin)
    if path == "/agent/token" and method == "DELETE":
        auth.revoke_agent_token(st, user["login"])
        return _resp(200, {"token": {"active": False}}, origin)
    mj = m(r"^/articles/([a-f0-9]{12})/json$", path)
    if mj and method == "GET":
        art = get_json(st, DATA, f"articles/{mj.group(1)}.json")
        if not art:
            raise HttpError(404, "Статья не найдена")
        return _resp(200, {"article": aj.from_internal(art), "filename": (art.get("slug") or art["id"]) + ".json"}, origin)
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
    if path == "/briefs" and method == "GET":
        return _resp(200, {"briefs": briefs.list_briefs(st, DATA)}, origin)
    if path == "/briefs" and method == "POST":
        code, out = briefs.create_custom(st, DATA, SITE_BUCKET, _body(event))
        return _resp(code, out, origin)
    mf = m(r"^/briefs/([a-z0-9-]{3,61})/files/([a-f0-9]{16})$", path)
    if mf and method == "GET":
        f = briefs.get_file(st, DATA, mf.group(1), mf.group(2))
        if not f:
            raise HttpError(404, "Файл не найден")
        return _resp(200, {"type": f[1], "data": base64.b64encode(f[0]).decode()}, origin)
    mbr = m(r"^/briefs/([a-z0-9-]{3,61})(/seen|/answers|/config)?$", path)
    if mbr:
        b = briefs.find(st, DATA, mbr.group(1))
        if not b:
            raise HttpError(404, "Бриф не найден")
        if mbr.group(2) == "/config":
            if method == "GET":
                cfg = briefs.get_config(st, DATA, b["slug"])
                if not cfg:
                    raise HttpError(404, "Этот бриф сделан вручную, в конструкторе он не открывается")
                return _resp(200, cfg, origin)
            if method == "PUT":
                code, out = briefs.update_custom(st, DATA, b, _body(event))
                return _resp(code, out, origin)
        if method == "DELETE" and not mbr.group(2):
            code, out = briefs.delete_custom(st, DATA, SITE_BUCKET, b)
            return _resp(code, out, origin)
        if method == "GET" and not mbr.group(2):
            return _resp(200, briefs.get_brief(st, DATA, b), origin)
        if method == "POST" and mbr.group(2) == "/seen":
            briefs.mark_seen(st, DATA, b["slug"])
            return _resp(200, {"ok": True}, origin)
        if method == "DELETE" and mbr.group(2) == "/answers":
            briefs.delete_answers(st, DATA, b["slug"])
            return _resp(200, {"ok": True}, origin)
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
                                   "published_at", "reading_min", "via")}


def edited_copy(art, d):
    art = dict(art)
    art["title"] = content.plain(d.get("title"))[:200]
    art["lead"] = content.plain(d.get("lead"))[:600]
    art["cover"] = content.clean_img(d.get("cover")) if d.get("cover") else None
    art["blocks"] = content.clean_blocks(d.get("blocks"))
    art["seo_title"] = content.plain(d.get("seo_title"))[:120]
    art["seo_desc"] = content.plain(d.get("seo_desc"))[:300]
    if "tags" in d:
        art["tags"] = [content.plain(t)[:40] for t in (d.get("tags") or []) if isinstance(t, str) and content.plain(t)][:10]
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
    raw = d.get("data") or ""
    kind = d.get("kind") if d.get("kind") in ("cover", "body") else "body"
    try:
        if (d.get("url") or "").strip():
            return images.store_image(st, images.fetch(d["url"].strip()), kind)
        return images.store_image(st, images.decode_data(raw), kind)
    except images.ImgError as e:
        msg = str(e)
        raise HttpError(400, msg[:1].upper() + msg[1:])


def _plural(n, a, b, c):
    n = abs(n) % 100
    x = n % 10
    if 10 < n < 20:
        return c
    if 1 < x < 5:
        return b
    return a if x == 1 else c


# ---------------- статья из JSON ----------------
EDIT_URL = "https://aktuality.ru/admin/#/edit/"


def _doc_content(st, doc):
    errors, warnings, _ = aj.validate(doc)
    if errors:
        raise aj.ArticleErrors(errors, warnings)
    imgs = aj.resolve_images(st, doc)
    fields = aj.to_internal(doc, imgs)
    fields["blocks"] = content.clean_blocks(fields["blocks"])
    if fields["cover"]:
        fields["cover"] = content.clean_img(fields["cover"])
    return fields, warnings


def create_from_doc(st, doc, me, via):
    """Новый черновик из JSON. via: json (загрузка в кабинете) или agent (через MCP)."""
    fields, warnings = _doc_content(st, doc)
    now = int(time.time())
    art = {"id": secrets.token_hex(6), "status": "draft", "author": me, "created": now, "updated": now, "via": via}
    art.update(fields)
    art["slug"] = unique_slug(st, art, (doc.get("slug") or "").strip() or art["title"])
    art["reading_min"] = content.reading_minutes(art)
    save_article(st, art)
    return art, warnings


def update_from_doc(st, art, doc, me):
    if art.get("status") == "published":
        raise HttpError(409, "Статья уже на сайте. Правки в опубликованную статью вносит человек в кабинете.")
    old_imgs = images_of(art)
    fields, warnings = _doc_content(st, doc)
    art.update(fields)
    art["slug"] = unique_slug(st, art, (doc.get("slug") or "").strip() or art["title"])
    art["reading_min"] = content.reading_minutes(art)
    art["updated"] = int(time.time())
    art["edited_by"] = dict(me, via="agent")
    save_article(st, art)
    keep = images_of(art)
    for a in all_articles(st):
        if a["id"] != art["id"]:
            keep |= images_of(a)
    for src in old_imgs - keep:
        st.delete(SITE_BUCKET, src.lstrip("/"))
    return art, warnings


# ---------------- MCP для ИИ-агентов ----------------
def mcp_url(headers=None):
    return "https://d5d1betb4qraln5a5q1e.g3ab4gln.apigw.yandexcloud.net/mcp"


SITE_PAGES = [
    ("https://aktuality.ru/", "Главная: сайты с кабинетом администратора для малого бизнеса"),
    ("https://aktuality.ru/#cabinet", "Кабинет администратора: демо модулей (цены и услуги, акции, афиша, расписание и запись, меню и стоп-лист)"),
    ("https://aktuality.ru/#benefits", "Польза: настоящие цены видны в Яндексе и Google, запись без звонка, правки без разработчика"),
    ("https://aktuality.ru/#niches", "Ниши и модули: общепит, сфера услуг, модули на выбор (QR-меню, бронь стола, онлайн-запись и другие)"),
    ("https://aktuality.ru/#doubts", "Если вы сомневаетесь: «это дорого», «у меня есть Яндекс Карты», «я не разберусь в кабинете»"),
    ("https://aktuality.ru/#how", "Что входит в работу и как идёт работа: пять шагов от знакомства до запуска"),
    ("https://aktuality.ru/#faq", "Частые вопросы: отличие от Tilda, что можно менять самому, видимость в Яндексе, сроки"),
    ("https://aktuality.ru/#order", "Форма заявки «Обсудим ваш сайт»"),
    ("https://kp.aktuality.ru/food/", "Готовое предложение для общепита: кафе, рестораны, бары, клубы"),
    ("https://kp.aktuality.ru/services/", "Готовое предложение для сферы услуг: салоны, автосервисы, музеи"),
    ("https://aktuality.ru/blog/", "Блог Актуалити"),
]


def _iso(ts):
    return datetime.fromtimestamp(ts, MSK).isoformat(timespec="minutes") if ts else None


def _site_file(st, key):
    try:
        return st.get(SITE_BUCKET, key).decode("utf-8")
    except NotFound:
        raise HttpError(503, "Файл ещё не выложен на сайт")


def _art_brief(a):
    out = {"id": a["id"], "title": a.get("title"), "status": "опубликована" if a.get("status") == "published" else "черновик",
           "slug": a.get("slug"), "author": (a.get("author") or {}).get("name"), "via_agent": a.get("via") == "agent",
           "updated": _iso(a.get("updated")), "edit_url": EDIT_URL + a["id"]}
    if a.get("status") == "published":
        out["url"] = f"https://aktuality.ru/blog/{a['slug']}/"
    return out


def mcp_tool(st, user, name, args):
    me = {"login": user["login"], "name": user.get("name", user["login"])}
    if name == "get_guide":
        return _site_file(st, "admin/skill.md")
    if name == "get_article_schema":
        return json.loads(_site_file(st, "admin/article.schema.json"))
    if name == "list_site_pages":
        pages = [{"url": u, "title": t} for u, t in SITE_PAGES]
        arts = [{"url": f"https://aktuality.ru/blog/{a['slug']}/", "title": a.get("title"), "lead": a.get("lead"),
                 "published": _iso(a.get("published_at"))} for a in published(st)]
        return {"pages": pages, "articles": arts,
                "hint": "Ставьте 2–4 ссылки на эти адреса там, где они по смыслу продолжают мысль. Ссылки на статьи блога пишите путём /blog/…/"}
    if name == "list_articles":
        status = args.get("status") or "all"
        arts = [a for a in all_articles(st) if status == "all" or a.get("status") == status]
        return {"articles": [_art_brief(a) for a in arts[:100]]}
    if name == "get_article":
        art = get_json(st, DATA, f"articles/{str(args.get('id') or '')[:12]}.json") if re.match(r"^[a-f0-9]{12}$", str(args.get("id") or "")) else None
        if not art:
            raise HttpError(404, "Статья не найдена. Список статей отдаёт list_articles.")
        return dict(_art_brief(art), article=aj.from_internal(art))
    if name == "validate_article":
        errors, warnings, stats = aj.validate(args.get("article"))
        return {"ok": not errors, "errors": errors,
                "note": "Проверен формат. Картинки по ссылкам скачаются при create_draft: ссылки должны открываться без входа."}
    if name == "create_draft":
        art, warnings = create_from_doc(st, args.get("article"), me, "agent")
        return {"ok": True, "id": art["id"], "title": art["title"], "slug": art["slug"], "edit_url": EDIT_URL + art["id"],
                "warnings": warnings,
                "message": f"Черновик сохранён. Отправьте человеку ссылку {EDIT_URL + art['id']}: он проверит статью и опубликует её в кабинете."}
    if name == "update_draft":
        aid = str(args.get("id") or "")
        art = get_json(st, DATA, f"articles/{aid}.json") if re.match(r"^[a-f0-9]{12}$", aid) else None
        if not art:
            raise HttpError(404, "Черновик не найден. Список статей отдаёт list_articles.")
        art, warnings = update_from_doc(st, art, args.get("article"), me)
        return {"ok": True, "id": art["id"], "edit_url": EDIT_URL + art["id"], "warnings": warnings}
    if name == "upload_image":
        if not (args.get("alt") or "").strip():
            raise HttpError(400, "Добавьте alt: коротко, что на картинке")
        img = upload_image(st, {"url": args.get("url"), "data": args.get("data"),
                                "kind": "cover" if args.get("kind") == "cover" else "body"})
        return {"url": "https://aktuality.ru" + img["src"], "width": img["w"], "height": img["h"], "alt": args["alt"].strip(),
                "hint": "Вставьте этот url в cover.url или в блок image. Повторно картинка не скачивается."}
    raise mcp.ToolMissing(name)


def mcp_endpoint(st, method, headers, event):
    hdr = {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"}
    if method != "POST":
        hdr["Allow"] = "POST"
        return {"statusCode": 405, "headers": hdr, "body": json.dumps({"error": "MCP работает через POST"}, ensure_ascii=False)}
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    a = headers.get("authorization", "")
    user = auth.get_agent_user(st, a[7:].strip() if a[:7].lower() == "bearer " else "")
    if not user:
        hdr["WWW-Authenticate"] = 'Bearer realm="aktuality"'
        body = mcp.error(None, -32001, "Нужен токен агента: Authorization: Bearer akt_… Токен выдаётся в кабинете aktuality.ru/admin, раздел «Агент».")
        return {"statusCode": 401, "headers": hdr, "body": json.dumps(body, ensure_ascii=False)}
    out, status = mcp.handle(raw, lambda name, args: mcp_tool(st, user, name, args), HttpError, aj.ArticleErrors)
    if out is None:
        return {"statusCode": 202, "headers": hdr, "body": ""}
    return {"statusCode": status, "headers": hdr, "body": json.dumps(out, ensure_ascii=False)}


# ---------------- Просмотры статей блога ----------------
_VIEW_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,120}$")
_VIEWS_KEY = "blog-views.json"


def _load_views(st):
    d = get_json(st, DATA, _VIEWS_KEY)
    return d if isinstance(d, dict) else {}


def _valid_view_slug(slug):
    s = str(slug or "").strip().lower()
    if not _VIEW_SLUG_RE.match(s):
        raise HttpError(400, "Некорректный slug статьи")
    return s


def blog_views_get(st, q, origin):
    data = _load_views(st)
    if q.get("slugs"):
        out = {}
        for raw in str(q.get("slugs")).split(",")[:100]:
            s = raw.strip().lower()
            if _VIEW_SLUG_RE.match(s):
                out[s] = int(data.get(s) or 0)
        return _resp(200, {"views": out}, origin)
    slug = _valid_view_slug(q.get("slug"))
    return _resp(200, {"slug": slug, "views": int(data.get(slug) or 0)}, origin)


def blog_view_inc(st, body, origin):
    slug = _valid_view_slug((body or {}).get("slug"))
    data = _load_views(st)
    n = int(data.get(slug) or 0) + 1
    data[slug] = n
    put_json(st, DATA, _VIEWS_KEY, data)
    return _resp(200, {"slug": slug, "views": n}, origin)
