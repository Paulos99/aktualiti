import re
"""HTML блога: страница статьи, лента /blog/, карта сайта блога."""
import html
import json
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

from content import nbsp, plain

SITE = "https://aktuality.ru"
MSK = timezone(timedelta(hours=3))
CSS_V = "8"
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
</footer>"""

CTA = """<section class="b-cta">
  <h2>Сайт, который вы обновляете сами</h2>
  <p>Делаем сайты с&nbsp;кабинетом администратора: цены, товары, фото и&nbsp;статьи меняете без программиста.</p>
  <a class="b-btn" href="/#order">Обсудить сайт</a>
</section>"""


def _ld(o):
    return json.dumps(o, ensure_ascii=False).replace("</", "<\/")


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




BLOG_LEAD_JS = r"""<script>(function(){
var f=document.getElementById('blog-lead');if(!f)return;
var MID=115071024,EP='https://aktuality-bot.pavel-antsibor.workers.dev/lead';
function goal(n,p){if(typeof window.ym==='function'){try{p?window.ym(MID,'reachGoal',n,p):window.ym(MID,'reachGoal',n);}catch(e){}}}
var started=false;
f.addEventListener('focusin',function(){if(!started){started=true;goal('lead_start');}});
var q=new URLSearchParams(location.search);
['utm_source','utm_medium','utm_campaign','utm_content','utm_term'].forEach(function(k){var v=q.get(k);if(v&&f.elements[k])f.elements[k].value=v;});
function parseContact(raw){
  var s=String(raw||'').trim();if(!s)return {ok:false};
  var tg=s.replace(/^https?://(t\.me|telegram\.me)//i,'@').replace(/^(t\.me|telegram\.me)//i,'@');
  if(tg.charAt(0)==='@'){return /^@[a-zA-Z][a-zA-Z0-9_]{4,31}$/.test(tg)?{ok:true,type:'telegram',value:tg}:{ok:false};}
  if(/[a-zA-Zа-яА-ЯёЁ@]/.test(s))return {ok:false};
  var d=s.replace(/\D/g,'');
  return (d.length>=10&&d.length<=15)?{ok:true,type:'phone',value:s}:{ok:false};
}
var ph=f.elements.phone,ag=f.elements.agree,cer=document.getElementById('bl-contact-err'),aer=document.getElementById('bl-agree-err'),fer=document.getElementById('bl-form-err'),okb=document.getElementById('bl-ok'),btn=f.querySelector('button[type=submit]'),bt=btn?btn.textContent:'';
if(ph)ph.addEventListener('input',function(){ph.classList.remove('bad');if(cer)cer.hidden=true;});
if(ag)ag.addEventListener('change',function(){if(aer)aer.hidden=true;});
var sending=false;
f.addEventListener('submit',function(e){
  e.preventDefault();if(sending)return;
  if(fer)fer.hidden=true;
  var ct=parseContact(ph&&ph.value);
  if(!ct.ok){if(ph){ph.classList.add('bad');ph.focus();}if(cer)cer.hidden=false;goal('lead_error',{reason:'contact'});return;}
  if(ag&&!ag.checked){ag.focus();if(aer)aer.hidden=false;goal('lead_error',{reason:'agree'});return;}
  sending=true;if(btn){btn.disabled=true;btn.textContent='Отправляем…';}
  var payload={name:(f.elements.name&&f.elements.name.value||'').trim(),phone:ct.value,note:(f.elements.note&&f.elements.note.value||'').trim(),source:'blog:'+(f.getAttribute('data-slug')||''),page:location.href};
  ['utm_source','utm_medium','utm_campaign','utm_content','utm_term'].forEach(function(k){if(f.elements[k]&&f.elements[k].value)payload[k]=f.elements[k].value;});
  fetch(EP,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})
    .then(function(r){if(!r.ok)throw new Error('http');return r.json().catch(function(){return {};});})
    .then(function(){goal('form_submit');f.hidden=true;if(okb)okb.hidden=false;})
    .catch(function(){goal('lead_error',{reason:'network'});if(fer)fer.hidden=false;})
    .finally(function(){sending=false;if(btn){btn.disabled=false;btn.textContent=bt;}});
});
})();</script>"""


def render_commercial(art):
    c = art.get("commercial") or {}
    if not c.get("enabled"):
        return ""
    slug = art.get("slug") or ""
    offer_title = c.get("offer_title") or "Обсудим ваш сайт и соберём план запуска"
    offer_text = c.get("offer_text") or "Покажем живой кабинет под вашу нишу, разберём структуру и назовём точную смету до старта работ."
    price = (c.get("price_range") or "").strip()
    timeline = (c.get("timeline") or "").strip()
    facts = ""
    if price or timeline:
        items = []
        if price:
            items.append(f'<div class="bc-fact"><span>Ориентир по бюджету</span><strong>{t(price)}</strong></div>')
        if timeline:
            items.append(f'<div class="bc-fact"><span>Срок запуска</span><strong>{t(timeline)}</strong></div>')
        facts = f'<div class="bc-facts">{"".join(items)}</div>'
    reviews_html = ""
    revs = [r for r in (c.get("reviews") or []) if isinstance(r, dict) and (r.get("text") or "").strip()]
    if revs:
        cards = []
        for r in revs[:4]:
            meta = " · ".join(x for x in (r.get("author"), r.get("role")) if x)
            cards.append(f'<blockquote class="bc-rev"><p>{t(r["text"])}</p>' + (f'<cite>{t(meta)}</cite>' if meta else '') + '</blockquote>')
        reviews_html = f'<div class="bc-revs">{"".join(cards)}</div>'
    cta_title = c.get("cta_title") or "Оставить заявку на расчёт"
    cta_btn = c.get("cta_button") or "Обсудить проект"
    return f"""<section class="b-comm" id="order" aria-label="Заявка на разработку сайта">
  <div class="b-comm-in">
    <div class="b-comm-offer">
      <p class="bc-kicker">Студия Актуалити · Иваново</p>
      <h2>{t(offer_title)}</h2>
      <p class="bc-lead">{t(offer_text)}</p>
      {facts}
      {reviews_html}
      <div class="bc-tg-row">
        <a class="b-btn b-btn-tg" href="https://t.me/aktuality_ru?direct" target="_blank" rel="noopener">Написать в&nbsp;Telegram</a>
        <span class="bc-tg-note">Отвечаем в&nbsp;рабочее время, без&nbsp;навязчивых звонков</span>
      </div>
    </div>
    <div class="b-comm-form-wrap">
      <h3>{t(cta_title)}</h3>
      <form class="bc-form" id="blog-lead" data-slug="{e(slug)}" novalidate>
        <input type="hidden" name="utm_source"><input type="hidden" name="utm_medium"><input type="hidden" name="utm_campaign"><input type="hidden" name="utm_content"><input type="hidden" name="utm_term">
        <label class="bc-field"><span>Имя</span><input type="text" name="name" autocomplete="name" placeholder="Как к вам обращаться"></label>
        <label class="bc-field"><span>Телефон или Telegram *</span><input type="text" name="phone" autocomplete="tel" placeholder="+7 (999) 000-00-00 или @username" required></label>
        <p class="bc-err" id="bl-contact-err" role="alert" hidden>Укажите номер телефона (от&nbsp;10&nbsp;цифр) или&nbsp;ник в&nbsp;Telegram вида @username.</p>
        <label class="bc-field"><span>Коротко о задаче</span><textarea name="note" rows="3" placeholder="Ниша, город, что важно на сайте"></textarea></label>
        <label class="bc-agree"><input type="checkbox" name="agree"><span>Соглашаюсь с&nbsp;<a href="/privacy/" target="_blank">политикой обработки персональных данных</a></span></label>
        <p class="bc-err" id="bl-agree-err" role="alert" hidden>Поставьте галочку согласия, чтобы отправить заявку.</p>
        <p class="bc-err" id="bl-form-err" role="alert" hidden>Не&nbsp;удалось отправить заявку. Попробуйте ещё раз или&nbsp;напишите нам в&nbsp;<a href="https://t.me/aktuality_ru?direct" target="_blank" rel="noopener">Telegram</a>.</p>
        <button type="submit" class="b-btn">{t(cta_btn)}</button>
      </form>
      <div class="bc-ok" id="bl-ok" hidden>
        <p class="bc-ok-t">Заявка отправлена</p>
        <p>Мы&nbsp;получили контакты и&nbsp;свяжемся с&nbsp;вами в&nbsp;ближайшее рабочее время.</p>
      </div>
    </div>
  </div>
</section>"""




def render_redirect(target_path):
    """Лёгкий HTML-редирект со слэшем, сохраняющий query string (UTM-метки) и hash."""
    safe = e(target_path)
    abs_url = SITE + target_path
    return f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Переход…</title>
<meta name="robots" content="noindex">
<link rel="canonical" href="{e(abs_url)}">
<script>location.replace({json.dumps(target_path)} + (location.search || "") + (location.hash || ""));</script>
<noscript><meta http-equiv="refresh" content="0;url={safe}"></noscript>
</head>
<body><p>Переходим на <a href="{safe}">{safe}</a>…</p></body>
</html>"""


WIDGET_DEMO_JS = r"""<script>
(function(){
  var box=document.getElementById('a-wid-demo');
  if(!box)return;
  var BASE=[
    {id:'s1',n:'Замена масла и\u00a0фильтра',p:1800,t:40},
    {id:'s2',n:'Диагностика ходовой',p:1200,t:30},
    {id:'s3',n:'Замена тормозных колодок',p:2400,t:90},
    {id:'s4',n:'Шиномонтаж, четыре колеса',p:2000,t:60},
    {id:'s5',n:'Компьютерная диагностика',p:1500,t:30},
    {id:'s6',n:'Развал\u2011схождение',p:2800,t:60}
  ];
  var state=BASE.map(function(x){return {id:x.id,n:x.n,p:x.p,t:x.t};});
  var inp=box.querySelector('#aw-price-in'),btn=box.querySelector('.aw-go'),rst=box.querySelector('.aw-rst');
  var st=box.querySelector('.aw-status'),err=box.querySelector('.aw-err'),upd=box.querySelector('.bd-upd');
  var more=box.querySelector('.bd-more');
  var changed=false;
  function fmt(n){return n===null||isNaN(n)?'—':String(n).replace(/\B(?=(\d{3})+(?!\d))/g,'\u00a0')+'\u00a0₽';}
  function byId(id){for(var i=0;i<state.length;i++)if(state[i].id===id)return state[i];return null;}
  function markGoal(){
    if(!changed){changed=true;if(window.aktGoal)window.aktGoal('demo_change',{module:'price',from:'blog_widget',first:true});}
  }
  function flashRow(id){
    var li=box.querySelector('.k-pl li[data-k="svc:'+id+'"]');
    if(!li)return;
    li.classList.remove('bd-flash');void li.offsetWidth;li.classList.add('bd-flash');
  }
  function syncRow(id,flash){
    var o=byId(id);if(!o)return;
    var li=box.querySelector('.k-pl li[data-k="svc:'+id+'"]');
    if(li){
      var pEl=li.querySelector('.k-p'),tEl=li.querySelector('.k-t');
      if(pEl)pEl.textContent=fmt(o.p);
      if(tEl)tEl.textContent=o.t===null?'—':o.t+'\u00a0мин';
    }
    if(flash)flashRow(id);
  }
  function applyQuick(){
    var raw=String(inp.value||'').replace(/\s+/g,'').replace(',','.');
    var n=Math.round(Number(raw));
    if(!raw||!isFinite(n)||n<0||n>50000){
      err.hidden=false;st.hidden=true;return;
    }
    err.hidden=true;
    var o=byId('s1');o.p=n;
    var rowP=box.querySelector('input[data-bd-p="s1"]');
    if(rowP)rowP.value=String(n);
    syncRow('s1',true);
    var li1=box.querySelector('.k-pl li[data-k="svc:s1"]');
    if(li1)li1.classList.add('k-new');
    if(upd)upd.hidden=false;
    st.textContent='Готово! На\u00a0сайте «Гараж\u00a012» уже новая цена\u00a0— '+fmt(n)+'.';
    st.hidden=false;
    markGoal();
  }
  if(btn)btn.addEventListener('click',applyQuick);
  if(inp)inp.addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();applyQuick();}});
  box.addEventListener('input',function(e){
    var t=e.target;
    if(!t||!t.dataset)return;
    if(t.dataset.bdP){
      var id=t.dataset.bdP,raw=String(t.value||'').trim(),o=byId(id);if(!o)return;
      if(raw===''){o.p=null;syncRow(id,false);return;}
      var n=parseInt(raw,10);if(isNaN(n)||n<0)return;
      if(n>50000){n=50000;t.value='50000';}
      o.p=n;syncRow(id,true);
      if(id==='s1'&&inp)inp.value=String(n);
      if(upd)upd.hidden=false;
      markGoal();
    }else if(t.dataset.bdT){
      var id2=t.dataset.bdT,raw2=String(t.value||'').trim(),o2=byId(id2);if(!o2)return;
      if(raw2===''){o2.t=null;syncRow(id2,false);return;}
      var m=parseInt(raw2,10);if(isNaN(m)||m<1)return;
      if(m>600){m=600;t.value='600';}
      o2.t=m;syncRow(id2,true);
      if(upd)upd.hidden=false;
      markGoal();
    }
  });
  if(rst)rst.addEventListener('click',function(){
    state=BASE.map(function(x){return {id:x.id,n:x.n,p:x.p,t:x.t};});
    if(inp)inp.value=String(BASE[0].p);
    state.forEach(function(o){
      var rp=box.querySelector('input[data-bd-p="'+o.id+'"]');if(rp)rp.value=String(o.p);
      var rt=box.querySelector('input[data-bd-t="'+o.id+'"]');if(rt)rt.value=String(o.t);
      syncRow(o.id,false);
      var li=box.querySelector('.k-pl li[data-k="svc:'+o.id+'"]');
      if(li)li.classList.remove('bd-flash','k-new');
    });
    err.hidden=true;st.hidden=true;
    if(upd)upd.hidden=true;
  });
  function syncDetails(){
    if(!more)return;
    if(window.innerWidth>=960)more.setAttribute('open','');
  }
  syncDetails();
  window.addEventListener('resize',syncDetails);
})();
</script>"""


DEMO_SERVICES = [
    ("s1", "Замена масла и\u00a0фильтра", 1800, 40),
    ("s2", "Диагностика ходовой", 1200, 30),
    ("s3", "Замена тормозных колодок", 2400, 90),
    ("s4", "Шиномонтаж, четыре колеса", 2000, 60),
    ("s5", "Компьютерная диагностика", 1500, 30),
    ("s6", "Развал\u2011схождение", 2800, 60),
]


def _fmt_rub(n):
    return f"{n:,}".replace(",", "&nbsp;") + "&nbsp;₽"



WIDGET_CALC_SOFA_JS = """<script>
(function(){
  var box=document.getElementById('a-wid-calc-sofa');
  if(!box)return;
  var BASE={180:44000,200:48000,220:52000};
  var CORNER_ADD=16000;
  var FABRIC={base:{label:'базовая ткань (1-я категория)',short:'базовая ткань',add:0},velour:{label:'велюр (2-я категория)',short:'велюр 2-й категории',add:6000},boucle:{label:'рогожка / флок (3-я категория)',short:'рогожка 3-й категории',add:11000}};
  var MECH_ADD=8000,DELIV_ADD=2000;
  var st={model:'straight',side:'left',width:'200',customW:'',fabric:'velour',mech:true,qty:1,delivery:'pickup'};
  var changed=false;
  var sideWrap=box.querySelector('.ac-side-wrap');
  var customWrap=box.querySelector('.ac-custom-wrap');
  var customInp=box.querySelector('#ac-custom-w');
  var customHint=box.querySelector('.ac-custom-hint');
  var mechInp=box.querySelector('#ac-mech');
  var qtyVal=box.querySelector('.ac-qty-val');
  var qtyMinus=box.querySelector('[data-qty="-1"]');
  var qtyPlus=box.querySelector('[data-qty="1"]');
  var sumEl=box.querySelector('.ac-sum');
  var descEl=box.querySelector('.ac-summary-text');
  var rowsEl=box.querySelector('.ac-rows');
  var termEl=box.querySelector('.ac-term');
  var resBox=box.querySelector('.ac-res');
  var sideBadge=box.querySelector('.ac-res-side');
  var rstBtn=box.querySelector('.ac-rst');

  function fmt(n){return String(n).replace(/\\B(?=(\\d{3})+(?!\\d))/g,'\\u00a0')+'\\u00a0₽';}
  function track(){
    if(!changed){changed=true;if(window.aktGoal)window.aktGoal('demo_change',{module:'calc_sofa',from:'blog_widget',first:true});}
  }
  function setSeg(group,val){
    box.querySelectorAll('[data-g="'+group+'"]').forEach(function(b){
      var on=b.getAttribute('data-v')===String(val);
      b.classList.toggle('on',on);
      b.setAttribute('aria-pressed',on?'true':'false');
    });
  }
  function update(flash){
    setSeg('model',st.model);
    setSeg('side',st.side);
    setSeg('width',st.width);
    setSeg('fabric',st.fabric);
    setSeg('delivery',st.delivery);
    sideWrap.hidden=st.model!=='corner';
    customWrap.hidden=st.width!=='custom';
    mechInp.checked=st.mech;
    qtyVal.textContent=String(st.qty);
    qtyMinus.disabled=st.qty<=1;
    qtyPlus.disabled=st.qty>=3;

    var isCustom=st.width==='custom';
    var baseW=isCustom?200:Number(st.width);
    var modelPrice=BASE[baseW]+(st.model==='corner'?CORNER_ADD:0);
    var fab=FABRIC[st.fabric];
    var mechPrice=st.mech?MECH_ADD:0;
    var onePrice=modelPrice+fab.add+mechPrice;
    var itemsTotal=onePrice*st.qty;
    var delivPrice=st.delivery==='delivery'?DELIV_ADD:0;
    var total=itemsTotal+delivPrice;

    // Проверка нестандартной ширины (например 2 вместо 200)
    customHint.hidden=true;
    var customNote='';
    if(isCustom){
      var raw=String(st.customW||'').trim().replace(',','.');
      var num=Number(raw);
      if(raw&&isFinite(num)){
        if(num>0&&num<=5){
          customHint.textContent='Похоже на метры ('+raw+' м). Если нужна ширина '+Math.round(num*100)+' см, укажите её в сантиметрах.';
          customHint.hidden=false;
        }else if(num>=1000&&num<=4000){
          customHint.textContent='Похоже на миллиметры. Для расчёта укажите ширину в сантиметрах (например, '+Math.round(num/10)+' см).';
          customHint.hidden=false;
        }else if(num<120||num>360){
          customHint.textContent='Стандартный коридор мастерской — от 120 до 360 см. Точную конструкцию уточним на замере.';
          customHint.hidden=false;
        }else{
          customNote=Math.round(num)+' см';
        }
      }
    }

    var modelTitle=(st.model==='corner'?'Угловой диван':'Прямой диван')+(isCustom?(customNote?' '+customNote+' (индивидуально)':' (индивидуальный размер)'):' '+st.width+' см');
    var sideTxt=st.model==='corner'?(st.side==='left'?', угол слева со стороны комнаты':', угол справа со стороны комнаты'):'';
    var mechTxt=st.mech?', спальное место':'';
    var qtyTxt=st.qty>1?' ('+st.qty+' шт.)':'';
    var delivTxt=st.delivery==='pickup'?'при самовывозе':'с доставкой по городу (подъём уточним после адреса)';

    if(isCustom){
      sumEl.textContent='от '+fmt(total);
      descEl.textContent=modelTitle+sideTxt+', '+fab.short+mechTxt+qtyTxt+'. Ориентир '+fmt(total)+' '+delivTxt+' — точную смету по нестандартной ширине подтвердим на замере.';
    }else{
      sumEl.textContent=fmt(total);
      descEl.textContent=modelTitle+sideTxt+', '+fab.short+mechTxt+qtyTxt+'. Предварительно '+fmt(total)+' '+delivTxt+'.';
    }

    if(st.model==='corner'){
      sideBadge.hidden=false;
      sideBadge.querySelector('span').textContent=st.side==='left'?'Угол слева (вид из комнаты)':'Угол справа (вид из комнаты)';
      sideBadge.querySelector('.ac-svg-l').hidden=st.side!=='left';
      sideBadge.querySelector('.ac-svg-r').hidden=st.side!=='right';
    }else{
      sideBadge.hidden=true;
    }

    var rows=[];
    var baseLabel=(st.model==='corner'?'Угловой диван':'Прямой диван')+' '+(isCustom?(customNote||'нестандарт'):st.width+' см')+(st.qty>1?' × '+st.qty:'');
    rows.push([baseLabel,isCustom?'ориентир '+fmt(modelPrice*st.qty):fmt(modelPrice*st.qty)]);
    if(fab.add>0){
      rows.push([fab.label.charAt(0).toUpperCase()+fab.label.slice(1)+(st.qty>1?' × '+st.qty:''),'+'+fmt(fab.add*st.qty)]);
    }else{
      rows.push(['Обивка 1-й категории','в базе']);
    }
    if(st.mech){
      rows.push(['Раскладной механизм'+(st.qty>1?' × '+st.qty:''),'+'+fmt(mechPrice*st.qty)]);
    }
    if(st.delivery==='pickup'){
      rows.push(['Самовывоз','0 ₽']);
    }else{
      rows.push([st.qty>1?'Доставка (1 рейс на весь заказ)':'Доставка по городу','+'+fmt(delivPrice)]);
      rows.push(['Подъём на этаж','уточним после адреса']);
    }

    rowsEl.innerHTML=rows.map(function(r){
      return '<li><span>'+r[0]+'</span><strong>'+r[1]+'</strong></li>';
    }).join('');

    termEl.textContent=(isCustom||st.qty>1)?'Ориентировочный срок изготовления: 14–21 рабочий день':'Ориентировочный срок изготовления: 10–14 рабочих дней';

    if(flash){
      resBox.classList.remove('ac-flash');void resBox.offsetWidth;resBox.classList.add('ac-flash');
    }
  }

  box.addEventListener('click',function(e){
    var b=e.target.closest('button[data-g]');
    if(b){
      st[b.getAttribute('data-g')]=b.getAttribute('data-v');
      track();update(true);return;
    }
    var q=e.target.closest('button[data-qty]');
    if(q){
      var d=Number(q.getAttribute('data-qty'));
      st.qty=Math.max(1,Math.min(3,st.qty+d));
      track();update(true);return;
    }
  });
  mechInp.addEventListener('change',function(){st.mech=mechInp.checked;track();update(true);});
  customInp.addEventListener('input',function(){st.customW=customInp.value;track();update(false);});
  rstBtn.addEventListener('click',function(){
    st={model:'straight',side:'left',width:'200',customW:'',fabric:'velour',mech:true,qty:1,delivery:'pickup'};
    customInp.value='';
    update(true);
  });
  var cta=box.querySelector('.ac-cta-btn');
  if(cta){cta.addEventListener('click',function(){if(window.aktGoal)window.aktGoal('kp_click',{channel:'order',from:'blog_calc_sofa'});});}
  update(false);
})();
</script>"""


def render_widget(art):
    w = art.get("widget") or {}
    wt = (w.get("type") or "").strip()
    if not wt:
        return "", ""
    if wt == "demo_price":
        heading = w.get("title") or "Попробуйте поменять цену — сайт обновится сразу"
        cab_rows = "".join(
            f'<div class="bd-cr">'
            f'<div class="bd-cn"><b>{name}</b></div>'
            f'<label class="bd-fld"><input type="number" inputmode="numeric" min="0" max="50000" value="{price}" data-bd-p="{sid}" aria-label="Цена, {plain(name)}"><i>₽</i></label>'
            f'<label class="bd-fld bd-fld-t"><input type="number" inputmode="numeric" min="5" max="600" value="{dur}" data-bd-t="{sid}" aria-label="Время, минут, {plain(name)}"><i>мин</i></label>'
            f'</div>'
            for sid, name, price, dur in DEMO_SERVICES
        )
        site_rows = "".join(
            f'<li data-k="svc:{sid}">'
            f'<span class="k-n">{name}</span>'
            f'<span class="k-t">{dur}&nbsp;мин</span>'
            f'<b class="k-p">{_fmt_rub(price)}</b>'
            f'</li>'
            for sid, name, price, dur in DEMO_SERVICES
        )
        html_out = f"""<section class="b-demo" id="a-wid-demo" aria-label="Интерактивное демо кабинета — автосервис «Гараж 12»">
  <div class="b-demo-in">
    <div class="bd-head">
      <div>
        <span class="bd-kicker">Интерактивное демо кабинета · Автосервис</span>
        <h2>{t(heading)}</h2>
      </div>
      <a class="bd-all" href="/#demo-price">Все 5&nbsp;модулей на&nbsp;главной&nbsp;→</a>
    </div>
    <div class="bd-shell">
      <div class="bd-grid">
        <div class="bd-cab">
          <div class="bd-cap">
            <span>Кабинет владельца</span>
            <span class="bd-biz">Автосервис «Гараж&nbsp;12»</span>
          </div>
          <div class="bd-dx">
            <p class="bd-dx-h">Измените цену и&nbsp;посмотрите, что увидит клиент</p>
            <p class="bd-dx-n">Данные учебные и&nbsp;не&nbsp;сохраняются.</p>
            <label class="aw-fl" for="aw-price-in">Замена масла и&nbsp;фильтра, ₽</label>
            <div class="aw-row">
              <input id="aw-price-in" class="aw-inp" type="number" inputmode="numeric" min="0" max="50000" value="1800" aria-label="Новая цена услуги">
              <button type="button" class="aw-go">Изменить</button>
              <button type="button" class="aw-rst">Сбросить</button>
            </div>
            <p class="aw-err" role="alert" hidden>Укажите цену от&nbsp;0 до&nbsp;50&nbsp;000&nbsp;₽.</p>
            <p class="aw-status" role="status" hidden></p>
          </div>
          <details class="bd-more">
            <summary>Весь прайс в&nbsp;кабинете (6&nbsp;услуг)</summary>
            <div class="bd-list">{cab_rows}</div>
          </details>
        </div>
        <div class="bd-site" data-skin="garage">
          <div class="bd-cap">
            <span>Сайт клиента · garage12.ru</span>
            <span class="bd-upd" hidden>Обновлено</span>
          </div>
          <div class="bd-st">
            <header class="k-top">
              <span class="k-logo">ГАРАЖ <b>12</b></span>
              <nav class="k-nav" aria-hidden="true"><span class="on">Цены</span><span>Шины</span><span>ТО</span><span>Отзывы</span></nav>
              <span class="k-cta">Записаться</span>
            </header>
            <section class="k-hero">
              <img src="/assets/img/dm-garage.webp" alt="Пустой бокс мастерской с подъёмником под лампой" width="900" height="506" loading="lazy" decoding="async" style="object-position:50% 40%">
              <div class="k-ht">
                <p class="k-kick">Пн–сб 8:00–20:00 · 4&nbsp;подъёмника</p>
                <p class="k-h1">Небольшая<br>мастерская<br><span>с&nbsp;большим<br>опытом</span></p>
              </div>
            </section>
            <div class="k-body">
              <h3 class="k-h2">Услуги и&nbsp;цены</h3>
              <ul class="k-pl">{site_rows}</ul>
              <p class="k-note">Мастер сам смотрит машину и&nbsp;объясняет, что с&nbsp;ней не&nbsp;так. Лишних работ не&nbsp;навязываем.</p>
              <span class="k-btn">Записаться на&nbsp;время</span>
            </div>
          </div>
        </div>
      </div>
    </div>
    <noscript><p class="a-wid-ns"><a href="/#demo-price">Открыть интерактивное демо кабинета на&nbsp;главной&nbsp;→</a></p></noscript>
  </div>
</section>"""
        return html_out, WIDGET_DEMO_JS
    if wt == "calc_sofa":
        heading = w.get("title") or "Попробуйте собрать диван и&nbsp;проверить расчёт"
        svg_left = '<svg viewBox="0 0 64 40" width="44" height="28" aria-hidden="true"><path d="M6 8h52v14H24v12H6z" fill="currentColor" opacity=".18"/><path d="M6 8h52v14H24v12H6z" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round"/></svg>'
        svg_right = '<svg viewBox="0 0 64 40" width="44" height="28" aria-hidden="true"><path d="M6 8h52v26H40V22H6z" fill="currentColor" opacity=".18"/><path d="M6 8h52v26H40V22H6z" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round"/></svg>'
        html_out = f"""<aside class="a-wid-calc" id="a-wid-calc-sofa" aria-label="Интерактивный калькулятор стоимости дивана">
  <div class="ac-head">
    <span class="ac-kicker">Живой пример по&nbsp;формуле из&nbsp;статьи</span>
    <h3>{heading}</h3>
    <p>Все суммы учебные — из&nbsp;таблицы выше. Меняйте ширину, обивку, механизм, число диванов и&nbsp;доставку: расчёт обновляется сразу и&nbsp;без&nbsp;двойных доплат.</p>
  </div>
  <div class="ac-grid">
    <div class="ac-form">
      <div class="ac-group">
        <span class="ac-lbl">Модель</span>
        <div class="ac-segs">
          <button type="button" class="ac-seg on" data-g="model" data-v="straight" aria-pressed="true">Прямой</button>
          <button type="button" class="ac-seg" data-g="model" data-v="corner" aria-pressed="false">Угловой <span>+16&nbsp;000&nbsp;₽</span></button>
        </div>
      </div>

      <div class="ac-group ac-side-wrap" hidden>
        <span class="ac-lbl">Сторона угла <small>(если смотреть со&nbsp;стороны комнаты)</small></span>
        <div class="ac-segs ac-segs-side">
          <button type="button" class="ac-seg ac-seg-pic on" data-g="side" data-v="left" aria-pressed="true">{svg_left}<b>Слева</b></button>
          <button type="button" class="ac-seg ac-seg-pic" data-g="side" data-v="right" aria-pressed="false">{svg_right}<b>Справа</b></button>
        </div>
      </div>

      <div class="ac-group">
        <span class="ac-lbl">Полная ширина дивана, см <small>(от&nbsp;края до&nbsp;края подлокотников)</small></span>
        <div class="ac-segs ac-segs-w">
          <button type="button" class="ac-seg" data-g="width" data-v="180" aria-pressed="false">180&nbsp;см</button>
          <button type="button" class="ac-seg on" data-g="width" data-v="200" aria-pressed="true">200&nbsp;см</button>
          <button type="button" class="ac-seg" data-g="width" data-v="220" aria-pressed="false">220&nbsp;см</button>
          <button type="button" class="ac-seg" data-g="width" data-v="custom" aria-pressed="false">Другой размер</button>
        </div>
        <div class="ac-custom-wrap" hidden>
          <label class="ac-custom-lbl" for="ac-custom-w">Укажите нужную ширину в&nbsp;сантиметрах</label>
          <input id="ac-custom-w" class="ac-custom-inp" type="number" inputmode="decimal" placeholder="Например, 195" min="1" max="4000">
          <p class="ac-custom-hint" role="status" hidden></p>
        </div>
      </div>

      <div class="ac-group">
        <span class="ac-lbl">Обивка <small>(доплата за&nbsp;весь диван)</small></span>
        <div class="ac-segs ac-segs-col">
          <button type="button" class="ac-seg" data-g="fabric" data-v="base" aria-pressed="false">1-я категория (базовая) <span>в&nbsp;базе</span></button>
          <button type="button" class="ac-seg on" data-g="fabric" data-v="velour" aria-pressed="true">Велюр (2-я категория) <span>+6&nbsp;000&nbsp;₽</span></button>
          <button type="button" class="ac-seg" data-g="fabric" data-v="boucle" aria-pressed="false">Рогожка / флок (3-я категория) <span>+11&nbsp;000&nbsp;₽</span></button>
        </div>
      </div>

      <div class="ac-group ac-row-2">
        <label class="ac-check" for="ac-mech">
          <input id="ac-mech" type="checkbox" checked>
          <span><b>Раскладной механизм</b><small>Спальное место · +8&nbsp;000&nbsp;₽</small></span>
        </label>
        <div class="ac-qty">
          <span class="ac-lbl">Количество</span>
          <div class="ac-qty-ctrl">
            <button type="button" class="ac-qbtn" data-qty="-1" aria-label="Уменьшить количество" disabled>−</button>
            <span class="ac-qty-val">1</span>
            <button type="button" class="ac-qbtn" data-qty="1" aria-label="Увеличить количество">+</button>
          </div>
        </div>
      </div>

      <div class="ac-group">
        <span class="ac-lbl">Получение <small>(доставка считается за&nbsp;один рейс)</small></span>
        <div class="ac-segs">
          <button type="button" class="ac-seg on" data-g="delivery" data-v="pickup" aria-pressed="true">Самовывоз <span>0&nbsp;₽</span></button>
          <button type="button" class="ac-seg" data-g="delivery" data-v="delivery" aria-pressed="false">Доставка по&nbsp;городу <span>+2&nbsp;000&nbsp;₽</span></button>
        </div>
      </div>
    </div>

    <div class="ac-res" aria-live="polite">
      <div class="ac-res-top">
        <span class="ac-res-lbl">Ориентировочный расчёт</span>
        <strong class="ac-sum">62&nbsp;000&nbsp;₽</strong>
        <p class="ac-summary-text">Прямой диван 200&nbsp;см, велюр 2-й категории, спальное место. Предварительно 62&nbsp;000&nbsp;₽ при&nbsp;самовывозе.</p>
        <div class="ac-res-side" hidden>
          <span class="ac-svg-l">{svg_left}</span>
          <span class="ac-svg-r" hidden>{svg_right}</span>
          <span>Угол слева (вид из&nbsp;комнаты)</span>
        </div>
      </div>
      <div class="ac-breakdown">
        <div class="ac-bd-t">Из&nbsp;чего складывается сумма</div>
        <ul class="ac-rows">
          <li><span>Прямой диван 200&nbsp;см</span><strong>48&nbsp;000&nbsp;₽</strong></li>
          <li><span>Велюр (2-я категория)</span><strong>+6&nbsp;000&nbsp;₽</strong></li>
          <li><span>Раскладной механизм</span><strong>+8&nbsp;000&nbsp;₽</strong></li>
          <li><span>Самовывоз</span><strong>0&nbsp;₽</strong></li>
        </ul>
      </div>
      <p class="ac-term">Ориентировочный срок изготовления: 10–14 рабочих дней</p>
      <div class="ac-actions">
        <a class="b-btn ac-cta-btn" href="/#order">Хочу такой калькулятор на&nbsp;сайт</a>
        <button type="button" class="ac-rst">Сбросить к&nbsp;примеру из&nbsp;статьи</button>
      </div>
    </div>
  </div>
</aside>"""
        return html_out, WIDGET_CALC_SOFA_JS
    if wt == "case_eslavia":
        return """<aside class="a-wid a-wid-case" aria-label="Пример проекта Эславия">
  <span class="a-wid-kicker">Реальный проект · Оптовый каталог</span>
  <h3>Эславия — сайт с&nbsp;каталогом и&nbsp;выгрузкой в&nbsp;Telegram</h3>
  <p>Перенесли оптовый каталог женского трикотажа с&nbsp;маркетплейсов на&nbsp;свой сайт. Менеджер обновляет цены и&nbsp;наличие в&nbsp;кабинете за&nbsp;минуту.</p>
  <div class="a-wid-foot">
    <a class="a-wid-lnk" href="/blog/keys-eslaviya-perenos-s-wildberries-sayt-i-telegram/">Читать разбор кейса →</a>
    <a class="a-wid-lnk a-wid-lnk-sec" href="https://eslavia.ru/" target="_blank" rel="noopener">Открыть живой сайт ↗</a>
  </div>
</aside>""", ""
    if wt == "case_multiframe":
        return """<aside class="a-wid a-wid-case" aria-label="Пример проекта StP MultiFRAME">
  <span class="a-wid-kicker">Реальный проект · Лендинг для дизайнеров</span>
  <h3>StP&nbsp;MultiFRAME — 3D-просмотр, калькулятор и&nbsp;база файлов</h3>
  <p>Собрали рабочий инструмент для&nbsp;дизайнеров интерьеров: подбор звукоизоляции, 3D-визуализация и&nbsp;чертежи на&nbsp;одном экране.</p>
  <div class="a-wid-foot">
    <a class="a-wid-lnk" href="/blog/keys-stp-multiframe-lending-dlya-dizaynerov-s-3d-prosmotrom/">Читать разбор кейса →</a>
    <a class="a-wid-lnk a-wid-lnk-sec" href="https://stp-multiframe.ru/design/" target="_blank" rel="noopener">Открыть живой сайт ↗</a>
  </div>
</aside>""", ""
    return "", ""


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
        "author": {"@type": "Person", "name": art["author"]["name"]},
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
             f'<meta property="article:author" content="{e(art["author"]["name"])}">\n'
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
    sa = (art.get("short_answer") or "").strip()
    short_html = f'<aside class="a-tldr"><strong>Короткий ответ</strong><p>{t(sa)}</p></aside>' if sa else ""
    wid_html, wid_js = render_widget(art)
    _blks = art.get("blocks") or []
    if wid_html and _blks:
        _h2s = [i for i, b in enumerate(_blks) if b.get("type") == "h2"]
        if len(_h2s) >= 3:
            _cut = _h2s[2]
        elif len(_h2s) == 2:
            _cut = _h2s[1]
        elif _blks[-1].get("type") == "cta":
            _cut = len(_blks) - 1
        else:
            _cut = len(_blks)
        blocks_html = render_blocks(_blks[:_cut]) + "\n" + wid_html + "\n" + render_blocks(_blks[_cut:])
    else:
        blocks_html = render_blocks(_blks) + (("\n" + wid_html) if wid_html else "")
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
    <p class="a-meta"><span>{e(art["author"]["name"])}</span><span><time datetime="{iso(pub)}">{ru_date(pub)}</time></span><span>{mins}&nbsp;{minutes_word(mins)} чтения</span></p>
  </header>
  {cover_html}
  <div class="a-body">
{short_html}
{blocks_html}
  </div>
  <div id="read-end" data-slug="{e(slug)}"></div>
</article>
{render_commercial(art) if (art.get("commercial") or {}).get("enabled") else CTA}
{more_html}
</main>
{FOOTER}
{"" if preview else READ_JS}
{BLOG_LEAD_JS if (art.get("commercial") or {}).get("enabled") else ""}
{wid_js}
<script src="/assets/legal.js?v=5" defer></script>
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
    return f"""<a class="card card-{kind}" href="/blog/{e(a['slug'])}/">{pic}<div class="c-txt"><h3>{t(shy(a['title']))}</h3>{lead}<span class="c-meta">{ru_date(pub)} · {mins}&nbsp;{minutes_word(mins)}</span></div></a>"""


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
<script src="/assets/legal.js?v=5" defer></script>
</body>
</html>"""



def render_dzen_rss(arts):
    """RSS 2.0 для Дзена: только опубликованные статьи с переписанной версией dzen.body и флагом in_rss=True."""
    items = []
    for a in arts:
        dz = ((a.get("distributions") or {}).get("dzen") or {})
        if not dz.get("in_rss") or not (dz.get("body") or "").strip():
            continue
        url = f"{SITE}/blog/{e(a['slug'])}/"
        title = (dz.get("title") or a.get("title") or "").strip()
        pub_ts = a.get("published_at") or a.get("updated") or int(datetime.now(MSK).timestamp())
        pub_dt = format_datetime(datetime.fromtimestamp(pub_ts, MSK))
        paras = [p.strip() for p in re.split(r"\n\s*\n", dz["body"].strip()) if p.strip()]
        html_body = "".join(f"<p>{html.escape(p).replace(chr(10), '<br>')}</p>" for p in paras)
        desc = html.escape(plain(paras[0])[:240] if paras else title)
        enclosure = ""
        cov = a.get("cover")
        if cov and cov.get("src"):
            enclosure = f'      <enclosure url="{SITE}{e(cov["src"])}" type="image/webp" length="0"/>\n'
        safe_cdata = html_body.replace("]]>", "]]]]><![CDATA[>")
        items.append(
            f"    <item>\n"
            f"      <title>{html.escape(title)}</title>\n"
            f"      <link>{url}</link>\n"
            f"      <guid isPermaLink=\"true\">{url}</guid>\n"
            f"      <pubDate>{pub_dt}</pubDate>\n"
            f"      <description>{desc}</description>\n"
            f"{enclosure}"
            f"      <content:encoded><![CDATA[{safe_cdata}]]></content:encoded>\n"
            f"    </item>"
        )
    now_dt = format_datetime(datetime.now(MSK))
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">\n'
        '  <channel>\n'
        '    <title>Актуалити — статьи для Дзена</title>\n'
        f'    <link>{SITE}/blog/</link>\n'
        '    <description>Практика разработки сайтов с кабинетом для малого бизнеса в Иванове и по России.</description>\n'
        '    <language>ru</language>\n'
        f'    <lastBuildDate>{now_dt}</lastBuildDate>\n'
        + ("\n".join(items) + "\n" if items else "")
        + '  </channel>\n'
        '</rss>\n'
    )
