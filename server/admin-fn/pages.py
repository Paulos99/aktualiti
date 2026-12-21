"""Безопасное чтение и редактирование текстов и цен статических HTML-страниц сайта через черновики."""
import hashlib
import html
import re
import secrets
import time
from html.parser import HTMLParser

from store import NotFound, get_json, put_json

SKIP_TAGS = {"script", "style", "svg", "noscript", "template"}
SECTION_TAGS = {"section", "header", "footer", "main", "article"}
FORBIDDEN_PREFIXES = ("admin/", "blog/", "brief/", "assets/")
PRICE_RE = re.compile(
    r"(?:₽|\bруб\.?|\bтыс\.?|\bцен[аыуео]\b|\bстоимост|\bот\s+\d[\d\s\u00a0]*\d|\b\d[\d\s\u00a0]{2,}\s*(?:₽|руб|р\b))",
    re.IGNORECASE,
)


class PageError(Exception):
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status = status
        self.msg = msg


def normalize_page_key(page):
    """Нормализует путь или URL страницы в S3-ключ статического HTML-файла."""
    raw = str(page or "").strip()
    if not raw:
        return "index.html"
    raw = re.sub(r"^https?://[^/]+", "", raw)
    raw = raw.split("#", 1)[0].split("?", 1)[0].strip()
    raw = raw.lstrip("/")
    if not raw:
        raw = "index.html"
    elif raw.endswith("/"):
        raw = raw + "index.html"
    elif not raw.endswith(".html"):
        if "." not in raw.rsplit("/", 1)[-1]:
            raw = raw + "/index.html"
    if ".." in raw or "\\" in raw or any(ord(c) < 32 for c in raw):
        raise PageError(400, "Недопустимый путь страницы")
    if not raw.endswith(".html"):
        raise PageError(400, "Редактировать можно только HTML-страницы сайта")
    for pref in FORBIDDEN_PREFIXES:
        if raw.startswith(pref):
            raise PageError(400, f"Раздел {pref} редактируется своими инструментами, а не редактором статических страниц")
    return raw


def _line_offsets(text):
    offs = [0]
    i = 0
    while True:
        j = text.find("\n", i)
        if j < 0:
            break
        offs.append(j + 1)
        i = j + 1
    return offs


class _BlockParser(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=False)
        self.text = text
        self.offs = _line_offsets(text)
        self.skip_depth = 0
        self.tag_stack = []
        self.section_stack = []
        self.blocks = []
        self._seq = 0

    def _pos(self):
        line, col = self.getpos()
        return self.offs[line - 1] + col

    def _current_section(self):
        return self.section_stack[-1][1] if self.section_stack else ""

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if t in SKIP_TAGS:
            self.skip_depth += 1
        self.tag_stack.append(t)
        if t in SECTION_TAGS and attr_map.get("id"):
            self.section_stack.append((len(self.tag_stack), "#" + attr_map["id"]))
        if t == "meta" and attr_map.get("name", "").lower() == "description":
            raw_tag = self.get_starttag_text() or ""
            pos = self._pos()
            m = re.search(r'(content\s*=\s*)(["\x27])(.*?)(\2)', raw_tag, re.IGNORECASE | re.DOTALL)
            if m:
                val_start = pos + m.start(3)
                val_end = pos + m.end(3)
                decoded = html.unescape(m.group(3))
                self.blocks.append({
                    "id": "meta:description",
                    "kind": "attr",
                    "quote": m.group(2),
                    "tag": "meta[description]",
                    "section": "head",
                    "start": val_start,
                    "end": val_end,
                    "lead_ws": "",
                    "trail_ws": "",
                    "raw": m.group(3),
                    "text": decoded,
                    "has_price": bool(PRICE_RE.search(decoded)),
                })

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        t = tag.lower()
        if t in SKIP_TAGS and self.skip_depth > 0:
            self.skip_depth -= 1
        while self.tag_stack:
            popped = self.tag_stack.pop()
            if self.section_stack and self.section_stack[-1][0] > len(self.tag_stack):
                self.section_stack.pop()
            if popped == t:
                break

    def handle_data(self, data):
        if self.skip_depth > 0 or not data:
            return
        start = self._pos()
        end = start + len(data)
        if self.text[start:end] != data:
            return
        stripped = data.strip()
        if not stripped:
            return
        # Пропускаем одиночные служебные знаки пунктуации
        if len(stripped) < 2 and not stripped.isalnum():
            return
        lead_len = len(data) - len(data.lstrip())
        trail_len = len(data) - len(data.rstrip())
        inner_start = start + lead_len
        inner_end = end - trail_len
        raw_inner = data[lead_len:len(data) - trail_len if trail_len else len(data)]
        decoded = html.unescape(raw_inner)
        self._seq += 1
        tag = self.tag_stack[-1] if self.tag_stack else "text"
        self.blocks.append({
            "id": f"t{self._seq}",
            "kind": "text",
            "tag": tag,
            "section": self._current_section() or ("head" if tag == "title" else ""),
            "start": inner_start,
            "end": inner_end,
            "lead_ws": data[:lead_len],
            "trail_ws": data[len(data) - trail_len:] if trail_len else "",
            "raw": raw_inner,
            "text": decoded,
            "has_price": bool(PRICE_RE.search(decoded)),
        })


def extract_blocks(html_text):
    parser = _BlockParser(html_text)
    parser.feed(html_text)
    parser.close()
    return parser.blocks


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _tag_signature(html_text):
    return {t: len(re.findall(rf"<{t}\b", html_text, re.IGNORECASE))
            for t in ("section", "header", "footer", "script", "style")}


def read_page(st, site_bucket, page, only_prices=False, query="", section="", limit=200):
    key = normalize_page_key(page)
    try:
        raw = st.get(site_bucket, key).decode("utf-8")
    except NotFound:
        raise PageError(404, f"Страница {key} не найдена на сайте")
    blocks = extract_blocks(raw)
    title = next((b["text"] for b in blocks if b["tag"] == "title"), "")
    desc = next((b["text"] for b in blocks if b["id"] == "meta:description"), "")
    sections = []
    for b in blocks:
        s = b["section"]
        if s and s.startswith("#") and s not in sections:
            sections.append(s)

    q = str(query or "").strip().lower()
    sec = str(section or "").strip()
    if sec and not sec.startswith("#") and sec != "head":
        sec = "#" + sec

    filtered = []
    for b in blocks:
        if only_prices and not b["has_price"]:
            continue
        if sec and b["section"] != sec:
            continue
        if q and q not in b["text"].lower():
            continue
        filtered.append({
            "id": b["id"],
            "tag": b["tag"],
            "section": b["section"],
            "text": b["text"],
            "has_price": b["has_price"],
        })
    limit = max(1, min(int(limit or 200), 400))
    return {
        "page": key,
        "url": "https://aktuality.ru/" + ("" if key == "index.html" else key.removesuffix("index.html")),
        "sha256": sha256_text(raw),
        "title": title,
        "meta_description": desc,
        "sections": sections,
        "total_blocks": len(blocks),
        "matched_blocks": len(filtered),
        "truncated": len(filtered) > limit,
        "blocks": filtered[:limit],
    }


def _escape_for_block(block, text):
    if block["kind"] == "attr":
        esc = html.escape(text, quote=True)
        if block.get("quote") == "'":
            esc = esc.replace("'", "&#x27;")
        return esc
    return html.escape(text, quote=False)


def apply_edits(html_text, edits):
    """Применяет список правок к текстовым блокам HTML, не затрагивая разметку."""
    if not isinstance(edits, list) or not edits:
        raise PageError(400, "Передайте список edits с хотя бы одной правкой")
    if len(edits) > 100:
        raise PageError(400, "За один раз можно внести не больше 100 правок")
    blocks = extract_blocks(html_text)
    by_id = {b["id"]: b for b in blocks}
    new_texts = {}
    changes = []

    for i, e in enumerate(edits):
        if not isinstance(e, dict):
            raise PageError(400, f"Правка #{i + 1} должна быть объектом")
        bid = str(e.get("id") or "").strip()
        has_text = "text" in e and e.get("text") is not None
        has_find = "find" in e and e.get("find") is not None

        if bid:
            b = by_id.get(bid)
            if not b:
                raise PageError(404, f"Блок {bid} не найден на странице. Сначала вызовите read_site_page.")
            cur = new_texts.get(bid, b["text"])
            if has_text:
                nxt = str(e["text"])
            elif has_find:
                find = str(e["find"])
                repl = str(e.get("replace") if e.get("replace") is not None else "")
                if not find or find not in cur:
                    raise PageError(400, f"В блоке {bid} не найден фрагмент «{find[:60]}»")
                nxt = cur.replace(find, repl, 1)
            else:
                raise PageError(400, f"В правке #{i + 1} для блока {bid} укажите text или find + replace")
        else:
            if not has_find:
                raise PageError(400, f"В правке #{i + 1} укажите id блока или пару find + replace")
            find = str(e["find"])
            repl = str(e.get("replace") if e.get("replace") is not None else "")
            if not find:
                raise PageError(400, f"В правке #{i + 1} пустой find")
            hits = [b for b in blocks if find in new_texts.get(b["id"], b["text"])]
            if not hits:
                raise PageError(400, f"Текст «{find[:80]}» не найден на странице")
            if len(hits) > 1:
                ids = ", ".join(h["id"] for h in hits[:8])
                raise PageError(400, f"Текст «{find[:60]}» найден в нескольких блоках ({ids}). Уточните id блока.")
            b = hits[0]
            bid = b["id"]
            cur = new_texts.get(bid, b["text"])
            if cur.count(find) > 1:
                raise PageError(400, f"Текст «{find[:60]}» встречается в блоке {bid} несколько раз. Передайте полный text для {bid}.")
            nxt = cur.replace(find, repl, 1)

        if len(nxt) > 4000:
            raise PageError(400, f"Новый текст для блока {bid} длиннее 4000 знаков")
        if b["id"] in ("meta:description",) or b["tag"] == "title":
            if not nxt.strip():
                raise PageError(400, f"Блок {bid} нельзя оставлять пустым")
        if nxt == cur:
            continue
        new_texts[bid] = nxt
        changes.append({
            "id": bid,
            "tag": b["tag"],
            "section": b["section"],
            "before": cur,
            "after": nxt,
        })

    if not changes:
        raise PageError(400, "Ни один текст не изменился")

    # Применяем замены с конца файла к началу, чтобы не сдвигать смещения
    replacements = sorted(
        [(by_id[bid]["start"], by_id[bid]["end"], _escape_for_block(by_id[bid], txt))
         for bid, txt in new_texts.items()],
        key=lambda x: x[0],
        reverse=True,
    )
    out = html_text
    for start, end, esc in replacements:
        out = out[:start] + esc + out[end:]

    if _tag_signature(out) != _tag_signature(html_text):
        raise PageError(500, "Проверка целостности HTML не прошла: структура тегов изменилась")
    return out, changes


def _dkey(did):
    return f"page-drafts/{did}.json"


def _draft_brief(d, full=False):
    out = {
        "id": d["id"],
        "page": d["page"],
        "status": d.get("status") or "draft",
        "changes_count": len(d.get("changes") or []),
        "note": d.get("note") or "",
        "author": (d.get("author") or {}).get("name"),
        "created": d.get("created"),
        "updated": d.get("updated"),
    }
    if d.get("published_at"):
        out["published_at"] = d["published_at"]
    if d.get("backup_key"):
        out["backup_key"] = d["backup_key"]
    if full:
        out["changes"] = d.get("changes") or []
    return out


def create_draft(st, data, site_bucket, page, edits, me, note=""):
    key = normalize_page_key(page)
    try:
        raw = st.get(site_bucket, key).decode("utf-8")
    except NotFound:
        raise PageError(404, f"Страница {key} не найдена на сайте")
    _, changes = apply_edits(raw, edits)
    now = int(time.time())
    did = secrets.token_hex(6)
    rec = {
        "id": did,
        "page": key,
        "base_sha256": sha256_text(raw),
        "edits": edits,
        "changes": changes,
        "note": str(note or "").strip()[:300],
        "status": "draft",
        "author": me,
        "created": now,
        "updated": now,
    }
    put_json(st, data, _dkey(did), rec)
    return _draft_brief(rec, full=True)


def list_drafts(st, data, page=None, status="all"):
    want_page = normalize_page_key(page) if page else None
    out = []
    for k in st.list(data, "page-drafts/"):
        if not k.endswith(".json"):
            continue
        rec = get_json(st, data, k)
        if not rec:
            continue
        if want_page and rec.get("page") != want_page:
            continue
        if status and status != "all" and rec.get("status") != status:
            continue
        out.append(rec)
    out.sort(key=lambda r: r.get("updated", 0), reverse=True)
    return [_draft_brief(r) for r in out[:100]]


def get_draft(st, data, draft_id):
    did = str(draft_id or "").strip()
    rec = get_json(st, data, _dkey(did)) if re.match(r"^[a-f0-9]{12}$", did) else None
    if not rec:
        raise PageError(404, "Черновик правок страницы не найден. Список отдаёт list_page_drafts.")
    return rec


def publish_draft(st, data, site_bucket, draft_id, me):
    rec = get_draft(st, data, draft_id)
    if rec.get("status") == "published":
        raise PageError(409, "Этот черновик уже опубликован на сайте")
    key = rec["page"]
    try:
        raw = st.get(site_bucket, key).decode("utf-8")
    except NotFound:
        raise PageError(404, f"Страница {key} не найдена на сайте")
    if sha256_text(raw) != rec.get("base_sha256"):
        raise PageError(409, "Страница на сайте изменилась после создания черновика. Перечитайте её через read_site_page и создайте новый черновик.")
    updated_html, changes = apply_edits(raw, rec.get("edits") or [])
    now = int(time.time())
    safe_page = key.replace("/", "__")
    backup_key = f"page-backups/{safe_page}/{now}-{rec['id']}.html"
    st.put(data, backup_key, raw.encode("utf-8"), "text/html; charset=utf-8", "no-cache")
    st.put(site_bucket, key, updated_html.encode("utf-8"), "text/html; charset=utf-8", "no-cache")
    rec["status"] = "published"
    rec["published_at"] = now
    rec["published_by"] = me
    rec["updated"] = now
    rec["backup_key"] = backup_key
    rec["changes"] = changes
    put_json(st, data, _dkey(rec["id"]), rec)
    return _draft_brief(rec, full=True)


def delete_draft(st, data, draft_id):
    rec = get_draft(st, data, draft_id)
    st.delete(data, _dkey(rec["id"]))
    return {"ok": True, "id": rec["id"], "page": rec["page"]}
