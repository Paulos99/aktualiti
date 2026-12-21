"""Публикации в Telegram и ВК: статьи блога и материалы вкладки «Автопостинг».
Токены и адреса каналов берутся только из переменных окружения функции:
  TG_PUBLISH_BOT_TOKEN  токен бота, который админ канала (право публиковать)
  TG_CHANNEL_ID         id канала (-100…) или @имя публичного канала
  VK_PUBLISH_TOKEN      ключ доступа сообщества ВК: им публикуется запись на стене
  VK_USER_TOKEN         ключ пользователя, администратора сообщества: им загружается обложка
  VK_GROUP_ID           id сообщества без минуса, например 244258112
  SOCIAL_DRY_RUN=1      ничего не отправлять, только показывать, что ушло бы
  SOCIAL_TG_API / SOCIAL_VK_API  адреса API (для локальных проверок на заглушке)
  TG_QUEUE_MODE         1/github — класть задания Telegram в очередь (social/tg-queue/) для GitHub Actions
  GH_QUEUE_TOKEN        токен GitHub (actions: write) для запуска workflow tg-queue.yml
  GH_QUEUE_REPO         репозиторий GitHub, например Paulos99/aktualiti
  GH_QUEUE_WORKFLOW     файл workflow, по умолчанию tg-queue.yml
  GH_QUEUE_REF          ветка запуска workflow, по умолчанию main
  SOCIAL_GH_API         адрес GitHub API (для локальных проверок на заглушке)
"""
import base64
import html
import io
import json
import logging
import os
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from html.parser import HTMLParser

from store import NotFound, get_json, put_json

log = logging.getLogger()

SITE = "https://aktuality.ru"
NETS = ("tg", "vk")
NET_NAME = {"tg": "Telegram", "vk": "ВК"}
VK_DISABLED_MSG = "Публикация во ВК пока выключена — заработает после настройки API"
TG_CAPTION = 1024
TG_TEXT = 4096
VK_TEXT = 15000
MAX_IMAGE = 8 * 1024 * 1024
MAX_VIDEO = 48 * 1024 * 1024
MAX_PART = 1024 * 1024  # кусок загрузки: в base64 около 1,4 МБ, влезает в лимит шлюза 2,5 МБ
TIMEOUT = 25
QUEUE_PREFIX = "social/tg-queue/"
RUNNER_KEY = "social/tg-runner.json"
MAX_QUEUE_ATTEMPTS = 5


class SocialError(Exception):
    pass


class BadRequest(Exception):
    pass


# ---------------- настройки ----------------
def env(name):
    return (os.environ.get(name) or "").strip()


def dry_run():
    return env("SOCIAL_DRY_RUN") == "1"


def vk_enabled():
    return env("VK_ENABLED").lower() in ("1", "true", "yes")


def active_nets():
    return ("tg", "vk") if vk_enabled() else ("tg",)


def tg_channel_id():
    """id канала: -100… или @имя. Ссылка-приглашение t.me/+… для Bot API не годится, считаем канал неподключённым."""
    chat = env("TG_CHANNEL_ID")
    if not chat or "t.me/" in chat or chat.startswith("+") or chat.startswith("http"):
        return ""
    return chat


def tg_conf():
    return env("TG_PUBLISH_BOT_TOKEN"), tg_channel_id()


def tg_queue_conf():
    return (
        env("GH_QUEUE_TOKEN"),
        env("GH_QUEUE_REPO") or "Paulos99/aktualiti",
        env("GH_QUEUE_WORKFLOW") or "tg-queue.yml",
        env("GH_QUEUE_REF") or "main",
    )


def tg_queue_enabled():
    m = env("TG_QUEUE_MODE").lower()
    if m in ("0", "false", "no", "direct"):
        return False
    if m in ("1", "true", "yes", "github"):
        return True
    return bool(env("GH_QUEUE_TOKEN") and env("GH_QUEUE_REPO"))


def vk_conf():
    return env("VK_PUBLISH_TOKEN"), env("VK_GROUP_ID").lstrip("-")


def configured(net):
    if net == "tg" and tg_queue_enabled():
        if env("TG_QUEUE_MODE").lower() in ("1", "true", "yes", "github"):
            return True
        tok, repo, _, _ = tg_queue_conf()
        return bool(tok and repo)
    tok, chat = tg_conf() if net == "tg" else vk_conf()
    return bool(tok and chat)


def missing(net):
    if net == "tg":
        if tg_queue_enabled():
            if env("TG_QUEUE_MODE").lower() in ("1", "true", "yes", "github"):
                return []
            tok, repo, _, _ = tg_queue_conf()
            return [n for n, v in (("GH_QUEUE_TOKEN", tok), ("GH_QUEUE_REPO", repo)) if not v]
        tok, chat = tg_conf()
        lack = [n for n, v in (("TG_PUBLISH_BOT_TOKEN", tok), ("TG_CHANNEL_ID", chat)) if not v]
    else:
        tok, chat = vk_conf()
        lack = [n for n, v in (("VK_PUBLISH_TOKEN", tok), ("VK_GROUP_ID", chat)) if not v]
    return lack


def status():
    return {"dry_run": dry_run(), "vk_enabled": vk_enabled(),
            "tg_mode": "github-queue" if tg_queue_enabled() else "direct",
            "nets": {n: {"ok": configured(n), "missing": missing(n)} for n in active_nets()}}


# ---------------- HTTP ----------------
def _multipart(fields, files):
    b = "----akt" + uuid.uuid4().hex
    out = io.BytesIO()
    for k, v in fields.items():
        out.write(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
    for k, (name, data, ctype) in files.items():
        out.write(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{name}\"\r\n"
                  f"Content-Type: {ctype}\r\n\r\n".encode())
        out.write(data)
        out.write(b"\r\n")
    out.write(f"--{b}--\r\n".encode())
    return out.getvalue(), "multipart/form-data; boundary=" + b


def _open(url, data=None, ctype=None, timeout=TIMEOUT):
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET")
    if ctype:
        req.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        return e.read()


def fetch(url, limit=MAX_VIDEO):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "aktuality-admin"}), timeout=TIMEOUT) as r:
        return r.read(limit + 1)


def tg_call(method, fields=None, files=None):
    tok, _ = tg_conf()
    if not tok:
        raise SocialError("не задан токен бота Telegram")
    base = env("SOCIAL_TG_API") or "https://api.telegram.org"
    url = f"{base}/bot{tok}/{method}"
    fields = {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v))
              for k, v in (fields or {}).items() if v is not None}
    try:
        if files:
            body, ctype = _multipart(fields, files)
            raw = _open(url, body, ctype, timeout=60)
        else:
            raw = _open(url, urllib.parse.urlencode(fields).encode(), "application/x-www-form-urlencoded")
        d = json.loads(raw)
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        raise SocialError("Telegram не ответил")
    if not d.get("ok"):
        raise SocialError("Telegram: " + str(d.get("description") or "ошибка")[:200])
    return d["result"]


def vk_user_token():
    return env("VK_USER_TOKEN")


def vk_call(method, token=None, **params):
    tok = token or vk_conf()[0]
    if not tok:
        raise SocialError("не задан ключ доступа ВК")
    base = env("SOCIAL_VK_API") or "https://api.vk.com"
    params = {k: v for k, v in params.items() if v is not None}
    params.update({"access_token": tok, "v": "5.199"})
    try:
        d = json.loads(_open(f"{base}/method/{method}", urllib.parse.urlencode(params).encode(),
                             "application/x-www-form-urlencoded", timeout=40))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        raise SocialError("ВК не ответил")
    if "error" in d:
        e = d["error"]
        raise SocialError(f"ВК: {str(e.get('error_msg') or 'ошибка')[:160]} (код {e.get('error_code')})")
    return d.get("response")


def queue_key(job_id):
    return f"{QUEUE_PREFIX}{job_id}.json"


def queue_put(st, data, job):
    put_json(st, data, queue_key(job["id"]), job)


def queue_delete(st, data, job_id):
    st.delete(data, queue_key(job_id))


def queue_list(st, data):
    jobs = [j for j in (get_json(st, data, k) for k in st.list(data, QUEUE_PREFIX)) if isinstance(j, dict)]
    return sorted(jobs, key=lambda j: (j.get("created") or 0, j.get("id") or ""))


def runner_status_get(st, data):
    return get_json(st, data, RUNNER_KEY)


def runner_status_put(st, data, rec):
    put_json(st, data, RUNNER_KEY, rec)


def trigger_tg_workflow(inputs=None):
    """Запускает GitHub Actions workflow tg-queue.yml через workflow_dispatch. Ошибки не бросает."""
    tok, repo, wf, ref = tg_queue_conf()
    if not tok or not repo:
        return {"ok": False, "error": "не задан GH_QUEUE_TOKEN или GH_QUEUE_REPO"}
    base = (env("SOCIAL_GH_API") or "https://api.github.com").rstrip("/")
    url = f"{base}/repos/{repo}/actions/workflows/{urllib.parse.quote(wf)}/dispatches"
    payload = {"ref": ref}
    if inputs:
        payload["inputs"] = {k: str(v) for k, v in inputs.items()}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {tok}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "aktuality-admin",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            if r.status in (200, 201, 204):
                return {"ok": True}
            return {"ok": False, "error": f"GitHub ответил кодом {r.status}"}
    except urllib.error.HTTPError as e:
        body = e.read()[:200].decode("utf-8", "replace")
        log.warning("social: github dispatch failed %s: %s", e.code, body)
        return {"ok": False, "error": f"GitHub API: {e.code}"}
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        log.warning("social: github dispatch error: %s", e)
        return {"ok": False, "error": "GitHub API не ответил"}


def check_access(st=None, data=None):
    """Проверка доступов без публикаций: напрямую (в GitHub Actions / локально) или статус очереди (в Яндексе)."""
    out = {}
    if tg_queue_enabled():
        pending = len(st.list(data, QUEUE_PREFIX)) if (st and data) else 0
        runner = runner_status_get(st, data) if (st and data) else None
        tok, repo, _, _ = tg_queue_conf()
        if not configured("tg"):
            out["tg"] = {"ok": False, "text": "Не хватает: " + ", ".join(missing("tg")), "pending": pending}
        elif runner and runner.get("checked_at"):
            when = time.strftime("%d.%m %H:%M", time.localtime(runner["checked_at"]))
            qnote = f"; в очереди: {pending}" if pending else "; очередь пуста"
            out["tg"] = {
                "ok": bool(runner.get("ok")),
                "text": f"{runner.get('text') or 'GitHub Actions'} (через GitHub, проверено {when}{qnote})",
                "pending": pending,
                "checked_at": runner.get("checked_at"),
            }
        else:
            qnote = f"В очереди: {pending}." if pending else "Очередь пуста."
            out["tg"] = {
                "ok": bool(tok and repo) or env("TG_QUEUE_MODE").lower() in ("1", "true", "yes", "github"),
                "text": f"Отправка через GitHub Actions ({repo}). {qnote} Первая проверка раннера ещё не прошла.",
                "pending": pending,
            }
    else:
        tok, chat = tg_conf()
        if not (tok and chat):
            out["tg"] = {"ok": False, "text": "Не хватает: " + ", ".join(missing("tg"))}
        else:
            try:
                me = tg_call("getMe")
                c = tg_call("getChat", {"chat_id": chat})
                m = tg_call("getChatMember", {"chat_id": chat, "user_id": me["id"]})
                can = m.get("status") == "creator" or (m.get("status") == "administrator" and m.get("can_post_messages"))
                out["tg"] = {"ok": bool(can), "bot": me.get("username"), "chat_title": c.get("title"),
                             "text": f"Бот @{me.get('username')} в «{c.get('title')}»: " +
                             ("может публиковать" if can else "нет права публиковать сообщения")}
            except SocialError as e:
                out["tg"] = {"ok": False, "text": str(e)}
    if not vk_enabled():
        return out
    tok, gid = vk_conf()
    if not (tok and gid):
        out["vk"] = {"ok": False, "text": "Не хватает: " + ", ".join(missing("vk"))}
    else:
        try:
            g = vk_call("groups.getById", group_id=gid)
            g = (g.get("groups") if isinstance(g, dict) else g) or [{}]
            out["vk"] = {"ok": True, "text": f"Ключ подходит, сообщество «{g[0].get('name', gid)}»"}
        except SocialError as e:
            out["vk"] = {"ok": False, "text": str(e)}
    return out


# ---------------- картинки ----------------
def to_jpeg(data):
    """WebP и прочее -> JPEG: Telegram и ВК принимают JPEG надёжнее."""
    from PIL import Image, ImageOps
    im = Image.open(io.BytesIO(data))
    im = ImageOps.exif_transpose(im)
    if im.mode not in ("RGB", "L"):
        bg = Image.new("RGB", im.size, (255, 255, 255))
        im = im.convert("RGBA")
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert("RGB")
    if max(im.size) > 2560:
        im.thumbnail((2560, 2560))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return buf.getvalue(), im.size


def site_file(st, site_bucket, src):
    """Файл с сайта: сначала из бакета сайта, потом по публичному адресу."""
    if src.startswith(SITE):
        src = src[len(SITE):]
    try:
        return st.get(site_bucket, src.lstrip("/"))
    except (NotFound, ValueError):
        pass
    if src.startswith("/"):
        try:
            return fetch(SITE + src, MAX_IMAGE)
        except Exception:
            return None
    return None


# ---------------- текст поста статьи ----------------
def esc(s):
    return html.escape(s or "", quote=False)


def short(text, limit):
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit - 1]
    m = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if m > limit * 0.5:
        return cut[:m + 1]
    m = cut.rfind(" ")
    return (cut[:m] if m > 0 else cut).rstrip(" ,;:—-") + "…"


def article_url(slug):
    return f"{SITE}/blog/{slug}/"


def article_post(a):
    """Пост по статье: заголовок, краткий текст, ссылка, обложка."""
    title = re.sub(r"\s+", " ", a.get("title") or "").replace("\xa0", " ").strip()
    lead = re.sub(r"\s+", " ", a.get("lead") or "").replace("\xa0", " ").strip()
    url = article_url(a["slug"])
    cover = (a.get("cover") or {}).get("src") if isinstance(a.get("cover"), dict) else a.get("cover")
    tail_tg = '\n\n<a href="' + esc(url) + '">Читать статью на сайте</a>'
    head_tg = "<b>" + esc(title) + "</b>"
    room = (TG_CAPTION if cover else TG_TEXT) - len(head_tg) - len(tail_tg) - 4
    body = short(lead, max(room, 40))
    tg = head_tg + ("\n\n" + esc(body) if body else "") + tail_tg
    tail_vk = "\n\nЧитать статью: " + url
    body_vk = short(lead, VK_TEXT - len(title) - len(tail_vk) - 4)
    vk = title + ("\n\n" + body_vk if body_vk else "") + tail_vk
    return {"title": title, "url": url, "cover": cover, "tg": tg, "vk": vk,
            "tg_len": len(re.sub(r"<[^>]+>", "", html.unescape(tg)))}


# ---------------- отправка ----------------
def _tg_link(res):
    _, chat = tg_conf()
    mid = res[0]["message_id"] if isinstance(res, list) else res.get("message_id")
    if chat.startswith("@"):
        return f"https://t.me/{chat[1:]}/{mid}"
    if chat.startswith("-100"):
        return f"https://t.me/c/{chat[4:]}/{mid}"
    return None


def tg_send(text, photos=None, video=None):
    """photos: список байтов JPEG. Возвращает {id, url}."""
    _, chat = tg_conf()
    photos = photos or []
    if video:
        res = tg_call("sendVideo", {"chat_id": chat, "caption": text or None, "supports_streaming": "true"},
                      {"video": ("video.mp4", video[1], video[0])})
    elif len(photos) == 1:
        res = tg_call("sendPhoto", {"chat_id": chat, "caption": text or None, "parse_mode": "HTML"},
                      {"photo": ("cover.jpg", photos[0], "image/jpeg")})
    elif len(photos) > 1:
        media, files = [], {}
        for i, p in enumerate(photos[:10]):
            files[f"p{i}"] = (f"p{i}.jpg", p, "image/jpeg")
            item = {"type": "photo", "media": f"attach://p{i}"}
            if i == 0 and text:
                item.update({"caption": text, "parse_mode": "HTML"})
            media.append(item)
        res = tg_call("sendMediaGroup", {"chat_id": chat, "media": media}, files)
    else:
        res = tg_call("sendMessage", {"chat_id": chat, "text": text, "parse_mode": "HTML",
                                      "link_preview_options": {"is_disabled": False}})
    ids = [x["message_id"] for x in res] if isinstance(res, list) else [res["message_id"]]
    if not ids:
        raise SocialError("Telegram: пустой ответ")
    return {"id": ids[0], "ids": ids, "url": _tg_link(res)}


def _vk_photo(data):
    _, gid = vk_conf()
    user = vk_user_token()
    if not user:
        raise SocialError("для обложки нужен ключ пользователя ВК, запись без обложки не публикуем")
    up = vk_call("photos.getWallUploadServer", token=user, group_id=gid)
    body, ctype = _multipart({}, {"photo": ("photo.jpg", data, "image/jpeg")})
    try:
        r = json.loads(_open(up["upload_url"], body, ctype, timeout=60))
    except Exception:
        raise SocialError("ВК: не получилось загрузить фото")
    if not r.get("photo") or r.get("photo") == "[]":
        raise SocialError("ВК: сервер не принял фото")
    saved = vk_call("photos.saveWallPhoto", token=user, group_id=gid, photo=r["photo"], server=r["server"], hash=r["hash"])
    p = saved[0]
    return f"photo{p['owner_id']}_{p['id']}"


def _vk_video(video, title):
    _, gid = vk_conf()
    v = vk_call("video.save", group_id=gid, name=(title or "Видео")[:120], wallpost=0)
    body, ctype = _multipart({}, {"video_file": ("video.mp4", video[1], video[0])})
    try:
        _open(v["upload_url"], body, ctype, timeout=120)
    except Exception:
        raise SocialError("ВК: не получилось загрузить видео")
    return f"video{v['owner_id']}_{v['video_id']}"


def vk_send(text, photos=None, video=None, title=""):
    _, gid = vk_conf()
    att = []
    if video:
        att.append(_vk_video(video, title))
    for p in (photos or [])[:10]:
        att.append(_vk_photo(p))
    r = vk_call("wall.post", owner_id="-" + gid, from_group=1, message=text, attachments=",".join(att) or None)
    pid = r["post_id"] if isinstance(r, dict) else r
    return {"id": pid, "url": f"https://vk.ru/wall-{gid}_{pid}"}


# ---------------- журнал отправленных статей (защита от дублей) ----------------
def sent_get(st, data, slug, net):
    return get_json(st, data, f"social/sent/{slug}.{net}.json")


def sent_put(st, data, slug, net, rec):
    put_json(st, data, f"social/sent/{slug}.{net}.json", rec)


def sent_id_get(st, data, aid, net):
    return get_json(st, data, f"social/sent/by-id/{aid}.{net}.json")


def article_sent(st, data, a, net):
    """Запись об отправке статьи: по id статьи, а для старых записей по адресу статьи."""
    rec = sent_id_get(st, data, a["id"], net) if a.get("id") else None
    if not rec and a.get("slug"):
        rec = sent_get(st, data, a["slug"], net)
    return rec


def article_mark_sent(st, data, a, net, rec):
    if a.get("id"):
        put_json(st, data, f"social/sent/by-id/{a['id']}.{net}.json", rec)
    if a.get("slug"):
        sent_put(st, data, a["slug"], net, rec)


def _cover_jpeg(st, site_bucket, cover):
    if not cover:
        return None
    raw = site_file(st, site_bucket, cover)
    return to_jpeg(raw)[0] if raw else None


def draft_post(a):
    """Пост по черновику: заголовок, краткий текст и обложка. Ссылки на сайт нет, статьи там ещё может не быть."""
    title = re.sub(r"\s+", " ", a.get("title") or "").replace("\xa0", " ").strip()
    lead = re.sub(r"\s+", " ", a.get("lead") or "").replace("\xa0", " ").strip()
    cover = (a.get("cover") or {}).get("src") if isinstance(a.get("cover"), dict) else a.get("cover")
    head_tg = "<b>" + esc(title) + "</b>"
    body = short(lead, max((TG_CAPTION if cover else TG_TEXT) - len(head_tg) - 4, 40))
    dist = a.get("distributions") or {}
    tg_custom = ((dist.get("tg") or {}).get("text") or "").strip()
    vk_custom = ((dist.get("vk") or {}).get("text") or "").strip()
    tg = esc(short(tg_custom, TG_CAPTION if cover else TG_TEXT)) if tg_custom else (head_tg + ("\n\n" + esc(body) if body else ""))
    vk = short(vk_custom, VK_TEXT) if vk_custom else (title + ("\n\n" + short(lead, VK_TEXT - len(title) - 4) if lead else ""))
    return {"title": title, "cover": cover, "tg": tg, "vk": vk}


def _rec_is_sent(rec, dry):
    return bool(rec and not rec.get("queued") and rec.get("ok", True) is not False and not (rec.get("dry") and not dry))


JOB_DONE_PREFIX = "social/tg-done/"


def job_done_get(st, data, jid):
    return get_json(st, data, f"{JOB_DONE_PREFIX}{jid}.json")


def job_done_put(st, data, jid, rec):
    put_json(st, data, f"{JOB_DONE_PREFIX}{jid}.json", {"job_id": jid, "at": int(time.time()), **rec})


def _enqueue_article_tg(st, data, a, post, resend=False):
    now = int(time.time())
    aid = a.get("id")
    slug = a.get("slug")
    jid = f"article-{aid}" if aid else f"article-slug-{slug}"
    if resend:
        # у повторной отправки своё задание: обработчик отличает его от уже выполненного первого
        jid = f"{jid}-r{now}-{secrets.token_hex(3)}"
    job = {
        "id": jid,
        "kind": "article",
        "article_id": aid,
        "slug": slug,
        "title": post["title"],
        "text": post["tg"],
        "cover": post.get("cover"),
        "created": now,
        "attempts": 0,
        "last_error": None,
    }
    if resend:
        job["resend"] = True
    queue_put(st, data, job)
    rec = {"slug": slug, "article_id": aid, "net": "tg", "queued": True, "ok": None,
           "job_id": jid,
           "id": None, "url": None, "at": now, "dry": False}
    article_mark_sent(st, data, a, "tg", rec)
    trig = trigger_tg_workflow()
    return job, trig


def send_draft(st, data, site_bucket, a, net, resend=False):
    """Кнопка «ВК» или «ТГ» у статьи: отправляет только в эту площадку, на сайт статью не выкладывает.
    Повторное нажатие без подтверждения второй пост не создаёт. resend=True — человек подтвердил
    повторную отправку в Telegram (пост в канале удалён): статья снова встаёт в очередь новым заданием.
    Возвращает {ok, message, ...}."""
    if net == "vk" and not vk_enabled():
        return {"ok": False, "disabled": True, "message": VK_DISABLED_MSG}
    name = NET_NAME[net]
    where = "во ВК" if net == "vk" else "в Telegram"
    if not (a.get("title") or "").strip():
        return {"ok": False, "message": f"Добавьте заголовок, без него статью не отправить {where}"}
    done = article_sent(st, data, a, net)
    dry = dry_run()
    resend = bool(resend) and net == "tg"
    if _rec_is_sent(done, dry) and not resend:
        when = time.strftime("%d.%m.%Y", time.localtime(done["at"])) if done.get("at") else ""
        return {"ok": True, "skipped": True, "url": done.get("url"), "dry": bool(done.get("dry")),
                "message": f"Эта статья уже была {where}" + (f" {when}" if when else "") + ", второй пост не создаём"}
    if resend and done and done.get("queued") and not dry:
        return {"ok": True, "queued": True, "skipped": True,
                "message": "Повторная отправка уже в очереди — статья появится в канале в течение 1–2 минут"}
    if net == "tg" and done and done.get("queued") and not dry:
        trig = trigger_tg_workflow()
        return {"ok": True, "queued": True, "dispatched": trig["ok"],
                "message": "Статья уже в очереди на отправку в Telegram — появится в канале в течение 1–2 минут"}
    if net == "tg" and not tg_queue_enabled() and not tg_channel_id():
        return {"ok": False, "not_connected": True,
                "message": "Telegram-канал ещё не подключён, статья туда не отправлена"}
    if not configured(net) and not dry:
        return {"ok": False, "not_connected": True,
                "message": f"{name} ещё не подключён, статья туда не отправлена"}
    live = a.get("status") == "published" and a.get("slug")
    post = article_post(a) if live else draft_post(a)
    try:
        photos = []
        jpeg = _cover_jpeg(st, site_bucket, post["cover"])
        if post["cover"] and not jpeg:
            raise SocialError("обложка статьи не найдена, без обложки не публикуем")
        if jpeg:
            photos = [jpeg]
        if dry:
            r = {"id": None, "url": None}
        elif net == "tg" and tg_queue_enabled():
            _, trig = _enqueue_article_tg(st, data, a, post, resend=resend and _rec_is_sent(done, dry))
            msg = "Статья поставлена в очередь на отправку в Telegram — появится в канале в течение 1–2 минут"
            if resend and _rec_is_sent(done, dry):
                msg = "Повторная отправка поставлена в очередь — статья появится в канале новым постом в течение 1–2 минут"
            if not trig["ok"]:
                msg += " (уйдёт по расписанию)" if resend else ""
                if not resend:
                    msg = "Статья поставлена в очередь на отправку в Telegram (уйдёт по расписанию)"
            return {"ok": True, "queued": True, "dispatched": trig["ok"], "message": msg}
        elif net == "tg":
            r = tg_send(post["tg"], photos)
        else:
            r = vk_send(post["vk"], photos, title=post["title"])
    except SocialError as e:
        return {"ok": False, "message": f"Не получилось отправить {where}: {e}"}
    except Exception:
        log.exception("social: draft %s failed", net)
        return {"ok": False, "message": f"Не получилось отправить {where}, попробуйте ещё раз"}
    rec = {"slug": a.get("slug"), "article_id": a.get("id"), "net": net, "ok": True, "queued": False,
           "id": r.get("id"), "url": r.get("url"), "at": int(time.time()), "dry": dry}
    article_mark_sent(st, data, a, net, rec)
    msg = f"Статья отправлена {where}"
    if resend and net == "tg":
        msg = "Статья ещё раз отправлена в Telegram"
    if dry:
        msg += ". Это пробный режим: на площадку ничего не ушло"
    return {"ok": True, "dry": dry, "url": r.get("url"), "message": msg}


def article_social_brief(st, data, a):
    out = {}
    for n in NETS:
        rec = article_sent(st, data, a, n)
        if rec and not (rec.get("dry") and not dry_run()):
            item = {"at": rec.get("at"), "url": rec.get("url")}
            if rec.get("queued"):
                item["queued"] = True
            elif rec.get("ok") is False:
                item["error"] = rec.get("error") or "ошибка отправки"
            out[n] = item
    return out


def publish_article(st, data, site_bucket, a, nets=None, force_dry=False):
    if nets is None:
        nets = active_nets()
    elif not vk_enabled():
        nets = tuple(n for n in nets if n != "vk")
    """Отправляет статью в соцсети. Уже отправленную туда же повторно не шлёт. Ошибки не бросает."""
    out = {}
    try:
        post = article_post(a)
    except Exception:
        log.exception("social: post build failed")
        return {n: {"ok": False, "error": "не получилось собрать пост"} for n in nets}
    jpeg = None
    for net in nets:
        try:
            done = sent_get(st, data, a["slug"], net)
            if _rec_is_sent(done, force_dry or dry_run()):
                out[net] = {"ok": True, "skipped": True, "url": done.get("url"), "at": done.get("at")}
                continue
            if force_dry or dry_run():
                out[net] = {"ok": True, "dry": True}
                continue
            if not configured(net):
                out[net] = {"ok": False, "missing": missing(net),
                            "error": "не настроено: " + ", ".join(missing(net))}
                continue
            if net == "tg" and tg_queue_enabled():
                _, trig = _enqueue_article_tg(st, data, a, post)
                out[net] = {"ok": True, "queued": True, "dispatched": trig["ok"]}
                continue
            photos = []
            if post["cover"]:
                if jpeg is None:
                    raw = site_file(st, site_bucket, post["cover"])
                    jpeg = to_jpeg(raw)[0] if raw else False
                if jpeg:
                    photos = [jpeg]
                elif net == "vk":
                    raise SocialError("обложка статьи не найдена, без обложки не публикуем")
            if net == "tg":
                r = tg_send(post["tg"] if photos else _tg_no_cover(post), photos)
            else:
                r = vk_send(post["vk"], photos, title=post["title"])
            sent_put(st, data, a["slug"], net, {"slug": a["slug"], "article_id": a.get("id"), "net": net,
                                                "ok": True, "queued": False,
                                                "id": r["id"], "url": r.get("url"), "at": int(time.time())})
            out[net] = {"ok": True, "url": r.get("url")}
        except SocialError as e:
            out[net] = {"ok": False, "error": str(e)}
        except Exception:
            log.exception("social: %s failed", net)
            out[net] = {"ok": False, "error": "не получилось отправить"}
    return out


def _tg_no_cover(post):
    return post["tg"]


def article_social_state(st, data, slug):
    return {n: sent_get(st, data, slug, n) for n in NETS}


# ---------------- перенос статей блога ----------------
class _Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.h1, self.lead, self.cover, self.dt = "", "", None, None
        self._in = None
        self._buf = []

    def handle_starttag(self, tag, attrs):
        at = dict(attrs)
        cls = (at.get("class") or "").split()
        if tag == "h1" and not self.h1:
            self._in, self._buf = "h1", []
        elif tag == "p" and "a-lead" in cls and not self.lead:
            self._in, self._buf = "lead", []
        elif tag == "img" and not self.cover:
            self.cover = at.get("src")
        elif tag == "time" and at.get("datetime") and not self.dt:
            self.dt = at["datetime"]
        elif tag == "meta" and at.get("property") == "og:image" and not self.cover:
            self.cover = at.get("content")

    def handle_endtag(self, tag):
        if self._in and tag in ("h1", "p"):
            txt = "".join(self._buf).strip()
            if self._in == "h1":
                self.h1 = txt
            else:
                self.lead = txt
            self._in = None

    def handle_data(self, d):
        if self._in:
            self._buf.append(d)


def parse_page(raw, slug):
    p = _Page()
    p.feed(raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw)
    ts = 0
    if p.dt:
        try:
            from datetime import datetime
            ts = int(datetime.fromisoformat(p.dt).timestamp())
        except ValueError:
            ts = 0
    return {"slug": slug, "title": p.h1, "lead": p.lead, "cover": {"src": p.cover} if p.cover else None,
            "published_at": ts}


def blog_articles(st, data, site_bucket, public=True):
    """Опубликованные статьи: из кабинета и со страниц блога в бакете сайта (или с публичного сайта)."""
    arts = {}
    for k in st.list(data, "articles/"):
        a = get_json(st, data, k)
        if a and a.get("status") == "published" and a.get("slug"):
            arts[a["slug"]] = a
    pages = {}
    for k in st.list(site_bucket, "blog/"):
        m = re.match(r"^blog/([a-z0-9-]+)/index\.html$", k)
        if m:
            pages[m.group(1)] = lambda k=k: st.get(site_bucket, k)
    if not pages and public:
        try:
            sm = fetch(SITE + "/blog/sitemap.xml", 2_000_000).decode()
            for slug in re.findall(r"<loc>https://aktuality\.ru/blog/([a-z0-9-]+)/</loc>", sm):
                pages[slug] = lambda slug=slug: fetch(f"{SITE}/blog/{slug}/", 2_000_000)
        except Exception:
            log.exception("social: sitemap unavailable")
    for slug, load in pages.items():
        if slug in arts:
            continue
        try:
            arts[slug] = parse_page(load(), slug)
        except Exception:
            log.exception("social: page %s unreadable", slug)
    return sorted(arts.values(), key=lambda a: (a.get("published_at") or 0, a["slug"]))


def migrate_plan(st, data, site_bucket, nets=("tg",)):
    rows = []
    for a in blog_articles(st, data, site_bucket):
        post = article_post(a)
        rows.append({"slug": a["slug"], "title": post["title"], "url": post["url"], "cover": post["cover"],
                     "published_at": a.get("published_at"), "tg": post["tg"], "vk": post["vk"], "tg_len": post["tg_len"],
                     "sent": {n: bool(sent_get(st, data, a["slug"], n)) for n in nets}})
    return rows


def migrate_step(st, data, site_bucket, nets=("tg",), limit=1, dry=True, pause=3.0, sleep=time.sleep):
    """Отправляет до limit ещё не отправленных статей. dry=True: только показывает посты."""
    rows = migrate_plan(st, data, site_bucket, nets)
    todo = [r for r in rows if not all(r["sent"].values())]
    if dry:
        return {"dry_run": True, "total": len(rows), "pending": len(todo), "posts": rows}
    sent, errors = [], []
    arts = {a["slug"]: a for a in blog_articles(st, data, site_bucket)}
    for i, r in enumerate(todo[:max(1, limit)]):
        if i and pause:
            sleep(pause)
        need = [n for n in nets if not r["sent"].get(n)]
        res = publish_article(st, data, site_bucket, arts[r["slug"]], tuple(need))
        sent.append({"slug": r["slug"], "title": r["title"], "result": res})
        errors += [n for n, x in res.items() if not x.get("ok")]
    left = len(todo) - len(sent)
    return {"dry_run": False, "total": len(rows), "sent": sent, "left": max(left, 0), "errors": len(errors)}


# ---------------- вкладка «Автопостинг» ----------------
KINDS = {"post": "Пост", "carousel": "Карусель", "video": "Видео"}
STATUSES = {"draft": "Черновик", "approved": "Согласован", "queued": "В очереди", "partial": "Опубликован частично", "published": "Опубликован"}
PID = re.compile(r"^[a-f0-9]{12}$")
MID = re.compile(r"^[a-f0-9]{16}$")


def _pkey(pid):
    return f"social/posts/{pid}.json"


def post_get(st, data, pid):
    if not PID.match(pid or ""):
        return None
    return get_json(st, data, _pkey(pid))


def post_save(st, data, p):
    put_json(st, data, _pkey(p["id"]), p)


def posts_all(st, data):
    out = [p for p in (get_json(st, data, k) for k in st.list(data, "social/posts/")) if p]
    return sorted(out, key=lambda p: -p.get("updated", 0))


def media_meta(st, data, mid):
    if not MID.match(mid or ""):
        return None
    return get_json(st, data, f"social/media/{mid}.json")


def media_bytes(st, data, mid):
    return st.get(data, f"social/media/{mid}.bin")


def _clean_media(st, data, lst):
    out = []
    for m in (lst or [])[:10]:
        mid = m.get("id") if isinstance(m, dict) else m
        meta = media_meta(st, data, mid)
        if meta and meta.get("ready"):
            out.append({k: meta.get(k) for k in ("id", "type", "ctype", "w", "h", "size", "name")})
    return out


def _clean_targets(t):
    return [n for n in NETS if n in (t or [])]


def post_create(st, data, d, me):
    now = int(time.time())
    p = {"id": secrets.token_hex(6), "kind": d.get("kind") if d.get("kind") in KINDS else "post", "title": "",
         "text": "", "media": [], "targets": [], "status": "draft",
         "results": {}, "author": me, "created": now, "updated": now}
    post_save(st, data, p)
    return p


def post_update(st, data, p, d, me):
    if p["status"] in ("queued", "published", "partial"):
        raise BadRequest("Материал уже в очереди или опубликован и не меняется")
    if d.get("kind") in KINDS:
        p["kind"] = d["kind"]
    p["title"] = re.sub(r"\s+", " ", str(d.get("title") or "")).strip()[:200]
    p["text"] = str(d.get("text") or "").replace("\r\n", "\n").strip()[:VK_TEXT]
    p["media"] = _clean_media(st, data, d.get("media"))
    if p["status"] == "approved":
        p["status"] = "draft"  # после правки нужно согласовать заново
        p.pop("approved_at", None)
        p.pop("approved_via", None)
    p["updated"] = int(time.time())
    p["edited_by"] = me
    post_save(st, data, p)
    return p


def validate_post(p):
    errs = []
    kind = p["kind"]
    media = p.get("media") or []
    imgs = [m for m in media if m["type"] == "image"]
    vids = [m for m in media if m["type"] == "video"]
    if kind == "post" and not p.get("text") and not imgs:
        errs.append("Добавьте текст или картинку")
    if kind == "carousel" and len(imgs) < 2:
        errs.append("Для карусели нужно хотя бы 2 картинки")
    if kind == "carousel" and vids:
        errs.append("В карусели могут быть только картинки")
    if kind == "video" and len(vids) != 1:
        errs.append("Добавьте одно видео")
    if kind == "post" and len(imgs) > 1:
        errs.append("В посте одна картинка, для нескольких выберите «Карусель»")
    tg_limit = TG_TEXT if kind == "post" and not imgs else TG_CAPTION
    if len(p.get("text") or "") > tg_limit:
        errs.append(f"Для Telegram текст длиннее {tg_limit} знаков, сократите его")
    return errs


def post_approve(st, data, p, me):
    if p["status"] in ("queued", "published", "partial"):
        raise BadRequest("Материал уже в очереди или опубликован")
    errs = validate_post(p)
    if errs:
        raise BadRequest(". ".join(errs))
    p["status"] = "approved"
    p["approved_at"] = int(time.time())
    p["approved_by"] = me
    p.pop("approved_via", None)  # согласование кнопкой в кабинете
    p["updated"] = p["approved_at"]
    post_save(st, data, p)
    return p


def post_approve_chat(st, data, p, me):
    """Согласование из чата: человек ответил агенту «да», и агент публикует материал через MCP.
    me — владелец токена агента. В карточке видно, что согласовали в чате, и кто владелец токена."""
    if p["status"] != "draft":
        return p
    p = post_approve(st, data, p, me)
    p["approved_via"] = "chat"
    post_save(st, data, p)
    return p


def post_unapprove(st, data, p):
    if p["status"] != "approved":
        raise BadRequest("Вернуть в черновики можно только согласованный материал")
    p["status"] = "draft"
    p.pop("approved_at", None)
    p.pop("approved_via", None)
    p["updated"] = int(time.time())
    post_save(st, data, p)
    return p


def material_preview(p):
    """Как материал будет выглядеть в каждой сети (текст без разметки)."""
    return {n: {"text": p.get("text") or "", "media": len(p.get("media") or [])} for n in p.get("targets", [])}


def was_sent(x, dry):
    """Площадка уже получила материал. Пробная отправка не считается, когда пробный режим выключен."""
    return bool(x and x.get("ok") and not (x.get("dry") and not dry))


def post_publish(st, data, p, d=None):
    """Отправка согласованного материала в выбранные площадки: nets = ["tg"], ["vk"] или ["tg", "vk"].
    Повторная отправка на ту же площадку второй пост не создаёт."""
    if p["status"] == "draft":
        raise BadRequest("Сначала согласуйте материал")
    dry = dry_run()
    results = dict(p.get("results") or {})
    act = active_nets()
    if d is not None and "nets" in d:
        raw_nets = _clean_targets(d.get("nets"))
        if "vk" in raw_nets and not vk_enabled():
            raise BadRequest(VK_DISABLED_MSG)
        nets = [n for n in raw_nets if n in act]
    else:
        nets = [n for n in act if not was_sent(results.get(n), dry)]
    if not nets:
        raise BadRequest("Выберите, куда опубликовать: Telegram, ВК или обе площадки" if vk_enabled() else "Выберите, куда опубликовать")
    skipped = []
    queued = []
    media = p.get("media") or []
    imgs = [m for m in media if m["type"] == "image"]
    vids = [m for m in media if m["type"] == "video"]
    photos = video = None
    for net in nets:
        if was_sent(results.get(net), dry):
            skipped.append(net)
            continue
        try:
            if net == "tg" and not tg_queue_enabled() and not tg_channel_id():
                results[net] = {"ok": False, "error": "Telegram-канал ещё не указан"}
                continue
            if dry:
                results[net] = {"ok": True, "dry": True, "id": None, "url": None, "at": int(time.time())}
                continue
            if not configured(net):
                results[net] = {"ok": False, "error": "не настроено: " + ", ".join(missing(net))}
                continue
            if net == "tg" and tg_queue_enabled():
                if (results.get("tg") or {}).get("queued"):
                    trig = trigger_tg_workflow()
                    queued.append("tg")
                    results["tg"]["dispatched"] = trig["ok"]
                    continue
                now = int(time.time())
                job = {
                    "id": f"post-{p['id']}",
                    "kind": "post",
                    "post_id": p["id"],
                    "title": p.get("title") or "",
                    "text": esc(p.get("text") or ""),
                    "media": media,
                    "created": now,
                    "attempts": 0,
                    "last_error": None,
                }
                queue_put(st, data, job)
                trig = trigger_tg_workflow()
                results["tg"] = {"ok": False, "queued": True, "dispatched": trig["ok"], "at": now}
                queued.append("tg")
                continue
            if photos is None:
                photos = [to_jpeg(media_bytes(st, data, m["id"]))[0] for m in imgs]
            if vids and video is None:
                video = (vids[0].get("ctype") or "video/mp4", media_bytes(st, data, vids[0]["id"]))
            text = p.get("text") or ""
            if net == "tg":
                r = tg_send(esc(text), photos, video)
            else:
                r = vk_send(text, photos, video, title=p.get("title"))
            results[net] = {"ok": True, "queued": False, "dry": False, "id": r["id"], "url": r.get("url"), "at": int(time.time())}
        except SocialError as e:
            results[net] = {"ok": False, "queued": False, "error": str(e)}
        except Exception:
            log.exception("social: material %s -> %s failed", p["id"], net)
            results[net] = {"ok": False, "queued": False, "error": "не получилось отправить"}
    p["results"] = results
    done = [n for n in NETS if was_sent(results.get(n), dry)]
    done_act = [n for n in act if was_sent(results.get(n), dry)]
    queued_act = [n for n in act if (results.get(n) or {}).get("queued")]
    p["targets"] = done
    if len(done_act) == len(act):
        p["status"] = "published"
        p["published_at"] = p.get("published_at") or int(time.time())
    elif done:
        p["status"] = "partial"
    elif queued_act:
        p["status"] = "queued"
    p["updated"] = int(time.time())
    post_save(st, data, p)
    out = dict(p)
    out["publish"] = {"nets": nets, "skipped": skipped, "queued": queued, "dry": dry,
                      "sent": [n for n in nets if n not in skipped and (results.get(n) or {}).get("ok")],
                      "failed": [n for n in nets if n not in skipped and n not in queued and not (results.get(n) or {}).get("ok")]}
    return out


def post_delete(st, data, p):
    for m in p.get("media") or []:
        used = any(m["id"] == x.get("id") for q in posts_all(st, data) if q["id"] != p["id"] for x in q.get("media") or [])
        if not used:
            st.delete(data, f"social/media/{m['id']}.bin")
            st.delete(data, f"social/media/{m['id']}.json")
    st.delete(data, _pkey(p["id"]))


# ---- загрузка файлов кусками (в приватный бакет кабинета, на сайте их нет) ----
def _sniff(head):
    if head[:3] == b"\xff\xd8\xff" or head[:8] == b"\x89PNG\r\n\x1a\n" or head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image", "image/jpeg"
    if head[4:8] == b"ftyp":
        return "video", "video/mp4"
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "video", "video/webm"
    return None, None


def upload_start(st, data, d):
    try:
        size = int(d.get("size") or 0)
    except (TypeError, ValueError):
        size = 0
    if size <= 0:
        raise BadRequest("Пустой файл")
    if size > MAX_VIDEO:
        raise BadRequest("Файл больше 48 МБ")
    mid = secrets.token_hex(8)
    parts = (size + MAX_PART - 1) // MAX_PART
    put_json(st, data, f"social/media/{mid}.json", {"id": mid, "size": size, "parts": parts, "ready": False,
                                                   "name": str(d.get("name") or "")[:120], "created": int(time.time())})
    return {"id": mid, "parts": parts, "part_size": MAX_PART}


def upload_part(st, data, mid, d):
    meta = media_meta(st, data, mid)
    if not meta or meta.get("ready"):
        raise BadRequest("Загрузка не найдена")
    try:
        i = int(d.get("index"))
        raw = base64.b64decode(d.get("data") or "", validate=True)
    except Exception:
        raise BadRequest("Не получилось прочитать кусок файла")
    if not 0 <= i < meta["parts"] or len(raw) > MAX_PART:
        raise BadRequest("Неверный кусок файла")
    st.put(data, f"social/media/{mid}.part{i}", raw, "application/octet-stream")
    return {"ok": True}


def upload_finish(st, data, mid):
    meta = media_meta(st, data, mid)
    if not meta:
        raise BadRequest("Загрузка не найдена")
    if meta.get("ready"):
        return meta
    buf = io.BytesIO()
    for i in range(meta["parts"]):
        try:
            buf.write(st.get(data, f"social/media/{mid}.part{i}"))
        except NotFound:
            raise BadRequest("Файл загрузился не целиком, попробуйте ещё раз")
    raw = buf.getvalue()
    kind, ctype = _sniff(raw[:16])
    if not kind:
        raise BadRequest("Подойдут JPG, PNG, WebP, MP4 или WebM")
    if kind == "image" and len(raw) > MAX_IMAGE:
        raise BadRequest("Картинка больше 8 МБ")
    if kind == "image":
        try:
            raw, (w, h) = to_jpeg(raw)
        except Exception:
            raise BadRequest("Не получилось прочитать картинку")
        meta.update({"w": w, "h": h})
        ctype = "image/jpeg"
    meta.update({"type": kind, "ctype": ctype, "size": len(raw), "ready": True})
    st.put(data, f"social/media/{mid}.bin", raw, ctype)
    for i in range(meta["parts"]):
        st.delete(data, f"social/media/{mid}.part{i}")
    put_json(st, data, f"social/media/{mid}.json", meta)
    return {k: meta.get(k) for k in ("id", "type", "ctype", "w", "h", "size", "name")}


# ---------------- материалы автопостинга через MCP (ИИ-агент кладёт черновик) ----------------
def store_media_bytes(st, data, raw, name=""):
    """Кладёт готовый файл в хранилище материалов автопостинга, как загрузка из кабинета."""
    kind, ctype = _sniff(raw[:16])
    if not kind:
        raise BadRequest("Подойдут JPG, PNG, WebP, MP4 или WebM")
    if kind == "image" and len(raw) > MAX_IMAGE:
        raise BadRequest("Картинка больше 8 МБ")
    if kind == "video" and len(raw) > MAX_VIDEO:
        raise BadRequest("Видео больше 48 МБ")
    meta = {"id": secrets.token_hex(8), "name": str(name or "")[:120], "created": int(time.time())}
    if kind == "image":
        try:
            raw, (w, h) = to_jpeg(raw)
        except Exception:
            raise BadRequest("Не получилось прочитать картинку")
        meta.update({"w": w, "h": h})
        ctype = "image/jpeg"
    meta.update({"type": kind, "ctype": ctype, "size": len(raw), "ready": True})
    st.put(data, f"social/media/{meta['id']}.bin", raw, ctype)
    put_json(st, data, f"social/media/{meta['id']}.json", meta)
    return meta


def mcp_create_post(st, data, d, me):
    """Материал от ИИ-агента: всегда черновик. Публикуется после согласия человека в чате или кнопкой в кабинете."""
    kind = d.get("kind") or "post"
    if kind not in KINDS:
        raise BadRequest("kind: post, carousel или video")
    media = d.get("media") or []
    if not isinstance(media, list):
        raise BadRequest("media: список картинок")
    p = post_create(st, data, {"kind": kind}, me)
    p["via"] = "agent"
    p = post_update(st, data, p, {"kind": kind, "title": d.get("title"), "text": d.get("text"), "media": media}, me)
    p["via"] = "agent"
    post_save(st, data, p)
    return p


# ---------------- обработчик очереди Telegram (запускается в GitHub Actions) ----------------
def _is_permanent_tg_error(msg):
    s = (msg or "").lower()
    if "telegram не ответил" in s:
        return False
    return any(x in s for x in ("bad request", "forbidden", "chat not found", "not enough rights",
                                "message is too long", "caption is too long", "wrong file",
                                "обложка статьи не найдена", "файл не найден"))


def process_tg_queue(st, data, site_bucket, dry=False, check_only=False):
    """Разбирает очередь social/tg-queue/ с машины, у которой открывается api.telegram.org.
    dry=True: ничего не отправляет и не меняет очередь.
    check_only=True: только проверяет доступ бота к каналу (getMe/getChat/getChatMember)."""
    now = int(time.time())
    old_mode = os.environ.get("TG_QUEUE_MODE")
    os.environ["TG_QUEUE_MODE"] = "direct"
    try:
        chk = check_access().get("tg") or {"ok": False, "text": "ошибка проверки"}
        runner_rec = {
            "ok": bool(chk.get("ok")),
            "bot": chk.get("bot"),
            "chat_title": chk.get("chat_title"),
            "text": chk.get("text"),
            "checked_at": now,
        }
        if not dry and st and data:
            try:
                runner_status_put(st, data, runner_rec)
            except Exception:
                log.exception("social: failed to save runner status")

        jobs = queue_list(st, data) if (st and data) else []
        summary = {"ok": bool(chk.get("ok")), "runner": runner_rec, "dry": dry, "check_only": check_only,
                   "queued": len(jobs), "sent": [], "failed": [], "retrying": [], "skipped": []}
        if check_only:
            return summary
        if not chk.get("ok") and not dry:
            summary["error"] = chk.get("text") or "Telegram недоступен"
            return summary

        for job in jobs:
            jid = job.get("id") or ""
            kind = job.get("kind")
            try:
                if kind == "article":
                    stub = {"id": job.get("article_id"), "slug": job.get("slug")}
                    existing = article_sent(st, data, stub, "tg")
                    if job.get("resend"):
                        # подтверждённая повторная отправка: пропускаем только если именно это задание уже выполнено
                        already = bool(job_done_get(st, data, jid)) or bool(
                            existing and existing.get("job_id") == jid and _rec_is_sent(existing, False))
                    else:
                        already = _rec_is_sent(existing, False)
                    if already:
                        if not dry:
                            queue_delete(st, data, jid)
                        summary["skipped"].append({"id": jid, "reason": "already_sent"})
                        continue
                    photos = []
                    if job.get("cover"):
                        jpeg = _cover_jpeg(st, site_bucket, job["cover"])
                        if not jpeg:
                            raise SocialError("обложка статьи не найдена, без обложки не публикуем")
                        photos = [jpeg]
                    if dry:
                        summary["sent"].append({"id": jid, "kind": kind, "dry": True, "photos": len(photos),
                                                "text_len": len(job.get("text") or "")})
                        continue
                    r = tg_send(job.get("text") or "", photos)
                    rec = {"slug": job.get("slug"), "article_id": job.get("article_id"), "net": "tg",
                           "ok": True, "queued": False, "id": r["id"], "url": r.get("url"),
                           "at": int(time.time()), "dry": False}
                    rec["job_id"] = jid
                    article_mark_sent(st, data, stub, "tg", rec)
                    job_done_put(st, data, jid, {"kind": kind, "article_id": job.get("article_id"), "id": r.get("id")})
                    queue_delete(st, data, jid)
                    summary["sent"].append({"id": jid, "kind": kind, "url": r.get("url")})

                elif kind == "post":
                    pid = job.get("post_id")
                    p = post_get(st, data, pid)
                    if not p:
                        if not dry:
                            queue_delete(st, data, jid)
                        summary["skipped"].append({"id": jid, "reason": "post_deleted"})
                        continue
                    if was_sent((p.get("results") or {}).get("tg"), False):
                        if not dry:
                            queue_delete(st, data, jid)
                        summary["skipped"].append({"id": jid, "reason": "already_sent"})
                        continue
                    media = p.get("media") or job.get("media") or []
                    imgs = [m for m in media if m.get("type") == "image"]
                    vids = [m for m in media if m.get("type") == "video"]
                    try:
                        photos = [to_jpeg(media_bytes(st, data, m["id"]))[0] for m in imgs]
                        video = ((vids[0].get("ctype") or "video/mp4", media_bytes(st, data, vids[0]["id"]))
                                 if vids else None)
                    except NotFound:
                        raise SocialError("файл не найден в хранилище")
                    if dry:
                        summary["sent"].append({"id": jid, "kind": kind, "dry": True,
                                                "photos": len(photos), "video": bool(video),
                                                "text_len": len(job.get("text") or "")})
                        continue
                    r = tg_send(job.get("text") or "", photos, video)
                    now2 = int(time.time())
                    results = dict(p.get("results") or {})
                    results["tg"] = {"ok": True, "queued": False, "dry": False, "id": r["id"],
                                     "url": r.get("url"), "at": now2}
                    p["results"] = results
                    act = active_nets()
                    done = [n for n in NETS if was_sent(results.get(n), False)]
                    done_act = [n for n in act if was_sent(results.get(n), False)]
                    p["targets"] = done
                    if len(done_act) == len(act):
                        p["status"] = "published"
                        p["published_at"] = p.get("published_at") or now2
                    elif done:
                        p["status"] = "partial"
                    p["updated"] = now2
                    post_save(st, data, p)
                    queue_delete(st, data, jid)
                    summary["sent"].append({"id": jid, "kind": kind, "url": r.get("url")})
                else:
                    if not dry:
                        queue_delete(st, data, jid)
                    summary["skipped"].append({"id": jid, "reason": "unknown_kind"})
            except Exception as e:
                err = str(e) if isinstance(e, SocialError) else f"ошибка отправки: {e}"
                if dry:
                    summary["failed"].append({"id": jid, "kind": kind, "error": err})
                    continue
                attempts = int(job.get("attempts") or 0) + 1
                permanent = _is_permanent_tg_error(err) or attempts >= MAX_QUEUE_ATTEMPTS
                now2 = int(time.time())
                if kind == "article":
                    stub = {"id": job.get("article_id"), "slug": job.get("slug")}
                    rec = {"slug": job.get("slug"), "article_id": job.get("article_id"), "net": "tg",
                           "ok": False, "queued": not permanent, "error": err, "at": now2, "dry": False}
                    article_mark_sent(st, data, stub, "tg", rec)
                elif kind == "post":
                    p = post_get(st, data, job.get("post_id"))
                    if p:
                        results = dict(p.get("results") or {})
                        results["tg"] = {"ok": False, "queued": not permanent, "error": err, "at": now2}
                        p["results"] = results
                        if permanent:
                            done = [n for n in NETS if was_sent(results.get(n), False)]
                            p["status"] = "partial" if done else "approved"
                        p["updated"] = now2
                        post_save(st, data, p)
                if permanent:
                    queue_delete(st, data, jid)
                    summary["failed"].append({"id": jid, "kind": kind, "error": err, "attempts": attempts})
                else:
                    job["attempts"] = attempts
                    job["last_error"] = err
                    job["last_attempt"] = now2
                    queue_put(st, data, job)
                    summary["retrying"].append({"id": jid, "kind": kind, "error": err, "attempts": attempts})
        return summary
    finally:
        if old_mode is None:
            os.environ.pop("TG_QUEUE_MODE", None)
        else:
            os.environ["TG_QUEUE_MODE"] = old_mode
