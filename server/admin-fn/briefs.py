"""Брифы для заказчиков: реестр брифов, публичная отправка ответов, файлы, просмотр в кабинете.

Хранение в приватном бакете данных (aktuality-admin-data):
  briefs/registry.json            список брифов: slug, компания, путь страницы, дата создания
  briefs/answers/<slug>.json      ответы заказчика (последняя версия) и история отправок
  briefs/files/<slug>/<id>.<ext>  загруженные логотипы и фото (наружу отдаются только через API кабинета)
  briefs/rate/<ip>-<час>.json     счётчик запросов с одного адреса
Конфиг вопросов лежит на сайте: /brief/<slug>/config.json (формат aktuality-brief/1).
"""
import base64
import hashlib
import io
import json
import re
import secrets
import time

from store import NotFound, get_json, put_json

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,60}$")
FILE_RE = re.compile(r"^[a-f0-9]{16}$")
MAX_BODY = 200 * 1024
MAX_FILE = 8 * 1024 * 1024
MAX_FILES_PER_BRIEF = 80
RATE_SUBMIT = 20      # отправок с одного адреса в час
RATE_UPLOAD = 120     # загрузок файлов с одного адреса в час
REGISTRY = "briefs/registry.json"


def _ans_key(slug):
    return f"briefs/answers/{slug}.json"


def registry(st, data):
    return get_json(st, data, REGISTRY, {"briefs": []})


def find(st, data, slug):
    if not SLUG_RE.match(slug or ""):
        return None
    for b in registry(st, data)["briefs"]:
        if b["slug"] == slug:
            return b
    return None


def add_brief(st, data, slug, company, page, project=""):
    reg = registry(st, data)
    for b in reg["briefs"]:
        if b["slug"] == slug:
            b.update({"company": company, "page": page, "project": project})
            put_json(st, data, REGISTRY, reg)
            return b
    b = {"slug": slug, "company": company, "page": page, "project": project, "created": int(time.time())}
    reg["briefs"].append(b)
    put_json(st, data, REGISTRY, reg)
    return b


def rate_ok(st, data, ip, kind, limit):
    hour = int(time.time() // 3600)
    key = "briefs/rate/" + hashlib.sha256(f"{kind}:{ip}".encode()).hexdigest()[:24] + f"-{hour}.json"
    rec = get_json(st, data, key, {"n": 0})
    if rec["n"] >= limit:
        return False
    rec["n"] += 1
    put_json(st, data, key, rec)
    return True


# ---------------- очистка ответов ----------------
def _s(v, n):
    if v is None:
        return ""
    if not isinstance(v, str):
        v = str(v)
    v = v.replace("\r\n", "\n").replace("\x00", "")
    return v.strip()[:n]


def _file_ref(f):
    if not isinstance(f, dict) or not FILE_RE.match(str(f.get("id") or "")):
        return None
    return {"id": f["id"], "name": _s(f.get("name"), 120), "kind": "svg" if f.get("kind") == "svg" else "image"}


def clean_answers(raw):
    """Ответы: {field_id: value}. Значение: строка, список строк, список групп/блоков/файлов."""
    if not isinstance(raw, dict):
        return {}
    out = {}
    for k, v in list(raw.items())[:200]:
        if not isinstance(k, str) or not re.match(r"^[a-z0-9_]{1,40}$", k):
            continue
        if isinstance(v, str):
            out[k] = _s(v, 5000)
        elif isinstance(v, list):
            lst = []
            for it in v[:60]:
                if isinstance(it, str):
                    if _s(it, 500):
                        lst.append(_s(it, 500))
                elif isinstance(it, dict):
                    fr = _file_ref(it)
                    if fr and set(it) <= {"id", "name", "kind", "url", "w", "h"}:
                        lst.append(fr)
                    else:
                        d = {}
                        for kk, vv in list(it.items())[:8]:
                            if isinstance(kk, str) and re.match(r"^[a-z0-9_]{1,20}$", kk):
                                d[kk] = vv if isinstance(vv, bool) else _s(vv, 1000)
                        if d:
                            lst.append(d)
            out[k] = lst
    return out


def clean_labels(raw):
    """Подписи вопросов и разделов на момент отправки, чтобы кабинет показывал ответы с названиями."""
    out = []
    if not isinstance(raw, list):
        return out
    for s in raw[:30]:
        if not isinstance(s, dict):
            continue
        fields = []
        for f in (s.get("fields") or [])[:40]:
            if isinstance(f, dict) and isinstance(f.get("id"), str):
                fields.append({"id": _s(f["id"], 40), "label": _s(f.get("label"), 200), "type": _s(f.get("type"), 20)})
        out.append({"id": _s(s.get("id"), 40), "title": _s(s.get("title"), 200), "fields": fields})
    return out


def filled_count(answers):
    n = 0
    for v in answers.values():
        if isinstance(v, str) and v:
            n += 1
        elif isinstance(v, list) and v:
            n += 1
    return n


def status_of(rec):
    if not rec or not rec.get("submits"):
        return "empty"
    return "updated" if rec["submits"] > 1 else "sent"


def summary(b, rec):
    rec = rec or {}
    seen = rec.get("seen_at") or 0
    return {"slug": b["slug"], "company": b["company"], "project": b.get("project", ""), "page": b["page"],
            "created": b.get("created"), "status": status_of(rec), "submits": rec.get("submits", 0),
            "submitted_at": rec.get("submitted_at"), "updated_at": rec.get("updated_at"),
            "contact": rec.get("contact", {}), "filled": filled_count(rec.get("answers") or {}),
            "new": bool(rec.get("submits")) and (rec.get("updated_at") or 0) > seen}


def list_briefs(st, data):
    out = []
    for b in registry(st, data)["briefs"]:
        out.append(summary(b, get_json(st, data, _ans_key(b["slug"]))))
    return sorted(out, key=lambda x: -(x.get("updated_at") or x.get("created") or 0))


def get_brief(st, data, b):
    rec = get_json(st, data, _ans_key(b["slug"]), {})
    return {"brief": summary(b, rec), "answers": rec.get("answers", {}), "sections": rec.get("sections", []),
            "history": rec.get("history", [])}


def mark_seen(st, data, slug):
    rec = get_json(st, data, _ans_key(slug))
    if rec:
        rec["seen_at"] = int(time.time())
        put_json(st, data, _ans_key(slug), rec)


def delete_answers(st, data, slug):
    """Удаляет ответы и файлы брифа, сам бриф остаётся в списке как «не заполнен»."""
    st.delete(data, _ans_key(slug))
    for k in st.list(data, f"briefs/files/{slug}/"):
        st.delete(data, k)


def submit(st, data, b, body):
    """Возвращает (код, ответ). Ловушка для ботов: заполненное скрытое поле website."""
    if _s(body.get("website"), 10):
        return 200, {"ok": True, "updated": False}
    answers = clean_answers(body.get("answers"))
    name = answers.get("contact_name") if isinstance(answers.get("contact_name"), str) else ""
    phone = answers.get("contact_phone") if isinstance(answers.get("contact_phone"), str) else ""
    email = answers.get("contact_email") if isinstance(answers.get("contact_email"), str) else ""
    tg = answers.get("contact_tg") if isinstance(answers.get("contact_tg"), str) else ""
    if not name:
        return 400, {"error": "Укажите ваше имя", "field": "contact_name"}
    if not (phone or email or tg):
        return 400, {"error": "Оставьте телефон, почту или Telegram для связи", "field": "contact_phone"}
    now = int(time.time())
    rec = get_json(st, data, _ans_key(b["slug"]), {})
    rec["submits"] = rec.get("submits", 0) + 1
    rec.setdefault("submitted_at", now)
    rec["updated_at"] = now
    rec["answers"] = answers
    rec["sections"] = clean_labels(body.get("sections"))
    rec["contact"] = {"name": name, "phone": phone, "email": email, "tg": tg}
    rec.setdefault("history", []).append({"at": now, "filled": filled_count(answers)})
    rec["history"] = rec["history"][-30:]
    put_json(st, data, _ans_key(b["slug"]), rec)
    return 200, {"ok": True, "updated": rec["submits"] > 1, "at": now}


# ---------------- файлы ----------------
def _sniff(raw):
    if raw[:3] == b"\xff\xd8\xff":
        return "jpg"
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    head = raw[:600].lstrip()
    if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in raw[:2000]):
        return "svg"
    return None


def upload(st, data, b, body):
    raw = body.get("data") or ""
    if not isinstance(raw, str):
        return 400, {"error": "Не получилось прочитать файл"}
    if raw.startswith("data:"):
        raw = raw.partition(",")[2]
    if len(raw) > MAX_FILE * 4 // 3 + 16:
        return 400, {"error": "Файл больше 8 МБ"}
    try:
        blob = base64.b64decode(re.sub(r"\s+", "", raw), validate=True)
    except ValueError:
        return 400, {"error": "Не получилось прочитать файл"}
    if len(blob) > MAX_FILE:
        return 400, {"error": "Файл больше 8 МБ"}
    kind = _sniff(blob)
    if not kind:
        return 400, {"error": "Подойдут JPG, PNG, WebP или SVG"}
    if len(st.list(data, f"briefs/files/{b['slug']}/")) >= MAX_FILES_PER_BRIEF:
        return 400, {"error": "Загружено слишком много файлов. Пришлите ссылку на папку с материалами."}
    fid = secrets.token_hex(8)
    name = _s(body.get("name"), 120)
    if kind == "svg":
        st.put(data, f"briefs/files/{b['slug']}/{fid}.svg", blob, "image/svg+xml")
        return 200, {"id": fid, "name": name, "kind": "svg"}
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 60_000_000
    try:
        im = Image.open(io.BytesIO(blob))
        im = ImageOps.exif_transpose(im)
        im.load()
    except Exception:
        return 400, {"error": "Это не похоже на картинку, подойдут JPG, PNG или WebP"}
    if im.width < 40 or im.height < 40:
        return 400, {"error": "Картинка слишком маленькая"}
    alpha = im.mode in ("RGBA", "LA") or "transparency" in im.info
    im = im.convert("RGBA" if alpha else "RGB")
    if im.width > 2000:
        im = im.resize((2000, round(im.height * 2000 / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=84, method=5)
    st.put(data, f"briefs/files/{b['slug']}/{fid}.webp", buf.getvalue(), "image/webp")
    return 200, {"id": fid, "name": name, "kind": "image", "w": im.width, "h": im.height}


def get_file(st, data, slug, fid):
    if not SLUG_RE.match(slug or "") or not FILE_RE.match(fid or ""):
        return None
    for ext, ctype in (("webp", "image/webp"), ("svg", "image/svg+xml")):
        try:
            return st.get(data, f"briefs/files/{slug}/{fid}.{ext}"), ctype
        except NotFound:
            continue
    return None
