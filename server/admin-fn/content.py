"""Статьи: очистка HTML, слаг, время чтения, проверка блоков."""
import html
import re
from html.parser import HTMLParser

TR = dict(zip("абвгдеёзийклмнопрстуфхцы", ["a", "b", "v", "g", "d", "e", "e", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u", "f", "h", "ts", "y"]))
TR.update({"ж": "zh", "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ь": "", "э": "e", "ю": "yu", "я": "ya"})

SHORT = ("в", "во", "и", "а", "с", "со", "к", "ко", "о", "об", "у", "на", "по", "не", "ни", "из", "за", "от", "до", "для", "но", "да", "же", "ли", "бы", "или", "что", "как", "это", "то", "мы", "вы", "он", "я", "их", "при", "без", "под", "над")
_SHORT_RE = re.compile(r"(^|(?<=[\s(«„\"—-]))(" + "|".join(SHORT) + r") (?=\S)", re.IGNORECASE)


def nbsp(text):
    """Привязывает короткие слова к следующему неразрывным пробелом и тире к предыдущему."""
    text = _SHORT_RE.sub(lambda m: m.group(1) + m.group(2) + "\u00a0", text)
    text = _SHORT_RE.sub(lambda m: m.group(1) + m.group(2) + "\u00a0", text)
    return text.replace(" — ", "\u00a0— ")


def slugify(title):
    s = "".join(TR.get(ch, ch) for ch in (title or "").lower())
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    s = re.sub(r"-{2,}", "-", s)[:70].strip("-")
    return s or "statya"


class _Clean(HTMLParser):
    ALLOWED = {"b": "strong", "strong": "strong", "i": "em", "em": "em", "a": "a", "br": "br"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.stack = [], []

    def handle_starttag(self, tag, attrs):
        t = self.ALLOWED.get(tag)
        if t == "br":
            self.out.append("<br>")
        elif t == "a":
            href = (dict(attrs).get("href") or "").strip()
            if re.match(r"^(https?://|mailto:|tel:|/|#)", href) and '"' not in href:
                ext = href.startswith("http") and "aktuality.ru" not in href.split("/")[2]
                rel = ' target="_blank" rel="noopener"' if ext else ""
                self.out.append(f'<a href="{html.escape(href, quote=True)}"{rel}>')
                self.stack.append("a")
            else:
                self.stack.append(None)
        elif t:
            self.out.append(f"<{t}>")
            self.stack.append(t)
        else:
            self.stack.append(None)

    def handle_startendtag(self, tag, attrs):
        if tag == "br":
            self.out.append("<br>")

    def handle_endtag(self, tag):
        if tag == "br":
            return
        while self.stack:
            t = self.stack.pop()
            if t:
                self.out.append(f"</{t}>")
            if t is None or t == self.ALLOWED.get(tag):
                break

    def handle_data(self, data):
        self.out.append(html.escape(nbsp(data), quote=False))

    def result(self):
        while self.stack:
            t = self.stack.pop()
            if t:
                self.out.append(f"</{t}>")
        s = "".join(self.out)
        s = re.sub(r"(<br>\s*)+$", "", s.strip())
        return s


def clean_inline(s, limit=20000):
    p = _Clean()
    p.feed((s or "")[:limit])
    p.close()
    return p.result()


def plain(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


IMG_RE = re.compile(r"^/blog/img/[a-z0-9/_-]+\.webp$")


def clean_img(d):
    if not isinstance(d, dict) or not IMG_RE.match(d.get("src") or ""):
        return None
    out = {"src": d["src"], "w": int(d.get("w") or 0), "h": int(d.get("h") or 0)}
    if d.get("sm") and IMG_RE.match(d["sm"]):
        out["sm"] = d["sm"]
    if d.get("alt"):
        out["alt"] = plain(d["alt"])[:300]
    return out


def clean_blocks(blocks):
    out = []
    for b in (blocks or [])[:400]:
        if not isinstance(b, dict):
            continue
        t = b.get("type")
        if t == "p":
            h = clean_inline(b.get("html"))
            if plain(h):
                out.append({"type": "p", "html": h})
        elif t in ("h2", "h3"):
            txt = plain(b.get("text") or b.get("html"))[:200]
            if txt:
                out.append({"type": t, "text": txt})
        elif t == "quote":
            h = clean_inline(b.get("html"), 4000)
            if plain(h):
                out.append({"type": "quote", "html": h, "cite": plain(b.get("cite"))[:200]})
        elif t in ("ul", "ol"):
            items = [clean_inline(i, 4000) for i in (b.get("items") or [])[:100]]
            items = [i for i in items if plain(i)]
            if items:
                out.append({"type": t, "items": items})
        elif t == "img":
            img = clean_img(b)
            if img:
                img["caption"] = plain(b.get("caption"))[:300]
                img["alt"] = plain(b.get("alt"))[:300] or img["caption"]
                img["type"] = "img"
                out.append(img)
        elif t == "hr":
            out.append({"type": "hr"})
        elif t == "table":
            rows = [[clean_inline(c, 2000) for c in r[:6]] for r in (b.get("rows") or [])[:60] if isinstance(r, list)]
            rows = [r for r in rows if any(plain(c) for c in r)]
            head = [clean_inline(c, 500) for c in (b.get("head") or [])[:6]]
            if rows:
                out.append({"type": "table", "head": head if any(plain(c) for c in head) else [], "rows": rows,
                            "caption": plain(b.get("caption"))[:300]})
        elif t == "faq":
            items = []
            for it in (b.get("items") or [])[:30]:
                if isinstance(it, dict):
                    q, a = plain(it.get("q"))[:300], clean_inline(it.get("a"), 4000)
                    if q and plain(a):
                        items.append({"q": q, "a": a})
            if items:
                out.append({"type": "faq", "title": plain(b.get("title"))[:200] or "Частые вопросы", "items": items})
        elif t == "cta":
            title = plain(b.get("title"))[:160]
            url = (b.get("url") or "").strip()
            if not re.match(r"^(https?://|/|#)", url) or '"' in url or "<" in url:
                url = "/#order"
            if title:
                out.append({"type": "cta", "title": title, "text": plain(b.get("text"))[:400],
                            "button": plain(b.get("button"))[:40] or "Обсудить сайт", "url": url})
    return out


def reading_minutes(art):
    words = len(plain(art.get("title", "") + " " + art.get("lead", "")).split())
    for b in art.get("blocks", []):
        if b["type"] in ("p", "quote"):
            words += len(plain(b["html"]).split())
        elif b["type"] in ("h2", "h3"):
            words += len(b["text"].split())
        elif b["type"] in ("ul", "ol"):
            words += sum(len(plain(i).split()) for i in b["items"])
        elif b["type"] == "img":
            words += 12  # взгляд на фото
        elif b["type"] == "table":
            words += sum(len(plain(c).split()) for r in b["rows"] for c in r)
        elif b["type"] == "faq":
            words += sum(len(plain(i["q"] + " " + i["a"]).split()) for i in b["items"])
        elif b["type"] == "cta":
            words += len(plain(b["title"] + " " + b.get("text", "")).split())
    return max(1, round(words / 180))


def _clean_url(u):
    u = (u or "").strip()[:400]
    return u if re.match(r"^https?://[^\s\"<>]+$", u) else ""


def _clean_text_block(s, limit=30000):
    return str(s or "").replace("\r\n", "\n").replace("\r", "\n").strip()[:limit]


def clean_commercial(d):
    if not isinstance(d, dict) or not d.get("enabled"):
        return {
            "enabled": False,
            "offer_title": "",
            "offer_text": "",
            "price_range": "",
            "timeline": "",
            "reviews": [],
            "cta_title": "",
            "cta_button": "",
        }
    reviews = []
    for r in (d.get("reviews") or [])[:6]:
        if isinstance(r, dict):
            txt = plain(r.get("text"))[:600]
            if txt:
                reviews.append({
                    "author": plain(r.get("author"))[:120],
                    "role": plain(r.get("role"))[:140],
                    "text": txt,
                })
    return {
        "enabled": True,
        "offer_title": plain(d.get("offer_title"))[:180],
        "offer_text": plain(d.get("offer_text"))[:500],
        "price_range": plain(d.get("price_range"))[:120],
        "timeline": plain(d.get("timeline"))[:120],
        "reviews": reviews,
        "cta_title": plain(d.get("cta_title"))[:160],
        "cta_button": plain(d.get("cta_button"))[:60],
    }


def clean_distributions(d):
    d = d if isinstance(d, dict) else {}
    vc = d.get("vc") if isinstance(d.get("vc"), dict) else {}
    dz = d.get("dzen") if isinstance(d.get("dzen"), dict) else {}
    vk = d.get("vk") if isinstance(d.get("vk"), dict) else {}
    tg = d.get("tg") if isinstance(d.get("tg"), dict) else {}
    return {
        "vc": {
            "title": plain(vc.get("title"))[:200],
            "body": _clean_text_block(vc.get("body"), 30000),
            "published_url": _clean_url(vc.get("published_url")),
            "published_at": plain(vc.get("published_at"))[:40],
        },
        "dzen": {
            "title": plain(dz.get("title"))[:200],
            "body": _clean_text_block(dz.get("body"), 30000),
            "in_rss": bool(dz.get("in_rss")),
            "published_url": _clean_url(dz.get("published_url")),
            "published_at": plain(dz.get("published_at"))[:40],
        },
        "vk": {
            "text": _clean_text_block(vk.get("text"), 4000),
            "published_url": _clean_url(vk.get("published_url")),
            "published_at": plain(vk.get("published_at"))[:40],
        },
        "tg": {
            "text": _clean_text_block(tg.get("text"), 4000),
            "published_url": _clean_url(tg.get("published_url")),
            "published_at": plain(tg.get("published_at"))[:40],
        },
    }


ALLOWED_WIDGETS = ("", "demo_price", "calc_sofa", "case_eslavia", "case_multiframe")


def clean_widget(w):
    if not isinstance(w, dict):
        return {"type": ""}
    wt = str(w.get("type") or "").strip()
    if wt not in ALLOWED_WIDGETS:
        wt = ""
    return {"type": wt, "title": plain(w.get("title"))[:140]}
