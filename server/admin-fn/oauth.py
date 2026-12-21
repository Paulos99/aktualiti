"""OAuth 2.1 для MCP-сервера кабинета: ChatGPT подключается через вход и остаётся подключённым.

Что здесь есть:
- метаданные защищённого ресурса (RFC 9728) и сервера авторизации (RFC 8414);
- динамическая регистрация клиентов (RFC 7591), как её делает ChatGPT;
- код авторизации с PKCE S256, страница входа логином и паролем кабинета и разрешения доступа;
- токен доступа (1 час) и токен обновления (меняется при каждом обновлении, живёт 180 дней с последнего обновления).

Все секреты хранятся только в виде SHA-256. Токены OAuth не пересекаются с персональными токенами агентов (akt_…).
"""
import base64
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import time
from urllib.parse import parse_qsl, urlencode, urlsplit

import auth
from store import get_json, put_json

DATA = auth.DATA
ACCESS_PREFIX = "ako_"
REFRESH_PREFIX = "akr_"
CODE_TTL = 10 * 60
REQUEST_TTL = 15 * 60
ACCESS_TTL = 3600
REFRESH_TTL = 180 * 24 * 3600
SCOPE = "cabinet"
DEFAULT_ISSUER = "https://d5d1betb4qraln5a5q1e.g3ab4gln.apigw.yandexcloud.net"

# Куда ChatGPT может попросить вернуть код. Другие адреса при регистрации не принимаются.
REDIRECT_HOSTS = {"chatgpt.com", "chat.openai.com", "platform.openai.com"}


def _sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def issuer(headers=None):
    """Адрес сервера авторизации. Локально берём из запроса, на проде можно задать OAUTH_ISSUER."""
    env = os.environ.get("OAUTH_ISSUER")
    if env:
        return env.rstrip("/")
    if os.environ.get("LOCAL") == "1" and headers:
        host = headers.get("host") or ""
        if re.match(r"^(localhost|127\.0\.0\.1)(:\d+)?$", host):
            prefix = os.environ.get("OAUTH_LOCAL_PREFIX", "/api")
            return f"http://{host}{prefix}"
    return DEFAULT_ISSUER


def resource(headers=None):
    return issuer(headers) + "/mcp"


# ---------------- ответы ----------------
def _json(status, obj, extra=None):
    h = {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store",
         "Access-Control-Allow-Origin": "*", "X-Content-Type-Options": "nosniff"}
    if extra:
        h.update(extra)
    return {"statusCode": status, "headers": h, "body": json.dumps(obj, ensure_ascii=False), "isBase64Encoded": False}


def _oauth_error(status, code, desc, extra=None):
    return _json(status, {"error": code, "error_description": desc}, extra)


def _html(status, body, extra=None):
    h = {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
         "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
         "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' https://aktuality.ru data:; form-action 'self' https://chatgpt.com https://chat.openai.com https://platform.openai.com http://localhost:* http://127.0.0.1:*; frame-ancestors 'none'"}
    if extra:
        h.update(extra)
    return {"statusCode": status, "headers": h, "body": body, "isBase64Encoded": False}


def _redirect(url):
    return {"statusCode": 302, "headers": {"Location": url, "Cache-Control": "no-store"}, "body": "", "isBase64Encoded": False}


def www_authenticate(headers=None):
    return (f'Bearer realm="aktuality", resource_metadata="{issuer(headers)}/.well-known/oauth-protected-resource", '
            f'scope="{SCOPE}"')


# ---------------- метаданные ----------------
def protected_resource_metadata(headers):
    iss = issuer(headers)
    return _json(200, {"resource": iss + "/mcp", "authorization_servers": [iss],
                       "bearer_methods_supported": ["header"], "scopes_supported": [SCOPE],
                       "resource_name": "Кабинет Актуалити"})


def server_metadata(headers):
    iss = issuer(headers)
    return _json(200, {
        "issuer": iss,
        "authorization_endpoint": iss + "/oauth/authorize",
        "token_endpoint": iss + "/oauth/token",
        "registration_endpoint": iss + "/oauth/register",
        "revocation_endpoint": iss + "/oauth/revoke",
        "response_types_supported": ["code"],
        "response_modes_supported": ["query"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "revocation_endpoint_auth_methods_supported": ["none"],
        "scopes_supported": [SCOPE],
    })


# ---------------- тело запроса ----------------
def raw_body(event):
    b = event.get("body") or ""
    if event.get("isBase64Encoded"):
        b = base64.b64decode(b).decode("utf-8")
    return b


def form(event, headers):
    raw = raw_body(event)
    ct = (headers.get("content-type") or "").lower()
    if "json" in ct:
        try:
            d = json.loads(raw or "{}")
            return {k: v for k, v in d.items() if isinstance(v, str)} if isinstance(d, dict) else {}
        except ValueError:
            return {}
    return dict(parse_qsl(raw, keep_blank_values=True))


def query(event):
    q = dict(event.get("queryStringParameters") or {})
    mq = event.get("multiValueQueryStringParameters") or {}
    for k, v in mq.items():
        if isinstance(v, list) and v and k not in q:
            q[k] = v[-1]
    return {k: v for k, v in q.items() if v is not None}


# ---------------- клиенты ----------------
def _redirect_ok(uri):
    if not isinstance(uri, str) or len(uri) > 500:
        return False
    u = urlsplit(uri)
    if u.fragment:
        return False
    if u.scheme == "https" and (u.hostname or "") in REDIRECT_HOSTS:
        return True
    if os.environ.get("LOCAL") == "1" and u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1"):
        return True
    return False


def register(st, event):
    try:
        d = json.loads(raw_body(event) or "{}")
    except ValueError:
        return _oauth_error(400, "invalid_client_metadata", "Тело запроса не JSON")
    if not isinstance(d, dict):
        return _oauth_error(400, "invalid_client_metadata", "Тело запроса не объект")
    uris = d.get("redirect_uris")
    if not isinstance(uris, list) or not uris or len(uris) > 10 or not all(_redirect_ok(u) for u in uris):
        return _oauth_error(400, "invalid_redirect_uri", "Нужен redirect_uris со списком адресов возврата ChatGPT")
    method = d.get("token_endpoint_auth_method") or "none"
    if method != "none":
        return _oauth_error(400, "invalid_client_metadata", "Поддерживается только публичный клиент с token_endpoint_auth_method=none и PKCE")
    grants = d.get("grant_types") or ["authorization_code", "refresh_token"]
    if not isinstance(grants, list) or "authorization_code" not in grants:
        return _oauth_error(400, "invalid_client_metadata", "grant_types должен включать authorization_code")
    name = str(d.get("client_name") or "ChatGPT")[:80]
    cid = "akc_" + secrets.token_urlsafe(18)
    now = int(time.time())
    rec = {"client_id": cid, "client_name": name, "redirect_uris": uris, "created": now}
    put_json(st, DATA, f"oauth/clients/{cid}.json", rec)
    return _json(201, {"client_id": cid, "client_id_issued_at": now, "client_name": name, "redirect_uris": uris,
                       "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
                       "token_endpoint_auth_method": "none"})


def get_client(st, cid):
    if not cid or not re.match(r"^akc_[A-Za-z0-9_-]{10,60}$", cid):
        return None
    return get_json(st, DATA, f"oauth/clients/{cid}.json")


# ---------------- страница входа и разрешения ----------------
PAGE_CSS = """
body{margin:0;background:#f4f1ea;color:#1c1b18;font:16px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:420px;margin:8vh auto;padding:32px 28px;background:#fff;border-radius:18px;box-shadow:0 10px 40px rgba(0,0,0,.06)}
.brand{font-weight:700;letter-spacing:.02em;margin-bottom:18px}
h1{font-size:24px;line-height:1.2;margin:0 0 10px}
p{margin:0 0 18px;color:#4a4843}
label{display:block;font-size:14px;margin:12px 0 6px}
input{width:100%;box-sizing:border-box;font:inherit;padding:11px 12px;border:1px solid #cfcac0;border-radius:10px;background:#fbfaf7}
.row{display:flex;gap:10px;margin-top:22px}
button{flex:1;font:inherit;font-weight:600;padding:12px;border-radius:10px;border:0;cursor:pointer}
.ok{background:#1c1b18;color:#fff}.no{background:#ece8df;color:#1c1b18}
.err{background:#fbe9e4;color:#8a2d16;padding:10px 12px;border-radius:10px;margin-bottom:14px}
.who{font-size:14px;color:#6b6862;margin-top:18px}
"""


def _page(title, inner):
    return (f'<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="robots" content="noindex"><title>{html.escape(title)}</title><style>{PAGE_CSS}</style></head>'
            f'<body><main><div class="brand">Актуалити · кабинет</div>{inner}</main></body></html>')


def _error_page(msg):
    return _html(400, _page("Не получилось подключить", f"<h1>Не получилось подключить</h1><p>{html.escape(msg)}</p>"))


def _with_params(uri, params):
    sep = "&" if "?" in uri else "?"
    return uri + sep + urlencode({k: v for k, v in params.items() if v is not None})


def _check_authorize(st, q):
    """Возвращает (client, ошибка-страница или None). Ошибки клиента и адреса возврата не перенаправляем."""
    client = get_client(st, q.get("client_id", ""))
    if not client:
        return None, _error_page("Приложение не зарегистрировано. Подключите ChatGPT заново.")
    if q.get("redirect_uri") not in client["redirect_uris"]:
        return None, _error_page("Адрес возврата не совпадает с зарегистрированным.")
    return client, None


def authorize_get(st, q, headers):
    client, err = _check_authorize(st, q)
    if err:
        return err
    back = q["redirect_uri"]
    state = q.get("state")
    if q.get("response_type") != "code":
        return _redirect(_with_params(back, {"error": "unsupported_response_type", "state": state}))
    ch = q.get("code_challenge", "")
    if q.get("code_challenge_method") != "S256" or not re.match(r"^[A-Za-z0-9._~-]{43,128}$", ch):
        return _redirect(_with_params(back, {"error": "invalid_request", "error_description": "Нужен PKCE S256", "state": state}))
    res = q.get("resource")
    if res and res.rstrip("/") not in (resource(headers), issuer(headers)):
        return _redirect(_with_params(back, {"error": "invalid_target", "state": state}))
    rid = secrets.token_urlsafe(24)
    put_json(st, DATA, f"oauth/requests/{_sha(rid)}.json", {
        "client_id": client["client_id"], "redirect_uri": back, "state": state, "code_challenge": ch,
        "scope": q.get("scope") or SCOPE, "resource": res, "expires": int(time.time()) + REQUEST_TTL})
    return _html(200, _login_form(rid, client, None))


def _login_form(rid, client, error):
    name = html.escape(client.get("client_name") or "ChatGPT")
    e = f'<div class="err">{html.escape(error)}</div>' if error else ""
    inner = f"""<h1>{name} просит доступ к&nbsp;кабинету</h1>
<p>Войдите логином и&nbsp;паролем от&nbsp;кабинета и&nbsp;разрешите доступ. После этого {name} сможет читать правила и&nbsp;статьи и&nbsp;сохранять статьи черновиками. Публикует статьи человек в&nbsp;кабинете.</p>
{e}<form method="post" action="authorize">
<input type="hidden" name="rid" value="{html.escape(rid)}">
<label for="login">Логин</label><input id="login" name="login" autocomplete="username" required>
<label for="password">Пароль</label><input id="password" name="password" type="password" autocomplete="current-password" required>
<div class="row"><button class="no" name="decision" value="deny" formnovalidate>Отказать</button><button class="ok" name="decision" value="allow">Разрешить</button></div>
</form><div class="who">Доступ привязан к&nbsp;пользователю, который вошёл здесь.</div>"""
    return _page("Подключение к кабинету", inner)


def authorize_post(st, event, headers, ip):
    f = form(event, headers)
    rid = f.get("rid", "")
    key = f"oauth/requests/{_sha(rid)}.json" if rid and len(rid) < 100 else None
    req = get_json(st, DATA, key) if key else None
    if not req or req.get("expires", 0) < time.time():
        return _error_page("Запрос на подключение устарел. Начните подключение в ChatGPT заново.")
    client = get_client(st, req["client_id"])
    if not client:
        return _error_page("Приложение не зарегистрировано. Подключите ChatGPT заново.")
    back, state = req["redirect_uri"], req.get("state")
    if f.get("decision") == "deny":
        st.delete(DATA, key)
        return _redirect(_with_params(back, {"error": "access_denied", "state": state}))
    login = (f.get("login") or "").strip().lower()
    password = f.get("password") or ""
    wait = auth.is_locked(st, login, ip)
    if wait:
        return _html(429, _login_form(rid, client, f"Слишком много попыток. Попробуйте через {max(1, wait // 60)} мин."))
    user = auth.get_user(st, login)
    if not user or not user.get("password") or not auth.check_password(password, user.get("password")):
        auth.note_fail(st, login, ip)
        return _html(401, _login_form(rid, client, "Неверный логин или пароль."))
    auth.clear_fails(st, login)
    st.delete(DATA, key)
    code = secrets.token_urlsafe(32)
    put_json(st, DATA, f"oauth/codes/{_sha(code)}.json", {
        "client_id": req["client_id"], "redirect_uri": back, "code_challenge": req["code_challenge"],
        "login": user["login"], "scope": req.get("scope") or SCOPE, "expires": int(time.time()) + CODE_TTL})
    return _redirect(_with_params(back, {"code": code, "state": state}))


# ---------------- токены ----------------
def _pkce_ok(verifier, challenge):
    if not verifier or not re.match(r"^[A-Za-z0-9._~-]{43,128}$", verifier):
        return False
    calc = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    return hmac.compare_digest(calc, challenge)


def _new_grant(st, login, client_id, scope, grant_id=None):
    now = int(time.time())
    grant_id = grant_id or secrets.token_hex(12)
    at = ACCESS_PREFIX + secrets.token_urlsafe(32)
    rt = REFRESH_PREFIX + secrets.token_urlsafe(32)
    put_json(st, DATA, f"oauth/access/{_sha(at)}.json",
             {"login": login, "client_id": client_id, "grant": grant_id, "scope": scope, "expires": now + ACCESS_TTL})
    put_json(st, DATA, f"oauth/refresh/{_sha(rt)}.json",
             {"login": login, "client_id": client_id, "grant": grant_id, "scope": scope, "expires": now + REFRESH_TTL,
              "created": now})
    g = get_json(st, DATA, f"oauth/grants/{grant_id}.json", {"login": login, "client_id": client_id, "created": now})
    g["updated"] = now
    put_json(st, DATA, f"oauth/grants/{grant_id}.json", g)
    return _json(200, {"access_token": at, "token_type": "Bearer", "expires_in": ACCESS_TTL,
                       "refresh_token": rt, "scope": scope}, {"Pragma": "no-cache"})


def _grant_alive(st, rec):
    g = get_json(st, DATA, f"oauth/grants/{rec.get('grant')}.json")
    return bool(g) and not g.get("revoked")


def token(st, event, headers):
    f = form(event, headers)
    gt = f.get("grant_type")
    cid = f.get("client_id", "")
    if not get_client(st, cid):
        return _oauth_error(401, "invalid_client", "Неизвестный client_id")
    now = int(time.time())
    if gt == "authorization_code":
        code = f.get("code", "")
        key = f"oauth/codes/{_sha(code)}.json" if code and len(code) < 100 else None
        rec = get_json(st, DATA, key) if key else None
        if not rec:
            return _oauth_error(400, "invalid_grant", "Код не найден или уже использован")
        st.delete(DATA, key)  # код одноразовый
        if rec.get("expires", 0) < now or rec["client_id"] != cid or rec["redirect_uri"] != f.get("redirect_uri"):
            return _oauth_error(400, "invalid_grant", "Код устарел или выдан другому клиенту")
        if not _pkce_ok(f.get("code_verifier", ""), rec["code_challenge"]):
            return _oauth_error(400, "invalid_grant", "Неверный code_verifier")
        return _new_grant(st, rec["login"], cid, rec.get("scope") or SCOPE)
    if gt == "refresh_token":
        rt = f.get("refresh_token", "")
        if not rt.startswith(REFRESH_PREFIX) or len(rt) > 100:
            return _oauth_error(400, "invalid_grant", "Токен обновления не подходит")
        key = f"oauth/refresh/{_sha(rt)}.json"
        rec = get_json(st, DATA, key)
        if not rec or rec["client_id"] != cid:
            return _oauth_error(400, "invalid_grant", "Токен обновления не подходит")
        if rec.get("used"):
            # повторное использование уже обменянного токена: отзываем всё подключение
            _revoke_grant(st, rec["grant"])
            return _oauth_error(400, "invalid_grant", "Токен обновления уже использован, подключитесь заново")
        if rec.get("expires", 0) < now or not _grant_alive(st, rec) or not auth.get_user(st, rec["login"]):
            return _oauth_error(400, "invalid_grant", "Подключение истекло, войдите заново")
        rec["used"] = now
        put_json(st, DATA, key, rec)
        return _new_grant(st, rec["login"], cid, rec.get("scope") or SCOPE, rec["grant"])
    return _oauth_error(400, "unsupported_grant_type", "Поддерживаются authorization_code и refresh_token")


def _revoke_grant(st, grant_id):
    g = get_json(st, DATA, f"oauth/grants/{grant_id}.json")
    if g:
        g["revoked"] = int(time.time())
        put_json(st, DATA, f"oauth/grants/{grant_id}.json", g)


def revoke(st, event, headers):
    f = form(event, headers)
    t = f.get("token", "")
    for kind in ("access", "refresh"):
        rec = get_json(st, DATA, f"oauth/{kind}/{_sha(t)}.json") if t else None
        if rec:
            _revoke_grant(st, rec["grant"])
    return _json(200, {})


def get_oauth_user(st, token_value):
    """Пользователь кабинета по токену доступа OAuth, иначе None."""
    if not token_value or not token_value.startswith(ACCESS_PREFIX) or len(token_value) > 100:
        return None
    rec = get_json(st, DATA, f"oauth/access/{_sha(token_value)}.json")
    if not rec or rec.get("expires", 0) < time.time() or not _grant_alive(st, rec):
        return None
    return auth.get_user(st, rec["login"])


# ---------------- маршрутизация ----------------
PATHS_GET = {"/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/mcp",
             "/.well-known/oauth-authorization-server", "/.well-known/oauth-authorization-server/mcp",
             "/.well-known/openid-configuration", "/oauth/authorize"}
PATHS_POST = {"/oauth/register", "/oauth/token", "/oauth/revoke", "/oauth/authorize"}


def is_oauth_path(path):
    return path in PATHS_GET or path in PATHS_POST or path.startswith("/.well-known/")


def handle(st, method, path, headers, event, ip):
    if method == "OPTIONS":
        return {"statusCode": 204, "headers": {"Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type, Authorization, MCP-Protocol-Version"}, "body": ""}
    if method == "GET" and path in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/mcp"):
        return protected_resource_metadata(headers)
    if method == "GET" and path in ("/.well-known/oauth-authorization-server", "/.well-known/oauth-authorization-server/mcp",
                                    "/.well-known/openid-configuration"):
        return server_metadata(headers)
    if path == "/oauth/authorize" and method == "GET":
        return authorize_get(st, query(event), headers)
    if path == "/oauth/authorize" and method == "POST":
        return authorize_post(st, event, headers, ip)
    if path == "/oauth/register" and method == "POST":
        return register(st, event)
    if path == "/oauth/token" and method == "POST":
        return token(st, event, headers)
    if path == "/oauth/revoke" and method == "POST":
        return revoke(st, event, headers)
    return _json(404, {"error": "not_found"})
