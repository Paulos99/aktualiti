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
            "created": b.get("created"), "custom": bool(b.get("custom")), "status": status_of(rec), "submits": rec.get("submits", 0),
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


# ---------------- брифы, созданные из кабинета ----------------
# briefs/configs/<slug>.json   конфиг страницы брифа (aktuality-brief/1) вместе с настройками конструктора
# Страница brief/<slug>/index.html кладётся в бакет сайта при создании, поэтому бриф открывается сразу, без выкладки.
CONFIGS = "briefs/configs/"
STATIC_PAGE = """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="robots" content="noindex, nofollow">
<title>Бриф — Актуалити</title>
<meta name="theme-color" content="#2b2526">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="preload" href="/assets/fonts/Montserrat.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/assets/fonts/Onest.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/brief/brief.css?v=6">
</head>
<body>
<div id="app"><p class="boot">Загружаем бриф…</p></div>
<noscript><p>Для заполнения брифа включите JavaScript в&nbsp;браузере.</p></noscript>
<script src="/brief/brief.js?v=6"></script>
</body>
</html>
"""
TRANSLIT = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
                    ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t",
                     "u", "f", "h", "c", "ch", "sh", "sch", "", "y", "", "e", "yu", "ya"]))
TYPES = {"landing": "Лендинг", "site": "Сайт", "redo": "Доработка"}
FIELD_TYPES = {"text", "textarea", "chips", "list", "groups", "blocks", "files"}
MAX_CONFIG = 150 * 1024


def slugify(name):
    out = "".join(TRANSLIT.get(ch, ch) for ch in (name or "").lower().replace("\u00a0", " "))
    out = re.sub(r"[^a-z0-9]+", "-", out).strip("-")
    out = re.sub(r"^(ooo|oao|zao|ao|ip|td)-", "", out)
    return (out[:32].strip("-") or "brief")


def _cfg_key(slug):
    return f"{CONFIGS}{slug}.json"


def get_config(st, data, slug):
    if not SLUG_RE.match(slug or ""):
        return None
    return get_json(st, data, _cfg_key(slug))


def public_config(cfg):
    """Конфиг для страницы брифа: без служебных настроек конструктора."""
    return {k: v for k, v in (cfg or {}).items() if k != "builder"}


def _clean_field(f):
    if not isinstance(f, dict) or f.get("type") not in FIELD_TYPES:
        return None
    fid = str(f.get("id") or "")
    if not re.match(r"^[a-z0-9_]{1,40}$", fid):
        return None
    out = {"id": fid, "type": f["type"], "label": _s(f.get("label"), 200)}
    if not out["label"]:
        return None
    for k, n in (("hint", 600), ("placeholder", 200), ("add", 60), ("accept", 20), ("autocomplete", 20),
                 ("inputmode", 20), ("required_one", 20)):
        if isinstance(f.get(k), str) and f[k].strip():
            out[k] = _s(f[k], n)
    for k in ("multi", "required"):
        if f.get(k) is True:
            out[k] = True
    if isinstance(f.get("max"), int):
        out["max"] = max(1, min(f["max"], 30))
    if isinstance(f.get("options"), list):
        out["options"] = [_s(o, 120) for o in f["options"][:40] if isinstance(o, str) and _s(o, 120)]
    if isinstance(f.get("photo_options"), list):
        out["photo_options"] = [_s(o, 60) for o in f["photo_options"][:10] if isinstance(o, str)]
    p = f.get("prefill")
    if isinstance(p, str) and p.strip():
        out["prefill"] = _s(p, 3000)
    elif isinstance(p, list) and p:
        lst = []
        for it in p[:40]:
            if isinstance(it, str) and _s(it, 500):
                lst.append(_s(it, 500))
            elif isinstance(it, dict):
                d = {}
                for kk in ("name", "desc"):
                    if isinstance(it.get(kk), str):
                        d[kk] = _s(it[kk], 500)
                if "on" in it:
                    d["on"] = bool(it["on"])
                if d.get("name"):
                    lst.append(d)
        if lst:
            out["prefill"] = lst
    if "prefill" in out and f.get("prefill_note") is True:
        out["prefill_note"] = True
    return out


def clean_config(raw):
    """Проверяет конфиг из конструктора. Возвращает (конфиг, ошибка)."""
    if not isinstance(raw, dict):
        return None, "Не получилось прочитать бриф"
    if len(json.dumps(raw, ensure_ascii=False)) > MAX_CONFIG:
        return None, "Бриф получился слишком большим"
    company = _s(raw.get("company"), 120)
    if not company:
        return None, "Укажите название компании"
    sections = []
    ids = set()
    for s in (raw.get("sections") or [])[:30]:
        if not isinstance(s, dict):
            continue
        sid = str(s.get("id") or "")
        if not re.match(r"^[a-z0-9_]{1,40}$", sid):
            continue
        fields = []
        for f in (s.get("fields") or [])[:40]:
            cf = _clean_field(f)
            if cf and cf["id"] not in ids:
                ids.add(cf["id"])
                fields.append(cf)
        if not fields:
            continue
        sec = {"id": sid, "title": _s(s.get("title"), 200) or "Раздел", "fields": fields}
        if isinstance(s.get("lead"), str) and s["lead"].strip():
            sec["lead"] = _s(s["lead"], 600)
        sections.append(sec)
    if not sections:
        return None, "Оставьте хотя бы один раздел с вопросами"
    if not any(f["id"] == "contact_name" for s in sections for f in s["fields"]):
        return None, "В брифе должен остаться вопрос «Ваше имя» в разделе «Проект и связь»: без него ответ не отправится"
    cfg = {"format": "aktuality-brief/1", "company": company, "project": _s(raw.get("project"), 80),
           "title": _s(raw.get("title"), 120) or "Бриф", "intro": _s(raw.get("intro"), 1500), "sections": sections}
    if isinstance(raw.get("source_note"), str) and raw["source_note"].strip():
        cfg["source_note"] = _s(raw["source_note"], 600)
    b = raw.get("builder") if isinstance(raw.get("builder"), dict) else {}
    cfg["builder"] = {"site": _s(b.get("site"), 200), "contact_name": _s(b.get("contact_name"), 120),
                      "contact": _s(b.get("contact"), 200), "kind": b.get("kind") if b.get("kind") in TYPES else "landing",
                      "state": b.get("state") if isinstance(b.get("state"), dict) else {}}
    if len(json.dumps(cfg["builder"]["state"], ensure_ascii=False)) > 80 * 1024:
        cfg["builder"]["state"] = {}
    return cfg, None


def _publish_config(st, site_bucket, slug, cfg):
    raw = json.dumps(public_config(cfg), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    st.put(site_bucket, f"brief/{slug}/config.json", raw, "application/json; charset=utf-8", "no-cache")


def create_custom(st, data, site_bucket, raw):
    cfg, err = clean_config(raw)
    if err:
        return 400, {"error": err}
    reg = registry(st, data)
    taken = {b["slug"] for b in reg["briefs"]}
    base = slugify(cfg["company"])
    for _ in range(20):
        slug = f"{base}-{secrets.token_hex(3)}"
        if slug not in taken:
            break
    cfg["slug"] = slug
    put_json(st, data, _cfg_key(slug), cfg)
    st.put(site_bucket, f"brief/{slug}/index.html", STATIC_PAGE.encode("utf-8"), "text/html; charset=utf-8", "no-cache")
    _publish_config(st, site_bucket, slug, cfg)
    b = {"slug": slug, "company": cfg["company"], "page": f"/brief/{slug}/", "project": cfg["project"],
         "created": int(time.time()), "custom": True}
    reg["briefs"].append(b)
    put_json(st, data, REGISTRY, reg)
    return 200, {"brief": summary(b, None)}


def update_custom(st, data, b, raw, site_bucket=None):
    if not b.get("custom"):
        return 400, {"error": "Этот бриф сделан вручную, его можно править только в исходниках сайта"}
    cfg, err = clean_config(raw)
    if err:
        return 400, {"error": err}
    cfg["slug"] = b["slug"]
    put_json(st, data, _cfg_key(b["slug"]), cfg)
    if site_bucket:
        _publish_config(st, site_bucket, b["slug"], cfg)
    reg = registry(st, data)
    for r in reg["briefs"]:
        if r["slug"] == b["slug"]:
            r.update({"company": cfg["company"], "project": cfg["project"]})
            b = r
    put_json(st, data, REGISTRY, reg)
    return 200, {"brief": summary(b, get_json(st, data, _ans_key(b["slug"])))}


def delete_custom(st, data, site_bucket, b):
    if not b.get("custom"):
        return 400, {"error": "Этот бриф сделан вручную, из кабинета его удалить нельзя"}
    reg = registry(st, data)
    reg["briefs"] = [r for r in reg["briefs"] if r["slug"] != b["slug"]]
    put_json(st, data, REGISTRY, reg)
    st.delete(data, _cfg_key(b["slug"]))
    delete_answers(st, data, b["slug"])
    st.delete(site_bucket, f"brief/{b['slug']}/index.html")
    try:
        st.delete(site_bucket, f"brief/{b['slug']}/config.json")
    except NotFound:
        pass
    return 200, {"ok": True}
