"""Статья в JSON (формат aktuality-article/1): проверка, перевод во внутренний вид кабинета и обратно."""
import html
import re
from concurrent.futures import ThreadPoolExecutor

import content
import images

FORMAT = "aktuality-article/1"
SITE = "https://aktuality.ru"
BLOCKS = {"p": "абзац", "h2": "подзаголовок H2", "h3": "подзаголовок H3", "ul": "список", "ol": "нумерованный список",
          "quote": "цитата", "table": "таблица", "image": "картинка", "faq": "вопросы и ответы", "cta": "призыв", "hr": "разделитель"}
LINK_RE = re.compile(r"\[([^\]\n]+)\]\(([^)\s]+)\)")
URL_OK = re.compile(r"^(https?://[^\s\"<>]+|/[^\s\"<>]*|#[\w-]+|mailto:[^\s\"<>]+|tel:\+?[\d\s()-]+)$")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _zn(n):
    m, x = n % 100, n % 10
    w = "знаков" if 10 < m < 20 else "знак" if x == 1 else "знака" if 1 < x < 5 else "знаков"
    return f"{n} {w}"


class ArticleErrors(Exception):
    def __init__(self, errors, warnings=()):
        super().__init__("article errors")
        self.errors, self.warnings = list(errors), list(warnings)


# ---------- проверка ----------
class _P:
    def __init__(self):
        self.errors, self.warnings = [], []

    def err(self, path, msg):
        self.errors.append({"path": path, "message": msg})

    def warn(self, path, msg):
        self.warnings.append({"path": path, "message": msg})


def _str(p, d, key, path, need=True, maxlen=None, what="текст"):
    v = d.get(key)
    if v is None or (isinstance(v, str) and not v.strip()):
        if need:
            p.err(path, f"нужно заполнить: {what}")
        return ""
    if not isinstance(v, str):
        p.err(path, "здесь должна быть строка в кавычках")
        return ""
    if maxlen and len(v) > maxlen:
        p.err(path, f"слишком длинно: {_zn(len(v))}, можно до {maxlen}")
    return v


def _links(p, text, path):
    for m in LINK_RE.finditer(text or ""):
        if not URL_OK.match(m.group(2)):
            p.err(path, f"ссылка «{m.group(2)[:60]}» не подходит: нужна https://… или путь вида /blog/…")


def _image(p, d, path, kind):
    if not isinstance(d, dict):
        p.err(path, "картинка задаётся объектом: {\"url\": \"…\", \"alt\": \"…\"}")
        return
    has_url, has_data = bool((d.get("url") or "").strip()), bool((d.get("data") or "").strip())
    if has_url == has_data:
        p.err(path, "укажите что-то одно: url (ссылка на картинку) или data (картинка в base64)")
    if has_url and not (images.OWN_RE.match(d["url"].strip()) or re.match(r"^https?://", d["url"].strip())):
        p.err(path + ".url", "ссылка на картинку должна начинаться с https://")
    if has_data and not re.match(r"^(data:image/(jpeg|jpg|png|webp);base64,)?[A-Za-z0-9+/=\s]+$", d["data"][:200]):
        p.err(path + ".data", "картинка в base64 должна быть JPG, PNG или WebP: data:image/jpeg;base64,…")
    _str(p, d, "alt", path + ".alt", True, 300, "alt, короткое описание картинки для поисковиков и незрячих")
    if kind == "body":
        _str(p, d, "caption", path + ".caption", False, 300)


def validate(doc):
    """Техническая проверка формата. Возвращает (errors, warnings, stats); warnings всегда пустой, оставлен для совместимости."""
    p = _P()
    if not isinstance(doc, dict):
        p.err("$", "файл должен быть JSON-объектом в фигурных скобках { … }")
        return p.errors, p.warnings, {}
    if doc.get("format") != FORMAT:
        p.err("format", f"укажите \"format\": \"{FORMAT}\"")
    title = _str(p, doc, "title", "title", True, 200, "заголовок статьи (H1)")
    slug = doc.get("slug")
    if slug not in (None, ""):
        if not isinstance(slug, str) or not SLUG_RE.match(slug) or len(slug) > 70:
            p.err("slug", "адрес: только латиница, цифры и дефис, до 70 знаков, например kak-vybrat-sait")
    seo = doc.get("seo")
    if seo is not None:
        if not isinstance(seo, dict):
            p.err("seo", "seo задаётся объектом: {\"title\": \"…\", \"description\": \"…\"}")
        else:
            _str(p, seo, "title", "seo.title", False, 120)
            _str(p, seo, "description", "seo.description", False, 300)
    lead_key = "lead" if "lead" in doc else "excerpt"
    _str(p, doc, lead_key, lead_key, True, 600, "лид, пара предложений о чём статья")
    if doc.get("cover") is not None:
        _image(p, doc["cover"], "cover", "cover")
    tags = doc.get("tags")
    if tags is not None:
        if not isinstance(tags, list) or not all(isinstance(t, str) and 0 < len(t.strip()) <= 40 for t in tags):
            p.err("tags", "теги: список строк до 40 знаков, например [\"сайт для кафе\", \"SEO\"]")
        elif len(tags) > 10:
            p.err("tags", "тегов можно до 10")
    body = doc.get("body")
    stats = {"chars": 0, "blocks": 0, "images": 0, "h2": 0, "faq": 0, "internal_links": 0, "external_links": 0}
    if not isinstance(body, list) or not body:
        p.err("body", "нужен body: список блоков статьи [ {\"type\": \"p\", \"text\": \"…\"}, … ]")
        body = []
    if len(body) > 400:
        p.err("body", "слишком много блоков, можно до 400")
    texts = []
    for i, b in enumerate(body[:400]):
        path = f"body[{i}]"
        if not isinstance(b, dict):
            p.err(path, "блок должен быть объектом { \"type\": … }")
            continue
        t = b.get("type")
        if t not in BLOCKS:
            p.err(path + ".type", f"неизвестный тип «{t}». Можно: " + ", ".join(BLOCKS))
            continue
        name = BLOCKS[t]
        stats["blocks"] += 1
        if t == "p":
            s = _str(p, b, "text", path + ".text", True, 20000, name)
            _links(p, s, path + ".text")
            texts.append(s)
        elif t in ("h2", "h3"):
            s = _str(p, b, "text", path + ".text", True, 200, name)
            texts.append(s)
            stats["h2"] += t == "h2"
        elif t in ("ul", "ol"):
            items = b.get("items")
            if not isinstance(items, list) or not items:
                p.err(path + ".items", "нужен список пунктов: [\"первый\", \"второй\"]")
                continue
            for j, it in enumerate(items[:100]):
                if not isinstance(it, str) or not it.strip():
                    p.err(f"{path}.items[{j}]", "пункт списка должен быть непустой строкой")
                else:
                    _links(p, it, f"{path}.items[{j}]")
                    texts.append(it)
        elif t == "quote":
            s = _str(p, b, "text", path + ".text", True, 4000, "текст цитаты")
            _str(p, b, "cite", path + ".cite", False, 200)
            texts.append(s)
        elif t == "table":
            head, rows = b.get("head"), b.get("rows")
            if head is not None and (not isinstance(head, list) or not all(isinstance(c, str) for c in head)):
                p.err(path + ".head", "шапка таблицы: список строк [\"Колонка 1\", \"Колонка 2\"]")
            if not isinstance(rows, list) or not rows or not all(isinstance(r, list) and r and all(isinstance(c, str) for c in r) for r in rows):
                p.err(path + ".rows", "строки таблицы: список списков строк [[\"а\", \"б\"], [\"в\", \"г\"]]")
            else:
                if len(rows) > 60:
                    p.err(path + ".rows", "строк можно до 60")
                cols = {len(r) for r in rows} | ({len(head)} if isinstance(head, list) and head else set())
                if len(cols) > 1:
                    p.err(path + ".rows", "во всех строках и в шапке должно быть одинаковое число ячеек")
                if max(cols) > 6:
                    p.err(path + ".rows", "колонок можно до 6")
                texts += [c for r in rows for c in r]
            _str(p, b, "caption", path + ".caption", False, 300)
        elif t == "image":
            _image(p, b, path, "body")
            stats["images"] += 1
        elif t == "faq":
            _str(p, b, "title", path + ".title", False, 200)
            items = b.get("items")
            if not isinstance(items, list) or not items:
                p.err(path + ".items", "нужен список вопросов: [{\"q\": \"Вопрос?\", \"a\": \"Ответ.\"}]")
                continue
            for j, it in enumerate(items[:30]):
                ip = f"{path}.items[{j}]"
                if not isinstance(it, dict):
                    p.err(ip, "вопрос задаётся объектом {\"q\": \"…\", \"a\": \"…\"}")
                    continue
                q = _str(p, it, "q", ip + ".q", True, 300, "вопрос")
                a = _str(p, it, "a", ip + ".a", True, 4000, "ответ")
                _links(p, a, ip + ".a")
                texts += [q, a]
                stats["faq"] += 1
        elif t == "cta":
            _str(p, b, "title", path + ".title", True, 160, "заголовок призыва")
            _str(p, b, "text", path + ".text", False, 400)
            _str(p, b, "button", path + ".button", False, 40)
            u = b.get("url")
            if u not in (None, "") and (not isinstance(u, str) or not URL_OK.match(u)):
                p.err(path + ".url", "ссылка кнопки: https://… или путь вида /#order")
    full = "\n".join(texts)
    plain_text = LINK_RE.sub(r"\1", full).replace("**", "")
    stats["chars"] = len(plain_text)
    for m in LINK_RE.finditer(full):
        u = m.group(2)
        if u.startswith("/") or re.match(r"^https?://(www\.)?aktuality\.ru", u):
            stats["internal_links"] += 1
        elif u.startswith("http"):
            stats["external_links"] += 1
    return p.errors, p.warnings, stats


# ---------- текст: markdown-строка -> безопасный HTML ----------
def md_inline(s):
    s = html.escape(s or "", quote=True)
    parts, last = [], 0
    for m in LINK_RE.finditer(s):
        parts.append(_fmt(s[last:m.start()]))
        parts.append(f'<a href="{m.group(2)}">{_fmt(m.group(1))}</a>')
        last = m.end()
    parts.append(_fmt(s[last:]))
    return content.clean_inline("".join(parts))


def _fmt(s):
    s = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![*\w])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![*\w])", r"<em>\1</em>", s)
    return s.replace("\n", "<br>")


def html_to_md(h):
    h = h or ""
    h = re.sub(r'<a [^>]*href="([^"]*)"[^>]*>(.*?)</a>', lambda m: f"[{m.group(2)}]({html.unescape(m.group(1))})", h, flags=re.S)
    h = re.sub(r"</?strong>", "**", h)
    h = re.sub(r"</?em>", "*", h)
    h = re.sub(r"<br\s*/?>", "\n", h)
    h = re.sub(r"<[^>]+>", "", h)
    return html.unescape(h).replace("\u00a0", " ")


def _pl(s):
    return (s or "").replace("\u00a0", " ")


# ---------- JSON -> внутренний вид ----------
def image_specs(doc):
    """[(путь, spec, kind)] всех картинок статьи по порядку."""
    out = []
    if isinstance(doc.get("cover"), dict):
        out.append(("cover", doc["cover"], "cover"))
    for i, b in enumerate(doc.get("body") or []):
        if isinstance(b, dict) and b.get("type") == "image":
            out.append((f"body[{i}]", b, "body"))
    return out


def resolve_images(st, doc, preview=False):
    """Скачивает и кладёт картинки в бакет. Возвращает {путь: img}. При ошибках убирает уже загруженное."""
    specs = image_specs(doc)
    if preview:
        res = {}
        for path, spec, _ in specs:
            src = (spec.get("url") or "").strip() or spec.get("data") or ""
            m = images.OWN_RE.match(src)
            if not src.startswith("data:") and spec.get("data"):
                src = "data:image/jpeg;base64," + spec["data"]
            res[path] = {"src": m.group(1) if m else src}
        return res
    done, errs, fresh = {}, [], []

    def one(item):
        path, spec, kind = item
        path += ".url" if (spec.get("url") or "").strip() else ".data"
        try:
            img, new = images.resolve(st, spec, kind)
            return path, img, new, None
        except images.ImgError as e:
            return path, None, False, str(e)
        except Exception:
            return path, None, False, "не получилось обработать картинку"

    with ThreadPoolExecutor(4) as ex:
        for path, img, new, err in ex.map(one, specs):
            if err:
                errs.append({"path": path, "message": err})
            else:
                done[path.rsplit(".", 1)[0]] = img
                if new:
                    fresh.append(img)
    if errs:
        for img in fresh:
            images.drop(st, img)
        raise ArticleErrors(errs)
    return done


def to_internal(doc, imgs):
    """Поля статьи кабинета из JSON. imgs: {путь: {src, sm?, w, h}}."""
    seo = doc.get("seo") or {}
    art = {"title": content.plain(doc.get("title"))[:200],
           "lead": content.plain(doc.get("lead") or doc.get("excerpt"))[:600],
           "seo_title": content.plain(seo.get("title"))[:120],
           "seo_desc": content.plain(seo.get("description"))[:300],
           "tags": [content.plain(t)[:40] for t in (doc.get("tags") or []) if content.plain(t)][:10],
           "cover": None, "blocks": []}
    if "cover" in imgs:
        art["cover"] = dict(imgs["cover"], alt=content.plain(doc["cover"].get("alt"))[:300])
    for i, b in enumerate(doc.get("body") or []):
        t = b.get("type")
        if t == "p":
            art["blocks"].append({"type": "p", "html": md_inline(b.get("text"))})
        elif t in ("h2", "h3"):
            art["blocks"].append({"type": t, "text": content.plain(b.get("text"))[:200]})
        elif t in ("ul", "ol"):
            art["blocks"].append({"type": t, "items": [md_inline(x) for x in b.get("items") or []]})
        elif t == "quote":
            art["blocks"].append({"type": "quote", "html": md_inline(b.get("text")), "cite": content.plain(b.get("cite"))[:200]})
        elif t == "table":
            art["blocks"].append({"type": "table", "head": [md_inline(c) for c in b.get("head") or []],
                                  "rows": [[md_inline(c) for c in r] for r in b.get("rows") or []],
                                  "caption": content.plain(b.get("caption"))[:300]})
        elif t == "image":
            img = imgs.get(f"body[{i}]")
            if img:
                art["blocks"].append(dict(img, type="img", alt=content.plain(b.get("alt"))[:300],
                                          caption=content.plain(b.get("caption"))[:300]))
        elif t == "faq":
            art["blocks"].append({"type": "faq", "title": content.plain(b.get("title"))[:200] or "Частые вопросы",
                                  "items": [{"q": content.plain(x.get("q"))[:300], "a": md_inline(x.get("a"))}
                                            for x in b.get("items") or []]})
        elif t == "cta":
            art["blocks"].append({"type": "cta", "title": content.plain(b.get("title"))[:160],
                                  "text": content.plain(b.get("text"))[:400],
                                  "button": content.plain(b.get("button"))[:40] or "Обсудить сайт",
                                  "url": (b.get("url") or "/#order").strip()})
        elif t == "hr":
            art["blocks"].append({"type": "hr"})
    if "commercial" in doc:
        art["commercial"] = content.clean_commercial(doc.get("commercial"))
    if "distributions" in doc:
        art["distributions"] = content.clean_distributions(doc.get("distributions"))
    return art


# ---------- внутренний вид -> JSON ----------
def _abs(src):
    return SITE + src if src and src.startswith("/") else src


def from_internal(art):
    doc = {"format": FORMAT, "title": _pl(art.get("title")), "slug": art.get("slug") or "",
           "seo": {"title": _pl(art.get("seo_title")), "description": _pl(art.get("seo_desc"))},
           "lead": _pl(art.get("lead"))}
    c = art.get("cover")
    if c:
        doc["cover"] = {"url": _abs(c["src"]), "alt": _pl(c.get("alt")) or _pl(art.get("title"))}
    if art.get("tags"):
        doc["tags"] = art["tags"]
    body = []
    for b in art.get("blocks") or []:
        t = b.get("type")
        if t == "p":
            body.append({"type": "p", "text": html_to_md(b["html"])})
        elif t in ("h2", "h3"):
            body.append({"type": t, "text": _pl(b["text"])})
        elif t in ("ul", "ol"):
            body.append({"type": t, "items": [html_to_md(x) for x in b["items"]]})
        elif t == "quote":
            q = {"type": "quote", "text": html_to_md(b["html"])}
            if b.get("cite"):
                q["cite"] = _pl(b["cite"])
            body.append(q)
        elif t == "table":
            tb = {"type": "table", "rows": [[html_to_md(c) for c in r] for r in b["rows"]]}
            if b.get("head"):
                tb["head"] = [html_to_md(c) for c in b["head"]]
            if b.get("caption"):
                tb["caption"] = _pl(b["caption"])
            body.append(tb)
        elif t == "img":
            im = {"type": "image", "url": _abs(b["src"]), "alt": _pl(b.get("alt") or b.get("caption"))}
            if b.get("caption"):
                im["caption"] = _pl(b["caption"])
            body.append(im)
        elif t == "faq":
            body.append({"type": "faq", "title": _pl(b.get("title")),
                         "items": [{"q": _pl(x["q"]), "a": html_to_md(x["a"])} for x in b["items"]]})
        elif t == "cta":
            body.append({k: _pl(b.get(k)) if k != "type" else "cta" for k in ("type", "title", "text", "button", "url")})
        elif t == "hr":
            body.append({"type": "hr"})
    doc["body"] = body
    if art.get("commercial"):
        doc["commercial"] = art["commercial"]
    if art.get("distributions"):
        doc["distributions"] = art["distributions"]
    return doc
