"""HTML блога: страница статьи, лента /blog/, карта сайта блога."""
import html
import json
from datetime import datetime, timedelta, timezone

from content import nbsp, plain

SITE = "https://aktuality.ru"
MSK = timezone(timedelta(hours=3))
CSS_V = "5"
AUTHOR_NAME = "Студия Актуалити"
BLOG_API = "https://d5d1betb4qraln5a5q1e.g3ab4gln.apigw.yandexcloud.net"
EYE_SVG = '<svg class="v-eye" viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M1.8 10s3.1-5.5 8.2-5.5S18.2 10 18.2 10s-3.1 5.5-8.2 5.5S1.8 10 1.8 10Z"/><circle cx="10" cy="10" r="2.4"/></svg>'

VIEWS_ARTICLE_JS = f"""<script>
(function(){{
  var el=document.querySelector('.a-views[data-views-slug]');
  if(!el)return;
  var slug=el.getAttribute('data-views-slug');
  if(!slug)return;
  var api=(location.hostname==='localhost'||location.hostname==='127.0.0.1')?'/api':'{BLOG_API}';
  var own=false;try{{own=!!(localStorage.getItem('akt_s')||localStorage.getItem('akt_own'));}}catch(e){{}}
  var key='akt_v_'+slug,seen=false;try{{seen=!!sessionStorage.getItem(key);}}catch(e){{}}
  function show(n){{
    if(typeof n!=='number'||!isFinite(n)||n<0)return;
    var b=el.querySelector('.a-views-n');
    if(b)b.textContent=Math.floor(n).toLocaleString('ru-RU');
    el.hidden=false;
  }}
  var req=(!own&&!seen)
    ?fetch(api+'/blog/view',{{method:'POST',headers:{{'Content-Type':'application/json','X-Akt':'1'}},body:JSON.stringify({{slug:slug}})}})
      .then(function(r){{if(!r.ok)throw 0;return r.json();}})
      .then(function(d){{try{{sessionStorage.setItem(key,'1');}}catch(e){{}}show(d&&d.views);}})
    :fetch(api+'/blog/views?slug='+encodeURIComponent(slug))
      .then(function(r){{if(!r.ok)throw 0;return r.json();}})
      .then(function(d){{show(d&&d.views);}});
  req.catch(function(){{}});
}})();
</script>"""

VIEWS_INDEX_JS = f"""<script>
(function(){{
  var els=document.querySelectorAll('.c-views[data-views-slug]');
  if(!els.length)return;
  var slugs=[],map={{}};
  for(var i=0;i<els.length;i++){{var s=els[i].getAttribute('data-views-slug');if(s&&!map[s]){{slugs.push(s);map[s]=[];}}if(s)map[s].push(els[i]);}}
  if(!slugs.length)return;
  var api=(location.hostname==='localhost'||location.hostname==='127.0.0.1')?'/api':'{BLOG_API}';
  fetch(api+'/blog/views?slugs='+encodeURIComponent(slugs.join(',')))
    .then(function(r){{if(!r.ok)throw 0;return r.json();}})
    .then(function(d){{
      var vs=(d&&d.views)||{{}};
      for(var k in map){{
        var n=vs[k];
        if(typeof n==='number'&&n>0){{
          for(var j=0;j<map[k].length;j++){{
            var b=map[k][j].querySelector('.c-views-n');
            if(b)b.textContent=Math.floor(n).toLocaleString('ru-RU');
            map[k][j].hidden=false;
          }}
        }}
      }}
    }}).catch(function(){{}});
}})();
</script>"""
MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
          "сентября", "октября", "ноября", "декабря"]

METRIKA = """<script>
/* Свои заходы не считаем: если в браузере есть вход в кабинет или отметка о нём, Метрика не загружается. */
(function(){var own=false;try{own=!!(localStorage.getItem("akt_s")||localStorage.getItem("akt_own"));}catch(e){}
if(own)return;
(function(m,e,t,r,i,k,a){m[i]=m[i]||function(){(m[i].a=m[i].a||[]).push(arguments)};
m[i].l=1*new Date();
for (var j = 0; j < document.scripts.length; j++) {if (document.scripts[j].src === r) { return; }}
k=e.createElement(t),a=e.getElementsByTagName(t)[0],k.async=1,k.src=r,a.parentNode.insertBefore(k,a)})
(window, document, "script", "https://mc.yandex.ru/metrika/tag.js", "ym");
ym(115071024, "init", {clickmap:true, trackLinks:true, accurateTrackBounce:true, webvisor:true});
})();
</script>
<noscript><div><img src="https://mc.yandex.ru/watch/115071024" style="position:absolute; left:-9999px;" alt=""></div></noscript>"""

LOGO = '<svg viewBox="0 0 257 224" aria-hidden="true"><g transform="translate(-127 -146)"><path fill="currentColor" d="M234 146H278L384 370H351L330 321H308L255 209L179 370H127Z"/><path fill="#f06151" d="M215 321H329L351 370H190Z"/></g></svg>'

HEADER = f"""<header class="bh">
  <a class="bh-logo" href="/" aria-label="Актуалити, на главную">{LOGO}АКТУАЛИТИ</a>
  <nav class="bh-nav" aria-label="Разделы"><a href="/blog/">Блог</a><a href="/#contacts">Контакты</a><a class="bh-btn" href="/#lead">Обсудить проект</a></nav>
</header>
<div class="bh-fly" aria-label="Меню">
  <a class="bh-fly-logo" href="/" aria-label="Актуалити, на главную">{LOGO}</a>
  <a class="bh-btn bh-fly-cta" href="/#lead">Обсудить проект</a>
  <button type="button" class="bh-burger" aria-label="Меню" aria-expanded="false"><span></span><span></span></button>
  <nav class="bh-menu" aria-label="Разделы"><a href="/#cabinet">Кабинет</a><a href="/#niches">Ниши и модули</a><a href="/#how">Как работаем</a><a href="/#faq">Вопросы</a><a href="/#contacts">Контакты</a><a href="/blog/">Блог</a><a class="bh-btn" href="/#lead">Обсудить проект</a></nav>
</div>
<script>(function(){{var f=document.querySelector('.bh-fly'),b=f&&f.querySelector('.bh-burger');if(!f)return;function c(){{f.classList.remove('open');b.setAttribute('aria-expanded','false')}}
function u(){{var on=scrollY>140;f.classList.toggle('on',on);if(!on)c()}}addEventListener('scroll',u,{{passive:true}});u();
b.addEventListener('click',function(e){{e.stopPropagation();var o=f.classList.toggle('open');b.setAttribute('aria-expanded',o?'true':'false')}});
document.addEventListener('click',function(e){{if(!f.contains(e.target))c()}})}})();</script>"""

FOOTER = f"""<footer class="bf">
  <a class="bh-logo" href="/">{LOGO}АКТУАЛИТИ</a>
  <span>Создание сайтов с&nbsp;кабинетом администратора для малого бизнеса</span>
  <nav aria-label="Документы"><a href="/privacy/">Политика обработки персональных данных</a><a href="/consent/">Согласие на&nbsp;обработку персональных данных</a><a href="/cookies/">Политика cookie</a></nav>
  <span>© 2026 Актуалити</span>
  <p class="bf-req">ИП&nbsp;Тонкова Алина Сергеевна · ИНН&nbsp;370228988944 · ОГРНИП&nbsp;326370000064096 · г.&nbsp;Иваново, Шереметевский просп., 1, офис&nbsp;2</p>
</footer>"""

CTA = """<section class="b-cta">
  <h2>Сайт, который вы обновляете сами</h2>
  <p>Делаем сайты с&nbsp;кабинетом администратора: цены, товары, фото и&nbsp;статьи меняете без программиста.</p>
  <a class="b-btn" href="/#order">Обсудить сайт</a>
</section>"""


def _ld(o):
    return json.dumps(o, ensure_ascii=False).replace("</", "<\\/")


def e(s):
    return html.escape(s or "", quote=True)


_SHY = {"многостраничный": "много\u00adстраничный", "Многостраничный": "Много\u00adстраничный"}

def shy(s):
    for k, v in _SHY.items():
        s = s.replace(k, v)
    return s

def t(s):
    return html.escape(nbsp(s or ""), quote=False)


def ru_date(ts):
    d = datetime.fromtimestamp(ts, MSK)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def iso(ts):
    return datetime.fromtimestamp(ts, MSK).isoformat(timespec="seconds")


def minutes_word(n):
    if n % 10 == 1 and n % 100 != 11:
        return "минута"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return "минуты"
    return "минут"


def head(title, desc, url, image=None, og_type="website", extra=""):
    img = f'<meta property="og:image" content="{e(image)}">\n<meta name="twitter:image" content="{e(image)}">' if image else ""
    card = "summary_large_image" if image else "summary"
    return f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(url)}">
<meta property="og:type" content="{og_type}">
<meta property="og:locale" content="ru_RU">
<meta property="og:site_name" content="Актуалити">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(url)}">
{img}
<meta name="twitter:card" content="{card}">
<meta name="theme-color" content="#2b2526">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="preload" href="/assets/fonts/Montserrat.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/assets/fonts/Onest.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/blog.css?v={CSS_V}">
<link rel="stylesheet" href="/assets/legal.css?v=3">
{extra}
{METRIKA}
</head>"""


def img_tag(img, alt, cls="", sizes="100vw", eager=False):
    src = img["src"]
    srcset = f' srcset="{e(img["sm"])} 800w, {e(src)} {img.get("w") or 1600}w" sizes="{sizes}"' if img.get("sm") else ""
    load = 'fetchpriority="high"' if eager else 'loading="lazy" decoding="async"'
    wh = f' width="{img["w"]}" height="{img["h"]}"' if img.get("w") and img.get("h") else ""
    c = f' class="{cls}"' if cls else ""
    return f'<img{c} src="{e(src)}"{srcset}{wh} alt="{e(alt)}" {load}>'


def render_blocks(blocks):
    out = []
    for b in blocks:
        k = b["type"]
        if k == "p":
            out.append(f"<p>{b['html']}</p>")
        elif k in ("h2", "h3"):
            out.append(f"<{k}>{t(b['text'])}</{k}>")
        elif k == "quote":
            cite = f"<cite>{t(b['cite'])}</cite>" if b.get("cite") else ""
            out.append(f"<blockquote><p>{b['html']}</p>{cite}</blockquote>")
        elif k in ("ul", "ol"):
            items = "".join(f"<li>{i}</li>" for i in b["items"])
            out.append(f"<{k}>{items}</{k}>")
        elif k == "img":
            cap = f"<figcaption>{t(b['caption'])}</figcaption>" if b.get("caption") else ""
            out.append(f'<figure class="b-fig">{img_tag(b, b.get("alt") or b.get("caption") or "", sizes="(min-width:1000px) 960px, 100vw")}{cap}</figure>')
        elif k == "hr":
            out.append('<hr>')
        elif k == "table":
            th = "<thead><tr>" + "".join(f"<th>{c}</th>" for c in b["head"]) + "</tr></thead>" if b.get("head") else ""
            tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in b["rows"])
            cap = f"<figcaption>{t(b['caption'])}</figcaption>" if b.get("caption") else ""
            out.append(f'<figure class="a-table"><div class="a-table-in"><table>{th}<tbody>{tr}</tbody></table></div>{cap}</figure>')
        elif k == "faq":
            qa = "".join(f'<div class="a-faq-q"><h3>{t(i["q"])}</h3><p>{i["a"]}</p></div>' for i in b["items"])
            out.append(f'<section class="a-faq"><h2>{t(b.get("title") or "Частые вопросы")}</h2>{qa}</section>')
        elif k == "cta":
            txt = f'<p>{t(b["text"])}</p>' if b.get("text") else ""
            out.append(f'<aside class="a-cta"><p class="a-cta-t">{t(b["title"])}</p>{txt}'
                       f'<a class="b-btn" href="{e(b.get("url") or "/#order")}">{t(b.get("button") or "Обсудить сайт")}</a></aside>')
    return "\n".join(out)


READ_JS = """<script>(function(){var end=document.getElementById('read-end');if(!end||!('IntersectionObserver' in window))return;var slug=end.getAttribute('data-slug'),t0=Date.now(),done=false;
new IntersectionObserver(function(es,o){es.forEach(function(x){if(x.isIntersecting&&!done&&Date.now()-t0>15000){done=true;o.disconnect();if(window.ym){ym(115071024,'params',{blog_read:slug});ym(115071024,'reachGoal','blog_read');}}});},{threshold:0}).observe(end);
setTimeout(function(){var r=end.getBoundingClientRect();if(r.top<innerHeight&&!done&&window.ym){done=true;ym(115071024,'params',{blog_read:slug});ym(115071024,'reachGoal','blog_read');}},16000);})();</script>"""


def render_article(art, more=(), preview=False):
    slug = art["slug"]
    url = f"{SITE}/blog/{slug}/"
    title = art.get("seo_title") or art["title"]
    desc = art.get("seo_desc") or plain(art.get("lead"))[:200] or art["title"]
    cover = art.get("cover")
    img_abs = SITE + cover["src"] if cover else None
    pub = art.get("published_at") or art.get("updated") or art.get("created")
    ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": art["title"][:110],
        "description": desc,
        "datePublished": iso(pub),
        "dateModified": iso(art.get("updated") or pub),
        "author": {"@type": "Organization", "name": AUTHOR_NAME, "url": SITE + "/"},
        "publisher": {"@type": "Organization", "name": "Актуалити", "url": SITE + "/",
                      "logo": {"@type": "ImageObject", "url": SITE + "/icon-512.png"}},
        "mainEntityOfPage": url,
        "inLanguage": "ru",
    }
    if img_abs:
        ld["image"] = [img_abs]
    if art.get("tags"):
        ld["keywords"] = ", ".join(art["tags"])
    faq = [i for b in art.get("blocks", []) if b["type"] == "faq" for i in b["items"]]
    crumbs = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Актуалити", "item": SITE + "/"},
        {"@type": "ListItem", "position": 2, "name": "Блог", "item": SITE + "/blog/"},
        {"@type": "ListItem", "position": 3, "name": art["title"], "item": url}]}
    extra = (f'<meta property="article:published_time" content="{iso(pub)}">\n'
             f'<meta property="article:author" content="{e(AUTHOR_NAME)}">\n'
             f'<script type="application/ld+json">{_ld(ld)}</script>\n'
             f'<script type="application/ld+json">{_ld(crumbs)}</script>')
    for tag in art.get("tags") or []:
        extra += f'\n<meta property="article:tag" content="{e(tag)}">'
    if faq:
        fq = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": i["q"], "acceptedAnswer": {"@type": "Answer", "text": plain(i["a"])}} for i in faq]}
        extra += f'\n<script type="application/ld+json">{_ld(fq)}</script>'
    if preview:
        extra += '\n<meta name="robots" content="noindex">'
    mins = art.get("reading_min", 1)
    cover_html = f'<figure class="a-cover">{img_tag(cover, cover.get("alt") or art["title"], sizes="(min-width:1240px) 1200px, 100vw", eager=True)}</figure>' if cover else ""
    lead = f'<p class="a-lead">{t(art["lead"])}</p>' if art.get("lead") else ""
    more_html = ""
    if more:
        cards = "".join(card(m, "m") for m in more[:2])
        more_html = f'<section class="a-more"><h2>Ещё в&nbsp;блоге</h2><div class="a-more-list">{cards}</div></section>'
    page_title = f"{title} — блог Актуалити"
    body = f"""{head(page_title, desc, url, img_abs, "article", extra)}
<body class="b-article">
{HEADER}
<main>
<article class="a">
  <header class="a-head">
    <a class="a-back" href="/blog/">Блог</a>
    <h1>{t(art["title"])}</h1>
    {lead}
    <p class="a-meta"><span>{e(AUTHOR_NAME)}</span><span><time datetime="{iso(pub)}">{ru_date(pub)}</time></span><span>{mins}&nbsp;{minutes_word(mins)} чтения</span><span class="a-views" data-views-slug="{e(slug)}" aria-label="Просмотры" hidden>{EYE_SVG}<b class="a-views-n"></b></span></p>
  </header>
  {cover_html}
  <div class="a-body">
{render_blocks(art.get("blocks", []))}
  </div>
  <div id="read-end" data-slug="{e(slug)}"></div>
</article>
{CTA}
{more_html}
</main>
{FOOTER}
{"" if preview else READ_JS}
{"" if preview else VIEWS_ARTICLE_JS}
<script src="/assets/legal.js?v=3" defer></script>
</body>
</html>"""
    return body


def card(a, kind="c"):
    pub = a.get("published_at") or a.get("updated")
    cover = a.get("cover")
    sizes = "(min-width:1100px) 760px, 100vw" if kind == "f" else "(min-width:900px) 560px, 100vw"
    pic = f'<div class="c-pic">{img_tag(cover, "", sizes=sizes, eager=(kind == "f"))}</div>' if cover else '<div class="c-pic c-pic-empty"></div>'
    lead = f'<p>{t(a.get("lead"))}</p>' if a.get("lead") and kind != "m" else ""
    mins = a.get("reading_min", 1)
    return f"""<a class="card card-{kind}" href="/blog/{e(a['slug'])}/">{pic}<div class="c-txt"><h3>{t(shy(a['title']))}</h3>{lead}<span class="c-meta">{ru_date(pub)} · {mins}&nbsp;{minutes_word(mins)} <span class="c-views" data-views-slug="{e(a['slug'])}" aria-label="Просмотры" hidden>· {EYE_SVG}<b class="c-views-n"></b></span></span></div></a>"""


def render_index(arts):
    url = SITE + "/blog/"
    desc = "Статьи Актуалити о сайтах для малого бизнеса: как держать цены, услуги и фото актуальными, собирать заявки и приводить клиентов из поиска."
    if arts:
        first, rest = arts[0], arts[1:]
        feed = card(first, "f") + (f'<div class="b-grid">{"".join(card(a) for a in rest)}</div>' if rest else "")
        main = f'<section class="b-feed">{feed}</section>'
    else:
        main = """<section class="b-empty">
  <p class="b-empty-big">Первые статьи уже пишем</p>
  <p>Расскажем, как сайт помогает продавать, когда цены, меню и&nbsp;услуги на&nbsp;нём всегда свежие. А&nbsp;пока можно посмотреть, как устроен наш кабинет.</p>
  <a class="b-btn" href="/#cabinet">Посмотреть кабинет</a>
</section>"""
    ld = {"@context": "https://schema.org", "@type": "Blog", "name": "Блог Актуалити", "url": url,
          "publisher": {"@type": "Organization", "name": "Актуалити", "url": SITE + "/"}}
    extra = f'<script type="application/ld+json">{_ld(ld)}</script>'
    return f"""{head("Блог Актуалити: сайты для малого бизнеса", desc, url, SITE + "/og-v3.png", "website", extra)}
<body class="b-index">
{HEADER}
<main>
<section class="b-hero">
  <h1>Блог</h1>
  <p>Пишем о&nbsp;сайтах, которые бизнес обновляет сам: цены, услуги, заявки и&nbsp;поиск.</p>
</section>
{main}
{CTA if arts else ""}
</main>
{FOOTER}
{VIEWS_INDEX_JS if arts else ""}
<script src="/assets/legal.js?v=3" defer></script>
</body>
</html>"""


def render_sitemap(arts):
    rows = [f"  <url><loc>{SITE}/blog/</loc><lastmod>{datetime.now(MSK).date().isoformat()}</lastmod></url>"]
    for a in arts:
        lm = datetime.fromtimestamp(a.get("updated") or a.get("published_at"), MSK).date().isoformat()
        rows.append(f"  <url><loc>{SITE}/blog/{e(a['slug'])}/</loc><lastmod>{lm}</lastmod></url>")
    return '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(rows) + "\n</urlset>\n"
