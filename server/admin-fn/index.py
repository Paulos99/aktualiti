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
import assistant
import auth
import briefs
import content
import images
import mcp
import metrika
import oauth
import pages
import render
import social
from store import LocalStore, NotFound, S3Store, get_json, put_json

log = logging.getLogger()
log.setLevel(logging.INFO)

DATA = auth.DATA
SITE_BUCKET = os.environ.get("SITE_BUCKET", "aktuality.ru")
LOCAL = os.environ.get("LOCAL") == "1"
COOKIE = "akt_s" if LOCAL else "__Host-akt_s"
ORIGINS = {"https://aktuality.ru", "https://www.aktuality.ru"} | ({"http://localhost:8080"} if LOCAL else set())
def _local_origin(origin):
    return LOCAL and bool(re.match(r"^http://(localhost|127\.0\.0\.1):\d+$", origin or ""))
MSK = timezone(timedelta(hours=3))
SAFE_BODY = 3_200_000  # байт тела запроса; лимит шлюза 3 670 016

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
    if origin in ORIGINS or _local_origin(origin):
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
    if method != "GET" and path != "/mcp" and not oauth.is_oauth_path(path):
        if origin and origin not in ORIGINS and not _local_origin(origin):
            return _resp(403, {"error": "Запрос с чужого сайта"}, origin)
        if headers.get("x-akt") != "1":
            return _resp(403, {"error": "Нет заголовка запроса"}, origin)
    # тело больше SAFE_BODY шлюз не пропустит (лимит 3 670 016 байт); если запрос всё же дошёл, отвечаем понятной ошибкой с CORS
    raw_body = event.get("body") or ""
    if isinstance(raw_body, str) and len(raw_body) > (SAFE_BODY * 4 // 3 if event.get("isBase64Encoded") else SAFE_BODY):
        return _resp(413, {"error": "Запрос слишком большой: в нём тяжёлые картинки или очень длинный текст. Уменьшите картинки или разделите статью.", "code": "too_big"}, origin)
    ip = ((event.get("requestContext") or {}).get("identity") or {}).get("sourceIp") \
        or headers.get("x-forwarded-for", "").split(",")[0].strip() or "-"
    q = event.get("queryStringParameters") or {}
    try:
        st = _store()
        if path == "/mcp":
            return mcp_endpoint(st, method, headers, event)
        if oauth.is_oauth_path(path):
            return oauth.handle(st, method, path, headers, event, ip)
        return route(st, method, path, headers, q, event, origin, ip)
    except aj.ArticleErrors as e:
        n = len(e.errors)
        return _resp(400, {"error": f"В статье {n} {_plural(n, 'ошибка', 'ошибки', 'ошибок')}", "errors": e.errors,
                           "warnings": e.warnings}, origin)
    except social.BadRequest as e:
        return _resp(400, {"error": str(e)}, origin)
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
    if path == "/users" and method == "GET":
        others = [u for u in auth.list_users(st) if u["login"] != me["login"]]
        others.sort(key=lambda u: u["name"].lower())
        return _resp(200, {"users": others}, origin)
    mu = m(r"^/users/([a-z][a-z0-9_-]{1,31})/setup-link$", path)
    if mu and method == "POST":
        target_login = mu.group(1)
        if target_login == me["login"]:
            raise HttpError(403, "Себе ссылку выдать нельзя")
        target = auth.get_user(st, target_login)
        if not target:
            raise HttpError(404, "Такого пользователя нет")
        token = auth.make_setup_token(st, target_login, target.get("name") or target_login)
        base = origin.rstrip("/") + "/admin/" if LOCAL and origin else "https://aktuality.ru/admin/"
        return _resp(200, {"login": target_login, "name": target.get("name") or target_login,
                           "url": base + "#/setup/" + token,
                           "expires": int(time.time()) + auth.SETUP_TTL}, origin)
    if path == "/auth/logout" and method == "POST":
        auth.drop_session(st, tok)
        return _resp(200, {"ok": True}, origin, _cookie("", 0))
    if path == "/articles" and method == "GET":
        out = []
        for a in all_articles(st):
            row = summary(a)
            row["social"] = social.article_social_brief(st, DATA, a)
            out.append(row)
        return _resp(200, {"articles": out}, origin)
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
                code, out = briefs.update_custom(st, DATA, b, _body(event), SITE_BUCKET)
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
    # --- автопостинг в Telegram и ВК ---
    if path == "/social/status" and method == "GET":
        return _resp(200, social.status(), origin)
    if path == "/social/check" and method == "POST":
        return _resp(200, social.check_access(st, DATA), origin)
    if path == "/social/migrate" and method == "POST":
        d = _body(event)
        req_nets = d.get("nets") or ["tg"]
        if "vk" in req_nets and not social.vk_enabled():
            raise HttpError(400, social.VK_DISABLED_MSG)
        nets = tuple(n for n in social.active_nets() if n in req_nets) or ("tg",)
        dry = d.get("dry_run") is not False
        try:
            pause = min(max(float(d.get("pause", 3)), 0), 10)
            limit = min(max(int(d.get("limit", 1)), 1), 5)
        except (TypeError, ValueError):
            raise HttpError(400, "Неверные параметры переноса")
        return _resp(200, social.migrate_step(st, DATA, SITE_BUCKET, nets, limit, dry, pause), origin)
    ms = re.match(r"^/articles/([a-f0-9]{12})/social/(tg|vk)$", path)
    if ms and method == "POST":
        # кнопка «ТГ» или «ВК»: только своя площадка, на сайт статья не выкладывается
        if ms.group(2) == "vk" and not social.vk_enabled():
            raise HttpError(400, social.VK_DISABLED_MSG)
        art = get_json(st, DATA, f"articles/{ms.group(1)}.json")
        if not art:
            raise HttpError(404, "Статья не найдена")
        # resend=true: в кабинете подтвердили «отправить ещё раз»
        resend = ms.group(2) == "tg" and _body(event).get("resend") is True
        return _resp(200, social.send_draft(st, DATA, SITE_BUCKET, art, ms.group(2), resend=resend), origin)
    if path == "/social/posts" and method == "GET":
        return _resp(200, {"posts": social.posts_all(st, DATA), "status": social.status()}, origin)
    if path == "/social/posts" and method == "POST":
        return _resp(200, social.post_create(st, DATA, _body(event), me), origin)
    if path == "/social/upload" and method == "POST":
        return _resp(200, social.upload_start(st, DATA, _body(event)), origin)
    mu = re.match(r"^/social/upload/([a-f0-9]{16})(/finish)?$", path)
    if mu and method == "POST":
        if mu.group(2):
            return _resp(200, social.upload_finish(st, DATA, mu.group(1)), origin)
        return _resp(200, social.upload_part(st, DATA, mu.group(1), _body(event)), origin)
    mf2 = re.match(r"^/social/media/([a-f0-9]{16})$", path)
    if mf2 and method == "GET":
        meta = social.media_meta(st, DATA, mf2.group(1))
        if not meta or not meta.get("ready"):
            raise HttpError(404, "Файл не найден")
        return _resp(200, {"type": meta["ctype"], "data": base64.b64encode(social.media_bytes(st, DATA, mf2.group(1))).decode()}, origin)
    mp = re.match(r"^/social/posts/([a-f0-9]{12})(/approve|/unapprove|/publish)?$", path)
    if mp:
        p = social.post_get(st, DATA, mp.group(1))
        if not p:
            raise HttpError(404, "Материал не найден")
        act = mp.group(2)
        if method == "GET" and not act:
            return _resp(200, p, origin)
        if method == "PUT" and not act:
            return _resp(200, social.post_update(st, DATA, p, _body(event), me), origin)
        if method == "DELETE" and not act:
            social.post_delete(st, DATA, p)
            return _resp(200, {"ok": True}, origin)
        if method == "POST" and act == "/approve":
            return _resp(200, social.post_approve(st, DATA, p, me), origin)
        if method == "POST" and act == "/unapprove":
            return _resp(200, social.post_unapprove(st, DATA, p), origin)
        if method == "POST" and act == "/publish":
            return _resp(200, social.post_publish(st, DATA, p, _body(event)), origin)
    # --- встроенный ассистент «Алиса» ---
    if path == "/assistant/state" and method == "GET":
        return _resp(200, assistant.get_state(st, DATA), origin)
    if path == "/assistant/config" and method == "PUT":
        return _resp(200, assistant.save_config(st, DATA, _body(event), me), origin)
    if path == "/assistant/message" and method == "POST":
        d = _body(event)
        try:
            out = assistant.send_message(
                st, DATA, user, d.get("text"),
                run_tool=lambda name, args: mcp_tool(st, user, name, args),
            )
            return _resp(200, out, origin)
        except ValueError as e:
            raise HttpError(400, str(e))
        except RuntimeError as e:
            raise HttpError(502, str(e))
    if path == "/assistant/voice" and method == "POST":
        d = _body(event)
        try:
            out = assistant.handle_voice_message(
                st, DATA, user, d.get("audio"), d.get("mime") or "audio/wav",
                d.get("sample_rate") or 16000,
                run_tool=lambda name, args: mcp_tool(st, user, name, args),
            )
            return _resp(200, out, origin)
        except ValueError as e:
            raise HttpError(400, str(e))
        except RuntimeError as e:
            raise HttpError(502, str(e))
    ma = re.match(r"^/assistant/audio/([a-f0-9]{16})$", path)
    if ma and method == "GET":
        try:
            raw, ctype = assistant.get_audio(st, DATA, ma.group(1))
        except NotFound:
            raise HttpError(404, "Голосовое не найдено")
        return _resp(200, {"type": ctype, "data": base64.b64encode(raw).decode("ascii")}, origin)
    if path == "/assistant/realtime-ticket" and method == "POST":
        return _resp(200, assistant.issue_realtime_ticket(st, DATA, user), origin)
    if path == "/assistant/realtime-log" and method == "POST":
        d = _body(event)
        return _resp(200, assistant.append_realtime_log(st, DATA, user, d.get("items") or []), origin)
    if path == "/analytics/site" and method == "GET":
        d, d1, d2 = _period_args(q)
        return _resp(200, metrika.site_summary(d, d1, d2), origin)
    if path == "/analytics/articles" and method == "GET":
        d, d1, d2 = _period_args(q)
        stats = metrika.articles(d, d1, d2)
        arts = [summary(a) for a in published(st)]
        return _resp(200, {"period": stats["period"], "stats": stats["articles"], "articles": arts}, origin)
    if path == "/analytics/funnel" and method == "GET":
        d, d1, d2 = _period_args(q)
        return _resp(200, metrika.funnel(d, d1, d2), origin)
    if path == "/analytics/events" and method == "GET":
        d, d1, d2 = _period_args(q)
        return _resp(200, metrika.events(d, d1, d2), origin)
    if path == "/analytics/breakdown" and method == "GET":
        d, d1, d2 = _period_args(q)
        return _resp(200, metrika.breakdown(d, q.get("slice"), d1, d2), origin)
    if path == "/analytics/form-errors" and method == "GET":
        d, d1, d2 = _period_args(q)
        return _resp(200, metrika.form_errors(d, d1, d2), origin)
    if path == "/analytics/goals" and method == "GET":
        d, d1, d2 = _period_args(q)
        return _resp(200, metrika.metrika_goals(d, d1, d2), origin)
    raise HttpError(404, "Нет такого адреса")


def _days(q):
    try:
        d = int(q.get("days") or 30)
    except ValueError:
        d = 30
    return d if d in (7, 30, 90) else 30


def _period_args(q):
    d1 = (q.get("date1") or "").strip()[:10] or None
    d2 = (q.get("date2") or "").strip()[:10] or None
    return _days(q), d1, d2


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


def _dist_keys(a):
    ds = a.get("distributions") or {}
    out = []
    if (ds.get("vc") or {}).get("title") or (ds.get("vc") or {}).get("body"):
        out.append("vc")
    if (ds.get("dzen") or {}).get("title") or (ds.get("dzen") or {}).get("body"):
        out.append("dzen")
    if (ds.get("vk") or {}).get("text"):
        out.append("vk")
    if (ds.get("tg") or {}).get("text"):
        out.append("tg")
    return out


def summary(a):
    out = {k: a.get(k) for k in ("id", "title", "lead", "slug", "status", "author", "cover", "created", "updated",
                                 "published_at", "reading_min", "via")}
    out["dist_keys"] = _dist_keys(a)
    return out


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
    if "short_answer" in d:
        art["short_answer"] = content.plain(d.get("short_answer"))[:600]
    if "widget" in d:
        art["widget"] = content.clean_widget(d.get("widget"))
    if "commercial" in d:
        art["commercial"] = content.clean_commercial(d.get("commercial"))
    if "distributions" in d:
        art["distributions"] = content.clean_distributions(d.get("distributions"))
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
        st.delete(SITE_BUCKET, f"blog/{s}")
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
    st.put(SITE_BUCKET, f"blog/{art['slug']}", render.render_redirect(f"/blog/{art['slug']}/"),
           "text/html; charset=utf-8")
    if old and old != art["slug"]:
        st.delete(SITE_BUCKET, f"blog/{old}/index.html")
        st.delete(SITE_BUCKET, f"blog/{old}")
    if old != art["slug"]:
        art["live_slug"] = art["slug"]
        save_article(st, art)


def rebuild_index(st):
    arts = published(st)
    st.put(SITE_BUCKET, "blog/index.html", render.render_index(arts), "text/html; charset=utf-8")
    st.put(SITE_BUCKET, "blog", render.render_redirect("/blog/"), "text/html; charset=utf-8")
    st.put(SITE_BUCKET, "blog/sitemap.xml", render.render_sitemap(arts), "application/xml; charset=utf-8")
    st.put(SITE_BUCKET, "blog/dzen.xml", render.render_dzen_rss(arts), "application/rss+xml; charset=utf-8")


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


def update_from_doc(st, art, doc, me, allow_published=False):
    was_published = art.get("status") == "published"
    if was_published and not allow_published:
        raise HttpError(
            409,
            "Статья уже опубликована на сайте. Чтобы обновить её прямо на сайте, получите согласие человека в чате "
            "и передайте agreed_in_chat=true (или сначала снимите статью с публикации через unpublish_article)."
        )
    old_imgs = images_of(art)
    fields, warnings = _doc_content(st, doc)
    art.update(fields)
    want_slug = (doc.get("slug") or "").strip()
    if want_slug or not art.get("slug") or not was_published:
        art["slug"] = unique_slug(st, art, want_slug or art["title"])
    art["reading_min"] = content.reading_minutes(art)
    art["updated"] = int(time.time())
    art["edited_by"] = dict(me, via="agent")
    save_article(st, art)
    if was_published:
        write_page(st, art)
        rebuild_index(st)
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


AUTOPOST_URL = "https://aktuality.ru/admin/#/autopost/"


def _ap_brief(p, full=False):
    st_ = p.get("status") or "draft"
    out = {"id": p["id"], "kind": social.KINDS.get(p.get("kind"), p.get("kind")), "title": p.get("title") or "",
           "status": st_, "status_text": social.STATUSES.get(st_, st_),
           "approved": st_ in ("approved", "queued", "partial", "published"),
           "from_agent": p.get("via") == "agent", "updated": _iso(p.get("updated")),
           "media_count": len(p.get("media") or []), "cabinet_url": AUTOPOST_URL + p["id"]}
    if p.get("approved_by"):
        out["approved_by"] = (p["approved_by"] or {}).get("name")
        if p.get("approved_via") == "chat":
            out["approved_via"] = "chat"
            out["approved_in_chat"] = True
        out["approved_at"] = _iso(p.get("approved_at"))
    sent = {}
    for n in social.NETS:
        x = (p.get("results") or {}).get(n)
        if x:
            sent[n] = {"ok": bool(x.get("ok")), "queued": bool(x.get("queued")), "dry": bool(x.get("dry")), "url": x.get("url"), "error": x.get("error")}
    out["sent"] = sent
    if full:
        out["text"] = p.get("text") or ""
        out["media"] = [{k: m.get(k) for k in ("id", "type", "w", "h")} for m in p.get("media") or []]
        out["errors"] = social.validate_post(p)
    if st_ == "draft":
        out["next"] = ("Ждёт согласия человека. Покажите материал человеку в чате и спросите, согласен ли он опубликовать. "
                     "После «да» вызовите publish_autopost с agreed_in_chat=true. Согласовать можно и кнопкой в кабинете.")
    elif st_ == "approved":
        out["next"] = "Согласован. Можно опубликовать через publish_autopost или кнопкой в кабинете."
    elif st_ == "queued":
        out["next"] = "В очереди на отправку в Telegram через GitHub Actions (обычно 1–2 минуты)."
    return out


def _ap_get(st, args):
    pid = str(args.get("id") or "")
    p = social.post_get(st, DATA, pid)
    if not p:
        raise HttpError(404, "Материал не найден. Список отдаёт list_autopost.")
    return p


def _ap_media(st, specs):
    """Картинки от агента: {url} или {data}. Сохраняет в хранилище материалов автопостинга."""
    import images as im
    ids = []
    for i, m in enumerate(specs or []):
        if isinstance(m, str):
            m = {"url": m} if m.startswith("http") else {"id": m}
        if not isinstance(m, dict):
            raise HttpError(400, f"media[{i}]: нужен объект с url или data")
        if m.get("id"):
            ids.append({"id": m["id"]})
            continue
        try:
            if (m.get("url") or "").strip():
                url = m["url"].strip()
                own = im.own_image(st, url)
                raw = st.get(SITE_BUCKET, own["src"].lstrip("/")) if own else im.fetch(url)
            elif m.get("data"):
                raw = im.decode_data(m["data"])
            else:
                raise HttpError(400, f"media[{i}]: укажите url или data")
        except im.ImgError as e:
            raise HttpError(400, f"media[{i}]: {e}")
        meta = social.store_media_bytes(st, DATA, raw, m.get("name") or "")
        ids.append({"id": meta["id"]})
    return ids


def _agreed_in_chat(v):
    """Явный признак согласия человека в чате: только true (или строка "true")."""
    return v is True or (isinstance(v, str) and v.strip().lower() == "true")


def _require_agreed(args, action_text):
    if not _agreed_in_chat(args.get("agreed_in_chat")):
        raise HttpError(
            409,
            f"Нужно согласие человека в чате: {action_text}. "
            "Сначала покажите детали человеку в чате и спросите подтверждение; "
            "после «да» повторите вызов с agreed_in_chat=true."
        )


def _article_by_id(st, args):
    aid = str(args.get("id") or "")
    art = get_json(st, DATA, f"articles/{aid}.json") if re.match(r"^[a-f0-9]{12}$", aid) else None
    if not art:
        raise HttpError(404, "Статья не найдена. Список статей отдаёт list_articles.")
    return art


def _brief_by_slug(st, args):
    slug = str(args.get("slug") or "").strip()
    b = briefs.find(st, DATA, slug) if re.match(r"^[a-z0-9-]{3,61}$", slug) else None
    if not b:
        raise HttpError(404, "Бриф не найден. Список брифов отдаёт list_briefs.")
    return b


def mcp_autopost(st, me, name, args):
    if name == "get_social_status":
        return social.status()
    if name == "list_autopost":
        want = args.get("status") or "all"
        posts = [p for p in social.posts_all(st, DATA) if want == "all" or p.get("status") == want]
        return {"posts": [_ap_brief(p) for p in posts[:100]], "dry_run": social.dry_run()}
    if name == "get_autopost":
        return _ap_brief(_ap_get(st, args), full=True)
    if name == "create_autopost":
        kind = args.get("kind") or "post"
        if kind not in ("post", "carousel"):
            raise HttpError(400, "Через MCP кладут пост (post) или карусель (carousel)")
        if not str(args.get("text") or "").strip() and not args.get("media"):
            raise HttpError(400, "Добавьте текст или картинки")
        media = _ap_media(st, args.get("media"))
        p = social.mcp_create_post(st, DATA, {"kind": kind, "title": args.get("title"), "text": args.get("text"),
                                             "media": media}, dict(me, via="agent"))
        out = _ap_brief(p, full=True)
        out.update({"ok": True, "message": f"Материал лежит черновиком во вкладке «Автопостинг»: {AUTOPOST_URL + p['id']}. "
                    "Покажите его человеку в чате и спросите, согласен ли он опубликовать. После «да» вызовите "
                    "publish_autopost с agreed_in_chat=true. Без «да» не публикуйте."})
        return out
    if name == "update_autopost":
        p = _ap_get(st, args)
        payload = {
            "kind": args["kind"] if "kind" in args and args["kind"] is not None else p.get("kind"),
            "title": args["title"] if "title" in args and args["title"] is not None else p.get("title"),
            "text": args["text"] if "text" in args and args["text"] is not None else p.get("text"),
            "media": _ap_media(st, args["media"]) if "media" in args and args["media"] is not None else p.get("media", []),
        }
        try:
            p = social.post_update(st, DATA, p, payload, dict(me, via="agent"))
        except social.BadRequest as e:
            raise HttpError(400, str(e))
        return dict(_ap_brief(p, full=True), ok=True)
    if name == "approve_autopost":
        p = _ap_get(st, args)
        _require_agreed(args, "согласование материала автопостинга")
        try:
            p = social.post_approve_chat(st, DATA, p, dict(me, via="agent"))
        except social.BadRequest as e:
            raise HttpError(400, str(e))
        return dict(_ap_brief(p, full=True), ok=True)
    if name == "unapprove_autopost":
        p = _ap_get(st, args)
        try:
            p = social.post_unapprove(st, DATA, p)
        except social.BadRequest as e:
            raise HttpError(400, str(e))
        return dict(_ap_brief(p, full=True), ok=True)
    if name == "delete_autopost":
        p = _ap_get(st, args)
        _require_agreed(args, f"удаление материала автопостинга {p['id']}")
        social.post_delete(st, DATA, p)
        return {"ok": True, "id": p["id"], "deleted": True}
    if name == "publish_autopost":
        p = _ap_get(st, args)
        agreed = _agreed_in_chat(args.get("agreed_in_chat"))
        chat_approved = False
        if p.get("status") == "draft":
            if not agreed:
                raise HttpError(409, "Материал ещё не согласован. Покажите его человеку в чате и спросите, согласен ли он опубликовать. "
                                     "После «да» вызовите publish_autopost с agreed_in_chat=true. Без «да» не публикуйте. "
                                     f"Согласовать материал можно и кнопкой в кабинете: {AUTOPOST_URL + p['id']}.")
            errs = social.validate_post(p)
            if errs:
                raise HttpError(400, "Материал не готов к публикации: " + ". ".join(errs))
            d0 = {"nets": args["nets"]} if isinstance(args.get("nets"), list) else None
            if d0 and not social._clean_targets(d0["nets"]):
                raise HttpError(400, "nets: tg, vk или оба")
            if d0 and "vk" in d0["nets"] and not social.vk_enabled():
                raise HttpError(400, social.VK_DISABLED_MSG)
            try:
                p = social.post_approve_chat(st, DATA, p, dict(me, via="agent"))
            except social.BadRequest as e:
                raise HttpError(400, str(e))
            chat_approved = True
        d = {"nets": args["nets"]} if isinstance(args.get("nets"), list) else None
        if d and not social._clean_targets(d["nets"]):
            raise HttpError(400, "nets: tg, vk или оба")
        p = social.post_publish(st, DATA, p, d)
        out = _ap_brief(p, full=True)
        pub = p.get("publish") or {}
        out.update({"ok": not pub.get("failed"), "publish": pub})
        if chat_approved:
            out["approved_in_chat"] = True
            out["approved_by"] = me.get("name", me.get("login"))
        if pub.get("dry"):
            out["message"] = "Пробный режим: на площадки ничего не ушло."
        return out


def mcp_publish_article(st, me, args):
    art = _article_by_id(st, args)
    where = str(args.get("where") or "").strip().lower()
    alias = {"site": "site", "сайт": "site", "на сайт": "site", "social": "social", "соцсети": "social",
             "telegram": "social", "vk": "social", "all": "all", "both": "all"}
    where = alias.get(where)
    if not where:
        raise HttpError(400, "Сначала спросите человека, куда выкладывать статью: на сайт (where=site) или в Telegram и ВК (where=social). Без ответа не публикуйте.")
    _require_agreed(args, f"публикация статьи «{art.get('title') or art['id']}» ({where})")
    out = {"ok": True, "id": art["id"], "title": art.get("title"), "where": where}
    if where in ("site", "all"):
        if art.get("status") == "published":
            out["site"] = {"ok": True, "skipped": True, "url": f"https://aktuality.ru/blog/{art.get('slug')}/",
                           "message": "Статья уже на сайте"}
        else:
            art = publish(st, art, dict(me, via="agent"))
            out["site"] = {"ok": True, "url": f"https://aktuality.ru/blog/{art['slug']}/"}
    if where in ("social", "all"):
        soc = {}
        # resend=true: человек прямо попросил выложить статью в Telegram ещё раз
        resend = args.get("resend") is True
        for n in social.active_nets():
            soc[n] = social.send_draft(st, DATA, SITE_BUCKET, art, n, resend=resend and n == "tg")
        out["social"] = soc
        if not all(v.get("ok") for v in soc.values()):
            out["ok"] = False
    out["status"] = "опубликована" if art.get("status") == "published" else "черновик"
    out["edit_url"] = EDIT_URL + art["id"]
    return out


def mcp_articles_extra(st, me, name, args):
    if name == "preview_article":
        if args.get("id"):
            art = _article_by_id(st, args)
            others = [a for a in published(st) if a["id"] != art["id"]]
            return {
                "ok": True,
                "summary": {"id": art["id"], "title": art.get("title"), "slug": art.get("slug"),
                            "reading_min": art.get("reading_min") or content.reading_minutes(art),
                            "blocks": len(art.get("blocks") or [])},
                "html": render.render_article(art, others[:2], preview=True),
            }
        doc = args.get("article")
        if not isinstance(doc, dict):
            raise HttpError(400, "Передайте id существующей статьи или объект article в формате aktuality-article/1")
        errors, warnings, stats = aj.validate(doc)
        if errors:
            raise aj.ArticleErrors(errors, warnings)
        art = aj.to_internal(doc, aj.resolve_images(st, doc, preview=True))
        now = int(time.time())
        art.update({"author": me, "created": now, "updated": now,
                    "slug": doc.get("slug") or content.slugify(art["title"])})
        art["reading_min"] = content.reading_minutes(art)
        return {
            "ok": True,
            "warnings": warnings,
            "stats": {"images": stats.get("images", 0), "blocks": len(art.get("blocks") or [])},
            "summary": {"title": art["title"], "slug": art["slug"], "reading_min": art["reading_min"]},
            "html": render.render_article(art, [], preview=True),
        }
    if name == "import_article_json":
        doc = args.get("article")
        if args.get("dry_run") is True:
            errors, warnings, stats = aj.validate(doc)
            out = {"ok": not errors, "dry_run": True, "errors": errors, "warnings": warnings,
                   "stats": {"images": stats.get("images", 0)}}
            if not errors:
                art = aj.to_internal(doc, aj.resolve_images(st, doc, preview=True))
                now = int(time.time())
                art.update({"author": me, "created": now, "updated": now,
                            "slug": doc.get("slug") or content.slugify(art["title"])})
                art["reading_min"] = content.reading_minutes(art)
                out["summary"] = {"title": art["title"], "slug": art["slug"], "reading_min": art["reading_min"]}
                out["html"] = render.render_article(art, [], preview=True)
            return out
        art, warnings = create_from_doc(st, doc, me, "json")
        return {"ok": True, "id": art["id"], "title": art["title"], "slug": art["slug"],
                "edit_url": EDIT_URL + art["id"], "warnings": warnings}
    if name == "unpublish_article":
        art = _article_by_id(st, args)
        _require_agreed(args, f"снятие статьи «{art.get('title') or art['id']}» с публикации")
        art = unpublish(st, art)
        return dict(_art_brief(art), ok=True, message="Статья снята с сайта и переведена в черновики.")
    if name == "delete_article":
        art = _article_by_id(st, args)
        _require_agreed(args, f"удаление статьи «{art.get('title') or art['id']}»")
        delete_article(st, art)
        return {"ok": True, "id": art["id"], "title": art.get("title"), "deleted": True}
    raise mcp.ToolMissing(name)


def mcp_pages(st, me, name, args):
    try:
        if name == "read_site_page":
            return pages.read_page(
                st, SITE_BUCKET, args.get("page") or "index.html",
                only_prices=bool(args.get("only_prices")),
                query=args.get("query") or "",
                section=args.get("section") or "",
                limit=args.get("limit") or 200,
            )
        if name == "create_page_draft":
            draft = pages.create_draft(
                st, DATA, SITE_BUCKET, args.get("page") or "index.html",
                args.get("edits"), dict(me, via="agent"), note=args.get("note") or ""
            )
            draft["ok"] = True
            draft["message"] = (
                "Черновик правок страницы сохранён, живой сайт не изменён. "
                "Покажите изменения (было -> стало) человеку в чате и спросите подтверждение; "
                "после «да» вызовите publish_page_draft с agreed_in_chat=true."
            )
            return draft
        if name == "list_page_drafts":
            return {"drafts": pages.list_drafts(st, DATA, page=args.get("page"), status=args.get("status") or "all")}
        if name == "get_page_draft":
            return pages._draft_brief(pages.get_draft(st, DATA, args.get("id")), full=True)
        if name == "publish_page_draft":
            d = pages.get_draft(st, DATA, args.get("id"))
            _require_agreed(args, f"публикация правок страницы {d['page']} (черновик {d['id']})")
            res = pages.publish_draft(st, DATA, SITE_BUCKET, d["id"], dict(me, via="agent"))
            res["ok"] = True
            res["message"] = f"Правки опубликованы на странице {res['page']}. Предыдущая версия сохранена в резервной копии."
            return res
        if name == "delete_page_draft":
            d = pages.get_draft(st, DATA, args.get("id"))
            _require_agreed(args, f"удаление черновика правок страницы {d['page']} ({d['id']})")
            return pages.delete_draft(st, DATA, d["id"])
    except pages.PageError as e:
        raise HttpError(e.status, e.msg)
    raise mcp.ToolMissing(name)


def mcp_analytics(st, name, args):
    try:
        days = int(args.get("days") or 30)
    except (TypeError, ValueError):
        days = 30
    days = days if days in (7, 30, 90) else 30
    try:
        if name == "get_site_analytics":
            return metrika.site_summary(days)
        if name == "get_articles_analytics":
            stats = metrika.articles(days)
            arts = [_art_brief(a) for a in published(st)]
            return {"period": stats["period"], "stats": stats["articles"], "articles": arts}
        if name == "get_funnel":
            return metrika.funnel(days)
        if name == "get_events":
            return metrika.events(days)
        if name == "get_breakdown":
            return metrika.breakdown(days, args.get("slice"))
        if name == "get_form_errors":
            return metrika.form_errors(days)
        if name == "get_metrika_goals":
            return metrika.metrika_goals(days)
    except metrika.NoToken:
        raise HttpError(503, "Токен Яндекс Метрики не настроен на сервере")
    except RuntimeError as e:
        raise HttpError(502, str(e))
    raise mcp.ToolMissing(name)


def mcp_briefs(st, name, args):
    if name == "list_briefs":
        return {"briefs": briefs.list_briefs(st, DATA)}
    if name == "get_brief":
        b = _brief_by_slug(st, args)
        out = briefs.get_brief(st, DATA, b)
        if b.get("custom"):
            out["config"] = briefs.get_config(st, DATA, b["slug"])
        return out
    if name == "create_brief":
        cfg = args.get("config")
        if not isinstance(cfg, dict):
            raise HttpError(400, "Передайте объект config с полями company и sections")
        code, out = briefs.create_custom(st, DATA, SITE_BUCKET, cfg)
        if code != 200:
            raise HttpError(code, out.get("error") or "Не удалось создать бриф")
        return dict(out, ok=True)
    if name == "update_brief":
        b = _brief_by_slug(st, args)
        cfg = args.get("config")
        if not isinstance(cfg, dict):
            raise HttpError(400, "Передайте объект config")
        code, out = briefs.update_custom(st, DATA, b, cfg, SITE_BUCKET)
        if code != 200:
            raise HttpError(code, out.get("error") or "Не удалось обновить бриф")
        return dict(out, ok=True)
    if name == "mark_brief_seen":
        b = _brief_by_slug(st, args)
        briefs.mark_seen(st, DATA, b["slug"])
        return {"ok": True, "slug": b["slug"], "seen": True}
    if name == "clear_brief_answers":
        b = _brief_by_slug(st, args)
        _require_agreed(args, f"очистка ответов клиента в брифе {b['slug']}")
        briefs.delete_answers(st, DATA, b["slug"])
        return {"ok": True, "slug": b["slug"], "cleared": True}
    if name == "delete_brief":
        b = _brief_by_slug(st, args)
        _require_agreed(args, f"удаление брифа {b['slug']} ({b.get('company')})")
        code, out = briefs.delete_custom(st, DATA, SITE_BUCKET, b)
        if code != 200:
            raise HttpError(code, out.get("error") or "Не удалось удалить бриф")
        return {"ok": True, "slug": b["slug"], "deleted": True}
    raise mcp.ToolMissing(name)


def mcp_users_agent(st, user, me, name, args):
    if name == "list_users":
        others = [u for u in auth.list_users(st) if u["login"] != me["login"]]
        others.sort(key=lambda u: u["name"].lower())
        return {"users": others}
    if name == "create_user_setup_link":
        target_login = str(args.get("login") or "").strip()
        if not target_login:
            raise HttpError(400, "Укажите login пользователя из list_users")
        if target_login == me["login"]:
            raise HttpError(403, "Себе ссылку смены пароля выдать нельзя")
        target = auth.get_user(st, target_login)
        if not target:
            raise HttpError(404, "Такого пользователя нет")
        _require_agreed(args, f"выдача одноразовой ссылки смены пароля для {target_login}")
        token = auth.make_setup_token(st, target_login, target.get("name") or target_login)
        expires = int(time.time()) + auth.SETUP_TTL
        return {
            "ok": True,
            "login": target_login,
            "name": target.get("name") or target_login,
            "url": "https://aktuality.ru/admin/#/setup/" + token,
            "expires": _iso(expires),
            "note": "Одноразовая ссылка действует 7 дней. Передайте её только этому пользователю.",
        }
    if name == "get_agent_status":
        info = auth.agent_info(st, user)
        out = {"active": bool(info.get("active")), "mcp_url": mcp_url()}
        if info.get("active"):
            out["hint"] = info.get("hint")
            out["created"] = _iso(info.get("created"))
            out["last_used"] = _iso(info.get("last_used"))
        return out
    if name == "revoke_agent_token":
        _require_agreed(args, f"отзыв персонального токена агента пользователя {me['login']}")
        auth.revoke_agent_token(st, user["login"])
        return {"ok": True, "active": False, "message": "Токен агента отозван."}
    raise mcp.ToolMissing(name)


def mcp_tool(st, user, name, args):
    me = {"login": user["login"], "name": user.get("name", user["login"])}
    if name == "get_guide":
        return _site_file(st, "admin/skill.md")
    if name == "get_article_schema":
        return json.loads(_site_file(st, "admin/article.schema.json"))
    if name == "list_site_pages":
        pages_list = [{"url": u, "title": t} for u, t in SITE_PAGES]
        arts = [{"url": f"https://aktuality.ru/blog/{a['slug']}/", "title": a.get("title"), "lead": a.get("lead"),
                 "published": _iso(a.get("published_at"))} for a in published(st)]
        return {"pages": pages_list, "articles": arts,
                "hint": "Ставьте 2–4 ссылки на эти адреса там, где они по смыслу продолжают мысль. Ссылки на статьи блога пишите путём /blog/…/"}
    if name in ("read_site_page", "create_page_draft", "list_page_drafts", "get_page_draft",
                "publish_page_draft", "delete_page_draft"):
        return mcp_pages(st, me, name, args)
    if name == "list_articles":
        status = args.get("status") or "all"
        arts = [a for a in all_articles(st) if status == "all" or a.get("status") == status]
        return {"articles": [_art_brief(a) for a in arts[:100]]}
    if name == "get_article":
        art = _article_by_id(st, args)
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
        art = _article_by_id(st, args)
        allow_pub = _agreed_in_chat(args.get("agreed_in_chat"))
        art, warnings = update_from_doc(st, art, args.get("article"), me, allow_published=allow_pub)
        return {"ok": True, "id": art["id"], "status": "опубликована" if art.get("status") == "published" else "черновик",
                "edit_url": EDIT_URL + art["id"], "warnings": warnings}
    if name == "upload_image":
        if not (args.get("alt") or "").strip():
            raise HttpError(400, "Добавьте alt: коротко, что на картинке")
        img = upload_image(st, {"url": args.get("url"), "data": args.get("data"),
                                "kind": "cover" if args.get("kind") == "cover" else "body"})
        return {"url": "https://aktuality.ru" + img["src"], "width": img["w"], "height": img["h"], "alt": args["alt"].strip(),
                "hint": "Вставьте этот url в cover.url или в блок image. Повторно картинка не скачивается."}
    if name in ("preview_article", "import_article_json", "unpublish_article", "delete_article"):
        return mcp_articles_extra(st, me, name, args)
    if name == "set_post_variants":
        art = _article_by_id(st, args)
        if art.get("status") == "published" and "commercial" in args:
            _require_agreed(args, f"изменить коммерческий блок опубликованной статьи «{art.get('title')}»")
        art = dict(art)
        if "distributions" in args:
            cur = content.clean_distributions(art.get("distributions"))
            inc = args.get("distributions") or {}
            if isinstance(inc, dict):
                for k in ("vc", "dzen", "vk", "tg"):
                    if isinstance(inc.get(k), dict):
                        cur[k] = dict(cur[k], **inc[k])
            art["distributions"] = content.clean_distributions(cur)
        if "commercial" in args:
            art["commercial"] = content.clean_commercial(args.get("commercial"))
        art["updated"] = int(time.time())
        art["edited_by"] = me
        save_article(st, art)
        if art.get("status") == "published":
            write_page(st, art)
            rebuild_index(st)
        return {"ok": True, "id": art["id"], "slug": art.get("slug"), "edit_url": EDIT_URL + art["id"],
                "commercial_enabled": bool((art.get("commercial") or {}).get("enabled")),
                "dzen_in_rss": bool(((art.get("distributions") or {}).get("dzen") or {}).get("in_rss"))}
    if name == "publish_article":
        return mcp_publish_article(st, me, args)
    if name in ("get_social_status", "list_autopost", "get_autopost", "create_autopost", "update_autopost",
                "approve_autopost", "unapprove_autopost", "publish_autopost", "delete_autopost"):
        return mcp_autopost(st, me, name, args)
    if name in ("get_site_analytics", "get_articles_analytics", "get_funnel", "get_events",
                "get_breakdown", "get_form_errors", "get_metrika_goals"):
        return mcp_analytics(st, name, args)
    if name in ("list_briefs", "get_brief", "create_brief", "update_brief", "mark_brief_seen",
                "clear_brief_answers", "delete_brief"):
        return mcp_briefs(st, name, args)
    if name in ("list_users", "create_user_setup_link", "get_agent_status", "revoke_agent_token"):
        return mcp_users_agent(st, user, me, name, args)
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
    bearer = a[7:].strip() if a[:7].lower() == "bearer " else ""
    # персональный токен агента (Codex и другие) или токен доступа OAuth (ChatGPT)
    user = auth.get_agent_user(st, bearer) or oauth.get_oauth_user(st, bearer)
    if not user:
        hdr["WWW-Authenticate"] = oauth.www_authenticate(headers)
        body = mcp.error(None, -32001, "Нужен токен агента: Authorization: Bearer akt_… Токен выдаётся в кабинете aktuality.ru/admin, раздел «Агент».")
        return {"statusCode": 401, "headers": hdr, "body": json.dumps(body, ensure_ascii=False)}
    out, status = mcp.handle(raw, lambda name, args: mcp_tool(st, user, name, args), HttpError, aj.ArticleErrors)
    if out is None:
        return {"statusCode": 202, "headers": hdr, "body": ""}
    return {"statusCode": status, "headers": hdr, "body": json.dumps(out, ensure_ascii=False)}
