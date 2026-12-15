"""Пользователи, пароли (scrypt), одноразовые ссылки, сессии, ограничение попыток входа."""
import hashlib
import hmac
import os
import re
import secrets
import time

from store import get_json, put_json

DATA = os.environ.get("DATA_BUCKET", "aktuality-admin-data")
SESSION_TTL = 14 * 24 * 3600
SETUP_TTL = 7 * 24 * 3600
MAX_FAILS = 5
LOCK_WINDOW = 15 * 60
LOGIN_RE = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")


def _sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def hash_password(pw):
    salt = os.urandom(16)
    dk = hashlib.scrypt(pw.encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return {"alg": "scrypt-16384-8-1", "salt": salt.hex(), "hash": dk.hex()}


def check_password(pw, rec):
    if not rec or rec.get("alg") != "scrypt-16384-8-1":
        # всё равно тратим время, чтобы не выдавать наличие пользователя
        hashlib.scrypt(b"x", salt=b"0" * 16, n=2 ** 14, r=8, p=1, dklen=32)
        return False
    dk = hashlib.scrypt(pw.encode("utf-8"), salt=bytes.fromhex(rec["salt"]), n=2 ** 14, r=8, p=1, dklen=32)
    return hmac.compare_digest(dk.hex(), rec["hash"])


def get_user(store, login):
    if not LOGIN_RE.match(login or ""):
        return None
    return get_json(store, DATA, f"users/{login}.json")


def save_user(store, user):
    put_json(store, DATA, f"users/{user['login']}.json", user)


def list_users(store):
    out = []
    for k in store.list(DATA, "users/"):
        u = get_json(store, DATA, k)
        if u:
            out.append({"login": u["login"], "name": u.get("name", u["login"])})
    return out


# --- одноразовые ссылки для установки пароля ---
def make_setup_token(store, login, name):
    """Создаёт (или обновляет) пользователя и выдаёт новую ссылку. Старые ссылки этого пользователя сгорают."""
    user = get_user(store, login) or {"login": login, "name": name, "created": int(time.time())}
    user["name"] = name or user.get("name") or login
    old = user.get("setup_hash")
    if old:
        store.delete(DATA, f"setup/{old}.json")
    token = secrets.token_urlsafe(32)
    th = _sha(token)
    user["setup_hash"] = th
    save_user(store, user)
    put_json(store, DATA, f"setup/{th}.json", {"login": login, "expires": int(time.time()) + SETUP_TTL})
    return token


def check_setup_token(store, token):
    if not token or len(token) > 100:
        return None
    rec = get_json(store, DATA, f"setup/{_sha(token)}.json")
    if not rec or rec.get("expires", 0) < time.time():
        return None
    user = get_user(store, rec["login"])
    if not user or user.get("setup_hash") != _sha(token):
        return None
    return user


def use_setup_token(store, token, password):
    user = check_setup_token(store, token)
    if not user:
        return None
    user["password"] = hash_password(password)
    user.pop("setup_hash", None)
    user["password_set"] = int(time.time())
    save_user(store, user)
    store.delete(DATA, f"setup/{_sha(token)}.json")
    revoke_user_sessions(store, user["login"])
    return user


# --- сессии ---
def create_session(store, login):
    token = secrets.token_urlsafe(32)
    put_json(store, DATA, f"sessions/{_sha(token)}.json",
             {"login": login, "expires": int(time.time()) + SESSION_TTL, "created": int(time.time())})
    return token


def get_session_user(store, token):
    if not token or len(token) > 100:
        return None
    rec = get_json(store, DATA, f"sessions/{_sha(token)}.json")
    if not rec or rec.get("expires", 0) < time.time():
        return None
    return get_user(store, rec["login"])


def drop_session(store, token):
    if token:
        store.delete(DATA, f"sessions/{_sha(token)}.json")


def revoke_user_sessions(store, login):
    for k in store.list(DATA, "sessions/"):
        rec = get_json(store, DATA, k)
        if rec and (rec.get("login") == login or rec.get("expires", 0) < time.time()):
            store.delete(DATA, k)


# --- ограничение попыток ---
def _rl_key(kind, value):
    return f"ratelimit/{kind}-{_sha(value)[:32]}.json"


def is_locked(store, login, ip):
    now = time.time()
    for kind, v in (("login", login), ("ip", ip)):
        rec = get_json(store, DATA, _rl_key(kind, v or "-"))
        if rec:
            fails = [t for t in rec.get("fails", []) if now - t < LOCK_WINDOW]
            limit = MAX_FAILS if kind == "login" else MAX_FAILS * 4
            if len(fails) >= limit:
                return int(LOCK_WINDOW - (now - min(fails)))
    return 0


def note_fail(store, login, ip):
    now = time.time()
    for kind, v in (("login", login), ("ip", ip)):
        key = _rl_key(kind, v or "-")
        rec = get_json(store, DATA, key, {"fails": []})
        rec["fails"] = [t for t in rec.get("fails", []) if now - t < LOCK_WINDOW][-40:] + [now]
        put_json(store, DATA, key, rec)


def clear_fails(store, login):
    store.delete(DATA, _rl_key("login", login or "-"))


# --- токены ИИ-агентов (MCP) ---
AGENT_PREFIX = "akt_"


def create_agent_token(store, login):
    """Новый токен агента. Старый токен этого пользователя сразу перестаёт работать."""
    user = get_user(store, login)
    revoke_agent_token(store, login, user)
    user = get_user(store, login)
    token = AGENT_PREFIX + secrets.token_urlsafe(32)
    th = _sha(token)
    now = int(time.time())
    put_json(store, DATA, f"agent-tokens/{th}.json", {"login": login, "created": now})
    user["agent"] = {"hash": th, "created": now, "hint": token[-4:]}
    save_user(store, user)
    return token


def revoke_agent_token(store, login, user=None):
    user = user or get_user(store, login)
    old = (user or {}).get("agent")
    if old:
        store.delete(DATA, f"agent-tokens/{old['hash']}.json")
        user.pop("agent", None)
        save_user(store, user)


def get_agent_user(store, token):
    if not token or not token.startswith(AGENT_PREFIX) or len(token) > 100:
        return None
    th = _sha(token)
    rec = get_json(store, DATA, f"agent-tokens/{th}.json")
    if not rec:
        return None
    user = get_user(store, rec["login"])
    if not user or (user.get("agent") or {}).get("hash") != th:
        return None
    now = int(time.time())
    if now - rec.get("last_used", 0) > 600:
        rec["last_used"] = now
        put_json(store, DATA, f"agent-tokens/{th}.json", rec)
    return user


def agent_info(store, user):
    a = user.get("agent")
    if not a:
        return {"active": False}
    rec = get_json(store, DATA, f"agent-tokens/{a['hash']}.json") or {}
    return {"active": True, "created": a.get("created"), "hint": a.get("hint"), "last_used": rec.get("last_used")}
