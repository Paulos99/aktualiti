(function(){
"use strict";
var API = location.hostname === "localhost" ? "/api" : "https://d5d1betb4qraln5a5q1e.g3ab4gln.apigw.yandexcloud.net";
var app = document.getElementById("app");
var ME = null;
var LOGO = '<svg viewBox="0 0 257 224" aria-hidden="true"><g transform="translate(-127 -146)"><path fill="currentColor" d="M234 146H278L384 370H351L330 321H308L255 209L179 370H127Z"/><path fill="#f06151" d="M215 321H329L351 370H190Z"/></g></svg>';
var ICON = {
  up:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 19V5M6 11l6-6 6 6"/></svg>',
  down:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M6 13l6 6 6-6"/></svg>',
  del:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>'
};
var MONTHS = ["января","февраля","марта","апреля","мая","июня","июля","августа","сентября","октября","ноября","декабря"];

function h(s){return String(s==null?"":s).replace(/[&<>"']/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});}
function nb(s){return h(s).replace(/(^|[\s(«])(в|во|и|а|с|со|к|о|об|у|на|по|не|из|за|от|до|для|но|что|как) /gi,"$1$2&nbsp;");}
function el(html){var t=document.createElement("template");t.innerHTML=html.trim();return t.content.firstElementChild;}
function $(s,r){return (r||document).querySelector(s);}
function $$(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s));}
function date(ts){var d=new Date(ts*1000);return d.getDate()+" "+MONTHS[d.getMonth()]+(d.getFullYear()!==new Date().getFullYear()?" "+d.getFullYear():"");}
function time(ts){var d=new Date(ts*1000);return ("0"+d.getHours()).slice(-2)+":"+("0"+d.getMinutes()).slice(-2);}
function num(n){return Math.round(n).toLocaleString("ru-RU");}
function plural(n,a,b,c){n=Math.abs(n)%100;var x=n%10;if(n>10&&n<20)return c;if(x>1&&x<5)return b;if(x===1)return a;return c;}

function getTok(){try{return localStorage.getItem("akt_s")||"";}catch(e){return "";}}
function setTok(t){try{if(t){localStorage.setItem("akt_s",t);localStorage.setItem("akt_own","1");}else localStorage.removeItem("akt_s");}catch(e){}}
try{if(localStorage.getItem("akt_s"))localStorage.setItem("akt_own","1");}catch(e){}
function hdrs(body){var h={"X-Akt":"1"};if(body!==undefined)h["Content-Type"]="application/json";var t=getTok();if(t&&location.hostname!=="localhost")h["Authorization"]="Bearer "+t;return h;}
function api(method, path, body){
  return fetch(API+path,{method:method,credentials:"include",headers:hdrs(body),body:body!==undefined?JSON.stringify(body):undefined})
  .then(function(r){return r.json().catch(function(){return {};}).then(function(d){
    if(r.status===401&&path!=="/auth/login"){ME=null;setTok("");go("#/login");throw new Error("Нужно войти");}
    if(!r.ok){var e=new Error(d.error||"Сервер не ответил, попробуйте ещё раз");e.code=d.code;e.status=r.status;throw e;}
    return d;});},function(){throw new Error("Нет связи с сервером. Проверьте интернет.");});
}
var toastT;
function toast(msg,bad){var o=$(".toast");if(o)o.remove();var t=el('<div class="toast'+(bad?" bad":"")+'" role="status"></div>');t.textContent=msg;document.body.appendChild(t);clearTimeout(toastT);toastT=setTimeout(function(){t.remove();},bad?5000:2600);}
function confirmBox(title,text,okText){return new Promise(function(res){
  var s=el('<div class="shade center"><div class="dialog" role="dialog" aria-modal="true"><h3>'+nb(title)+'</h3><p>'+nb(text)+'</p><div class="acts"><button class="btn" data-no>Отмена</button><button class="btn primary" data-yes>'+h(okText)+'</button></div></div></div>');
  document.body.appendChild(s);$("[data-yes]",s).focus();
  function done(v){s.remove();res(v);}
  s.addEventListener("click",function(e){if(e.target===s||e.target.hasAttribute("data-no"))done(false);if(e.target.hasAttribute("data-yes"))done(true);});
  s.addEventListener("keydown",function(e){if(e.key==="Escape")done(false);});
});}
function go(hash){if(location.hash!==hash)location.hash=hash;else route();}

/* ---------- маршруты ---------- */
var leave=null;
function route(){
  if(leave){var l=leave;leave=null;l();}
  var hs=location.hash||"#/";
  var m;
  if((m=hs.match(/^#\/setup\/([\w-]+)/)))return viewSetup(m[1]);
  if(hs==="#/login")return viewLogin();
  if(!ME){return api("GET","/auth/me").then(function(u){ME=u;route();}).catch(function(e){if(e.message!=="Нужно войти")showFatal(e);});}
  if((m=hs.match(/^#\/edit\/([a-f0-9]{12})/)))return viewEditor(m[1]);
  if(hs.indexOf("#/analytics")===0)return viewAnalytics();
  return viewList();
}
window.addEventListener("hashchange",route);
function showFatal(e){app.innerHTML='<div class="page"><div class="empty"><p class="big">Кабинет не&nbsp;загрузился</p><p>'+h(e.message)+'</p><button class="btn dark" onclick="location.reload()">Обновить страницу</button></div></div>';}

/* ---------- вход ---------- */
function authShell(inner){
  app.innerHTML='<div class="auth"><div class="auth-art"><a class="logo" href="/" style="color:#fff">'+LOGO+'<span>АКТУАЛИТИ</span></a><div><h1>Кабинет</h1><p>Статьи для блога и&nbsp;цифры сайта в&nbsp;одном месте.</p></div></div><div class="auth-form">'+inner+'</div></div>';
}
function pwField(id,label,ac){return '<label class="field"><span>'+label+'</span><div class="pw"><input class="inp" id="'+id+'" type="password" autocomplete="'+ac+'" required><button type="button" data-eye="'+id+'">Показать</button></div></label>';}
function wireEyes(){$$("[data-eye]").forEach(function(b){b.onclick=function(){var i=document.getElementById(b.dataset.eye);var show=i.type==="password";i.type=show?"text":"password";b.textContent=show?"Скрыть":"Показать";};});}
function viewLogin(){
  document.title="Вход — кабинет Актуалити";
  authShell('<form id="f" novalidate><h2>Вход</h2><p class="lead">Введите логин и&nbsp;пароль.</p><label class="field"><span>Логин</span><input class="inp" id="lg" autocomplete="username" autocapitalize="none" spellcheck="false" required></label>'+pwField("pw","Пароль","current-password")+'<p class="err" id="er" role="alert"></p><button class="btn primary" type="submit">Войти</button></form>');
  wireEyes();$("#lg").focus();
  $("#f").onsubmit=function(e){e.preventDefault();var b=$("#f button[type=submit]");b.disabled=true;$("#er").textContent="";
    api("POST","/auth/login",{login:$("#lg").value.trim(),password:$("#pw").value}).then(function(u){setTok(u.token);ME=u;go("#/");}).catch(function(e){$("#er").textContent=e.message;b.disabled=false;});};
}
function viewSetup(token){
  document.title="Пароль — кабинет Актуалити";
  authShell('<p class="load">Проверяем ссылку…</p>');
  fetch(API+"/auth/setup?token="+encodeURIComponent(token),{credentials:"include"}).then(function(r){return r.json().then(function(d){if(!r.ok)throw new Error(d.error);return d;});}).then(function(u){
    authShell('<form id="f" novalidate><h2>Здравствуйте, '+h(u.name)+'</h2><p class="lead">Придумайте пароль для входа. Ваш логин: <b>'+h(u.login)+'</b></p>'+pwField("p1","Новый пароль","new-password")+pwField("p2","Ещё раз","new-password")+'<p class="err" id="er" role="alert"></p><button class="btn primary" type="submit">Сохранить и&nbsp;войти</button><p class="lead" style="margin-top:16px;font-size:14px">Не&nbsp;короче 10&nbsp;символов. Ссылка сработает один раз.</p></form>');
    wireEyes();$("#p1").focus();
    $("#f").onsubmit=function(e){e.preventDefault();var p1=$("#p1").value,p2=$("#p2").value;
      if(p1.length<10){$("#er").textContent="Пароль должен быть не короче 10 символов";return;}
      if(p1!==p2){$("#er").textContent="Пароли не совпадают";return;}
      api("POST","/auth/setup",{token:token,password:p1}).then(function(u){setTok(u.token);ME=u;history.replaceState(null,"","#/");toast("Пароль сохранён");route();}).catch(function(e){$("#er").textContent=e.message;});};
  }).catch(function(e){authShell('<div><h2>Ссылка не&nbsp;работает</h2><p class="lead">'+h(e.message||"Попробуйте позже")+'</p><a class="btn dark" href="#/login">Ко входу</a></div>');});
}

/* ---------- каркас ---------- */
function shell(tab){
  app.innerHTML='<div class="bar"><a class="logo" href="#/">'+LOGO+'<span>АКТУАЛИТИ</span></a><nav class="tabs"><a href="#/"'+(tab==="list"?' class="on"':'')+'>Статьи</a><a href="#/analytics"'+(tab==="an"?' class="on"':'')+'>Аналитика</a></nav><div class="who"><span class="nm"><b>'+h(ME.name)+'</b></span><button class="btn quiet" id="out">Выйти</button></div></div><main class="page" id="pg"></main>';
  $("#out").onclick=function(){api("POST","/auth/logout",{}).catch(function(){}).then(function(){setTok("");ME=null;go("#/login");});};
  return $("#pg");
}

/* ---------- список ---------- */
var listFilter="all";
function viewList(){
  document.title="Статьи — кабинет Актуалити";
  var pg=shell("list");
  pg.innerHTML='<div class="ph"><div><h1>Статьи</h1><p>Блог на&nbsp;<a href="/blog/" target="_blank" rel="noopener">aktuality.ru/blog</a></p></div><button class="btn primary" id="new">Новая статья</button></div><div class="load">Загружаем…</div>';
  $("#new").onclick=newArticle;
  api("GET","/articles").then(function(d){
    var arts=d.articles;$(".load",pg).remove();
    if(!arts.length){pg.appendChild(el('<div class="empty"><p class="big">Здесь будут ваши статьи</p><p>Напишите первую: добавьте обложку, заголовок и&nbsp;текст. Черновик сохраняется сам, на&nbsp;сайт статья попадёт только после кнопки «Опубликовать».</p><button class="btn primary">Написать статью</button></div>'));$(".empty .btn",pg).onclick=newArticle;return;}
    var pubN=arts.filter(function(a){return a.status==="published";}).length;
    var seg=el('<div class="seg" style="margin-bottom:8px"><button data-f="all">Все '+arts.length+'</button><button data-f="published">Опубликованные '+pubN+'</button><button data-f="draft">Черновики '+(arts.length-pubN)+'</button></div>');
    pg.appendChild(seg);var list=el('<div class="list"></div>');pg.appendChild(list);
    function draw(){$$("button",seg).forEach(function(b){b.classList.toggle("on",b.dataset.f===listFilter);});
      list.innerHTML=arts.filter(function(a){return listFilter==="all"||a.status===listFilter;}).map(function(a){
        var th=a.cover?' style="background-image:url('+h(a.cover.sm||a.cover.src)+')"':"";
        return '<a class="row" href="#/edit/'+a.id+'"><div class="th"'+th+'></div><div><h3>'+nb(a.title||"Без заголовка")+'</h3><div class="meta"><span>'+h(a.author&&a.author.name)+'</span><span>'+(a.status==="published"?"Опубликована "+date(a.published_at):"Изменена "+date(a.updated)+" в "+time(a.updated))+'</span>'+(a.reading_min?'<span>'+a.reading_min+' мин чтения</span>':'')+'</div></div><span class="st '+(a.status==="published"?"pub":"draft")+'">'+(a.status==="published"?"На сайте":"Черновик")+'</span></a>';}).join("")||'<p class="load">Пусто</p>';}
    seg.onclick=function(e){if(e.target.dataset.f){listFilter=e.target.dataset.f;draw();}};draw();
  }).catch(function(e){toast(e.message,true);});
}
function newArticle(){api("POST","/articles",{}).then(function(a){go("#/edit/"+a.id);}).catch(function(e){toast(e.message,true);});}

/* ---------- картинки ---------- */
function pickImage(){return new Promise(function(res){var i=document.createElement("input");i.type="file";i.accept="image/jpeg,image/png,image/webp,image/heic";i.onchange=function(){res(i.files[0]||null);};i.click();});}
function shrink(file){return new Promise(function(res,rej){
  var url=URL.createObjectURL(file);var img=new Image();
  img.onload=function(){var max=2000,w=img.naturalWidth,hh=img.naturalHeight;if(w>max){hh=Math.round(hh*max/w);w=max;}
    var c=document.createElement("canvas");c.width=w;c.height=hh;var x=c.getContext("2d");x.fillStyle="#fff";x.fillRect(0,0,w,hh);x.drawImage(img,0,0,w,hh);URL.revokeObjectURL(url);res(c.toDataURL("image/jpeg",0.9));};
  img.onerror=function(){rej(new Error("Не получилось открыть картинку. Подойдут JPG, PNG или WebP."));};img.src=url;});}
function uploadImage(kind){return pickImage().then(function(f){if(!f)return null;toast("Загружаем фото…");return shrink(f).then(function(data){return api("POST","/images",{data:data,kind:kind});}).then(function(r){var t=$(".toast");if(t)t.remove();return r;});});}

/* ---------- редактор ---------- */
var TYPES={p:"Текст",h2:"Заголовок",h3:"Подзаголовок",quote:"Цитата",ul:"Список",ol:"Нумерация",img:"Фото",hr:"Разделитель"};
function viewEditor(id){
  document.title="Редактор — кабинет Актуалити";
  app.innerHTML='<p class="load" style="padding:40px">Открываем статью…</p>';
  api("GET","/articles/"+id).then(function(a){editor(a);}).catch(function(e){toast(e.message,true);go("#/");});
}
function editor(A){
  var dirty=false,saving=false,timer=null,slugTouched=false;
  app.innerHTML='<div class="ed-bar"><a class="btn quiet" href="#/" aria-label="К статьям">←<span class="lg">&nbsp;Статьи</span></a><span class="state" id="state"></span><button class="btn quiet" id="set">Настройки</button><button class="btn" id="pv"><span class="lg">Предпросмотр</span><span class="sm">Просмотр</span></button><button class="btn primary" id="pub"></button></div>'+
    '<div class="ed"><div id="cov"></div><textarea class="t-title" id="tt" rows="1" placeholder="Заголовок"></textarea><textarea class="t-lead" id="ld" rows="1" placeholder="Коротко, о чём статья: пара предложений"></textarea><div class="blocks" id="bl"></div>'+
    '<div class="adder" id="add"><span class="lbl">Добавить</span>'+Object.keys(TYPES).map(function(k){return '<button data-t="'+k+'">'+TYPES[k]+'</button>';}).join("")+'</div></div>';
  var tt=$("#tt"),ld=$("#ld"),bl=$("#bl");
  tt.value=A.title||"";ld.value=A.lead||"";
  function grow(t){t.style.height="auto";t.style.height=t.scrollHeight+"px";}
  [tt,ld].forEach(function(t){t.addEventListener("input",function(){grow(t);changed();});setTimeout(function(){grow(t);},0);});
  tt.addEventListener("keydown",function(e){if(e.key==="Enter"){e.preventDefault();ld.focus();}});
  ld.addEventListener("keydown",function(e){if(e.key==="Enter"&&!e.isComposing){e.preventDefault();
    var fb=$(".blk",bl),f=fb&&$(".ce",fb);
    if(!f){var n=makeBlock({type:"p"});if(fb)bl.insertBefore(n,fb);else bl.appendChild(n);f=$(".ce",n);current=n;changed();}
    f.focus();var rr=document.createRange();rr.setStart(f,0);rr.collapse(true);var ss=getSelection();ss.removeAllRanges();ss.addRange(rr);}});

  function drawCover(){var c=$("#cov");
    if(A.cover){c.innerHTML='<div class="cover"><img src="'+h(A.cover.src)+'" alt=""><div class="acts"><button class="btn" data-c="ch">Заменить</button><button class="btn" data-c="rm">Убрать</button></div></div>';}
    else c.innerHTML='<button class="cover none" style="width:100%" data-c="ch"><span class="btn dark" style="pointer-events:none">Добавить обложку</span></button>';
    c.onclick=function(e){var b=e.target.closest("[data-c]");if(!b)return;if(b.dataset.c==="rm"){A.cover=null;drawCover();changed();return;}
      uploadImage("cover").then(function(r){if(r){A.cover=r;drawCover();changed();}}).catch(function(e){toast(e.message,true);});};}
  drawCover();

  function ctl(){return '<div class="ctl"><button type="button" data-a="up" title="Выше" aria-label="Выше">'+ICON.up+'</button><button type="button" data-a="down" title="Ниже" aria-label="Ниже">'+ICON.down+'</button><button type="button" data-a="del" title="Удалить блок" aria-label="Удалить блок">'+ICON.del+'</button></div>';}
  function makeBlock(b){var t=b.type,n;
    if(t==="p")n=el('<div class="blk p"><div class="ce" contenteditable="true" data-ph="Текст"></div>'+ctl()+'</div>'),$(".ce",n).innerHTML=b.html||"";
    else if(t==="h2"||t==="h3")n=el('<div class="blk '+t+'"><div class="ce" contenteditable="true" data-ph="'+TYPES[t]+'"></div>'+ctl()+'</div>'),$(".ce",n).textContent=b.text||"";
    else if(t==="quote")n=el('<div class="blk quote"><div class="ce" contenteditable="true" data-ph="Цитата"></div><input class="cite" placeholder="Чьи слова (можно оставить пустым)">'+ctl()+'</div>'),$(".ce",n).innerHTML=b.html||"",$(".cite",n).value=b.cite||"";
    else if(t==="ul"||t==="ol"){n=el('<div class="blk list"><'+t+' class="ce" contenteditable="true"></'+t+'>'+ctl()+'</div>');$(".ce",n).innerHTML=(b.items&&b.items.length?b.items:[""]).map(function(i){return "<li>"+(i||"<br>")+"</li>";}).join("");}
    else if(t==="img"){n=el('<div class="blk img">'+ctl()+'</div>');n.insertBefore(b.src?el('<figure><img alt=""><input class="cap" placeholder="Подпись к фото"></figure>'):el('<button type="button" class="up" style="width:100%;background:none"><span class="btn dark" style="pointer-events:none">Выбрать фото</span></button>'),n.firstChild);
      if(b.src){$("img",n).src=b.src;$(".cap",n).value=b.caption||"";}
      n._img=b.src?{src:b.src,sm:b.sm,w:b.w,h:b.h}:null;}
    else if(t==="hr")n=el('<div class="blk hr" tabindex="0"><hr>'+ctl()+'</div>');
    n.dataset.t=t;return n;}
  (A.blocks||[]).forEach(function(b){bl.appendChild(makeBlock(b));});

  var current=null;
  bl.addEventListener("focusin",function(e){current=e.target.closest(".blk");});
  function addBlock(t,after,data){var n=makeBlock(data||{type:t});var ref=after||current;
    if(ref&&ref.parentNode===bl)ref.after(n);else bl.appendChild(n);
    if(t==="img"&&!(data&&data.src))pickPhoto(n);
    var ce=$(".ce",n)||$(".cap",n)||n;if(!(t==="img"&&!(data&&data.src)))ce.focus();current=n;changed();return n;}
  function pickPhoto(n){uploadImage("body").then(function(r){if(!r){if(!n._img)n.remove();return;}var m=makeBlock({type:"img",src:r.src,sm:r.sm,w:r.w,h:r.h});n.replaceWith(m);current=m;$(".cap",m).focus();changed();}).catch(function(e){toast(e.message,true);});}
  $("#add").onclick=function(e){var t=e.target.dataset.t;if(t)addBlock(t);};
  bl.addEventListener("click",function(e){var b=e.target.closest("[data-a]"),blk=e.target.closest(".blk");
    if(blk&&blk.dataset.t==="img"&&e.target.closest(".up")){pickPhoto(blk);return;}
    if(!b)return;var a=b.dataset.a;
    if(a==="up"&&blk.previousElementSibling)blk.previousElementSibling.before(blk);
    if(a==="down"&&blk.nextElementSibling)blk.nextElementSibling.after(blk);
    if(a==="del"){var prev=blk.previousElementSibling;blk.remove();if(prev&&$(".ce",prev))caretEnd($(".ce",prev));}
    changed();});
  bl.addEventListener("input",changed);
  function caretEnd(n){n.focus();var r=document.createRange();r.selectNodeContents(n);r.collapse(false);var s=getSelection();s.removeAllRanges();s.addRange(r);}
  function atEnd(n){var s=getSelection();if(!s.rangeCount)return false;var r=s.getRangeAt(0).cloneRange();r.setEnd(n,n.childNodes.length);return r.toString().length===0&&!r.cloneContents().querySelector("img");}
  bl.addEventListener("keydown",function(e){var ce=e.target.closest(".ce");if(!ce)return;var blk=ce.closest(".blk"),t=blk.dataset.t;
    if(e.key==="Enter"&&!e.shiftKey&&t!=="ul"&&t!=="ol"){e.preventDefault();
      if(atEnd(ce)){addBlock("p",blk);}
      else{var s=getSelection(),r=s.getRangeAt(0);r.deleteContents();var rest=document.createRange();rest.setStart(r.startContainer,r.startOffset);rest.setEnd(ce,ce.childNodes.length);var frag=rest.extractContents();var d=document.createElement("div");d.appendChild(frag);var n=addBlock("p",blk,{type:"p",html:d.innerHTML});setTimeout(function(){var c=$(".ce",n);c.focus();var rr=document.createRange();rr.setStart(c,0);rr.collapse(true);s.removeAllRanges();s.addRange(rr);},0);}
    }
    if(e.key==="Enter"&&(t==="ul"||t==="ol")){var li=getSelection().anchorNode;li=li&&(li.nodeType===1?li:li.parentNode).closest("li");if(li&&!li.textContent.trim()&&!li.nextElementSibling){e.preventDefault();li.remove();if(!$("li",ce))blk.remove();addBlock("p",blk.isConnected?blk:null);}}
    if(e.key==="Backspace"&&!ce.textContent.length&&!$("img",ce)&&(t!=="ul"&&t!=="ol"||$$("li",ce).length<=1)){e.preventDefault();var prev=blk.previousElementSibling;blk.remove();changed();if(prev&&$(".ce",prev))caretEnd($(".ce",prev));}
  });
  bl.addEventListener("paste",function(e){var ce=e.target.closest(".ce");if(!ce)return;e.preventDefault();var txt=(e.clipboardData||window.clipboardData).getData("text/plain")||"";
    var parts=txt.replace(/\r/g,"").split(/\n\s*\n/).map(function(s){return s.trim();}).filter(Boolean);
    if(parts.length<=1){document.execCommand("insertText",false,txt.replace(/\s*\n\s*/g," "));return;}
    document.execCommand("insertText",false,parts[0].replace(/\s*\n\s*/g," "));var after=ce.closest(".blk");
    parts.slice(1).forEach(function(p){after=addBlock("p",after,{type:"p",html:h(p.replace(/\s*\n\s*/g," "))});});});

  // форматирование выделения
  var fmt=el('<div class="fmt" hidden><button type="button" data-f="bold" title="Жирный"><b>Ж</b></button><button type="button" data-f="italic" title="Курсив"><i>К</i></button><button type="button" data-f="link" title="Ссылка">Ссылка</button></div>');
  document.body.appendChild(fmt);
  function onSel(){var s=getSelection();if(!s.rangeCount||s.isCollapsed){fmt.hidden=true;return;}var n=s.anchorNode;n=n&&(n.nodeType===1?n:n.parentNode);var ce=n&&n.closest&&n.closest(".blk .ce");if(!ce||/h2|h3/.test(ce.parentNode.className)){fmt.hidden=true;return;}
    var r=s.getRangeAt(0).getBoundingClientRect();fmt.hidden=false;fmt.style.top=(r.top+scrollY-48)+"px";fmt.style.left=Math.max(8,Math.min(innerWidth-fmt.offsetWidth-8,r.left+scrollX+r.width/2-fmt.offsetWidth/2))+"px";}
  document.addEventListener("selectionchange",onSel);
  fmt.addEventListener("mousedown",function(e){e.preventDefault();});
  fmt.onclick=function(e){var b=e.target.closest("[data-f]");if(!b)return;var f=b.dataset.f;
    if(f==="link"){var u=prompt("Адрес ссылки","https://");if(u&&/^(https?:\/\/|mailto:|tel:|\/)/.test(u))document.execCommand("createLink",false,u);else if(u)toast("Ссылка должна начинаться с https://",true);}
    else document.execCommand(f);changed();};

  function collect(){var blocks=$$(".blk",bl).map(function(n){var t=n.dataset.t,ce=$(".ce",n);
      if(t==="p")return {type:"p",html:ce.innerHTML};
      if(t==="h2"||t==="h3")return {type:t,text:ce.textContent};
      if(t==="quote")return {type:"quote",html:ce.innerHTML,cite:$(".cite",n).value};
      if(t==="ul"||t==="ol")return {type:t,items:$$("li",ce).map(function(li){return li.innerHTML;})};
      if(t==="img")return n._img?Object.assign({type:"img",caption:$(".cap",n).value},n._img):null;
      if(t==="hr")return {type:"hr"};}).filter(Boolean);
    return {id:A.id,title:tt.value,lead:ld.value,cover:A.cover,blocks:blocks,slug:slugTouched?A.slug:(A.status==="published"?A.slug:""),seo_title:A.seo_title||"",seo_desc:A.seo_desc||""};}

  function state(){var s=$("#state");var pub=A.status==="published";
    $("#pub").textContent=pub?(dirty?"Обновить на сайте":"На сайте"):"Опубликовать";
    $("#pub").classList.toggle("primary",!pub||dirty);
    if(saving)s.innerHTML="Сохраняем…";
    else if(dirty)s.innerHTML=pub?"<b>Есть правки</b>, на&nbsp;сайте пока старая версия":"Есть несохранённые правки";
    else s.innerHTML=(pub?'<b>На сайте</b> · ':'<b>Черновик</b> · ')+"сохранено в "+time(A.updated);}
  function changed(){dirty=true;state();if(A.status!=="published"){clearTimeout(timer);timer=setTimeout(save,1800);}}
  function save(){clearTimeout(timer);if(saving)return Promise.resolve(A);saving=true;state();
    return api("PUT","/articles/"+A.id,collect()).then(function(a){A=a;saving=false;dirty=false;state();return a;}).catch(function(e){saving=false;state();toast(e.message,true);throw e;});}
  $("#pub").onclick=function(){
    if(A.status==="published"){if(!dirty)return window.open("/blog/"+A.slug+"/","_blank");return save().then(function(){toast("Статья обновлена на сайте");});}
    (dirty?save():Promise.resolve()).then(function(){return api("POST","/articles/"+A.id+"/publish",{});}).then(function(a){A=a;dirty=false;state();toast("Опубликовано: aktuality.ru/blog/"+a.slug+"/");}).catch(function(e){toast(e.message,true);});};
  $("#pv").onclick=function(){api("POST","/preview",collect()).then(function(d){
    var p=el('<div class="pv"><div class="pv-bar"><div class="seg"><button class="on" data-w="pc">Компьютер</button><button data-w="ph">Телефон</button></div><button class="btn" data-x>Закрыть</button></div><iframe title="Предпросмотр"></iframe></div>');
    document.body.appendChild(p);var fr=$("iframe",p);fr.srcdoc=d.html.replace("<head>",'<head><base href="'+location.origin+'/">');
    p.onclick=function(e){if(e.target.dataset.w){$$(".seg button",p).forEach(function(b){b.classList.toggle("on",b===e.target);});p.classList.toggle("phone",e.target.dataset.w==="ph");}if(e.target.hasAttribute("data-x"))p.remove();};
    document.addEventListener("keydown",function k(e){if(e.key==="Escape"){p.remove();document.removeEventListener("keydown",k);}});
  }).catch(function(e){toast(e.message,true);});};
  $("#set").onclick=function(){
    var auto=A.slug||"";var s=el('<div class="shade"><aside class="drawer" role="dialog" aria-label="Настройки статьи"><button class="btn quiet close" data-x>Закрыть</button><h2>Настройки</h2>'+
      '<label class="field"><span>Адрес статьи</span><div class="slugrow"><span>aktuality.ru/blog/</span><input class="inp" id="sl" spellcheck="false" autocapitalize="none"></div><small>Латиница, цифры и&nbsp;дефис. Пустое поле: адрес соберём из&nbsp;заголовка.</small></label>'+
      '<label class="field"><span>Заголовок для поиска <em class="cnt" id="c1"></em></span><input class="inp" id="st" maxlength="120"><small>Если пусто, берём заголовок статьи. Лучше до 60&nbsp;знаков.</small></label>'+
      '<label class="field"><span>Описание для поиска <em class="cnt" id="c2"></em></span><textarea class="inp" id="sd" maxlength="300"></textarea><small>Если пусто, берём вступление. Лучше до 160&nbsp;знаков.</small></label>'+
      '<p style="margin:26px 0 8px;font-weight:600;font-size:14px">Так статью увидят в&nbsp;поиске</p><div class="snip"><div class="u" id="su"></div><div class="t" id="sn"></div><div class="d" id="sdd"></div></div>'+
      '<p style="color:var(--mute);font-size:14px">Автор: '+h(A.author&&A.author.name)+'</p>'+(A.status==="published"?'<button class="btn" id="unp" style="margin:10px 0">Снять с&nbsp;публикации</button><br>':'')+'<button class="btn danger" id="del">Удалить статью</button></aside></div>');
    document.body.appendChild(s);var sl=$("#sl",s),st=$("#st",s),sd=$("#sd",s);sl.value=auto;st.value=A.seo_title||"";sd.value=A.seo_desc||"";
    function upd(){$("#c1",s).textContent=st.value.length;$("#c2",s).textContent=sd.value.length;$("#su",s).textContent="aktuality.ru › blog › "+(sl.value||"…");$("#sn",s).textContent=(st.value||tt.value||"Заголовок статьи")+" — блог Актуалити";$("#sdd",s).textContent=sd.value||ld.value||"Описание появится из вступления.";}
    upd();[sl,st,sd].forEach(function(i){i.addEventListener("input",upd);});
    function close(){var ns=sl.value.trim().toLowerCase().replace(/[^a-z0-9-]+/g,"-").replace(/^-+|-+$/g,"");
      if(ns!==(A.slug||"")||st.value!==(A.seo_title||"")||sd.value!==(A.seo_desc||"")){A.seo_title=st.value;A.seo_desc=sd.value;if(ns!==(A.slug||"")){A.slug=ns;slugTouched=true;}changed();}
      s.remove();}
    s.onclick=function(e){if(e.target===s||e.target.hasAttribute("data-x"))close();};
    var unp=$("#unp",s);if(unp)unp.onclick=function(){confirmBox("Снять статью с сайта?","Статья пропадёт из блога и поиска, но останется в кабинете черновиком.","Снять").then(function(ok){if(!ok)return;api("POST","/articles/"+A.id+"/unpublish",{}).then(function(a){A=a;s.remove();state();toast("Статья снята с сайта");}).catch(function(e){toast(e.message,true);});});};
    $("#del",s).onclick=function(){confirmBox("Удалить статью навсегда?","«"+(tt.value||"Без заголовка")+"» удалится вместе с фото"+(A.status==="published"?" и пропадёт с сайта":"")+". Вернуть её не получится.","Удалить").then(function(ok){if(!ok)return;api("DELETE","/articles/"+A.id).then(function(){dirty=false;s.remove();toast("Статья удалена");go("#/");}).catch(function(e){toast(e.message,true);});});};
  };
  document.addEventListener("keydown",keys);
  function keys(e){if((e.ctrlKey||e.metaKey)&&e.key==="s"){e.preventDefault();save();}}
  function beforeUnload(e){if(dirty){e.preventDefault();e.returnValue="";}}
  window.addEventListener("beforeunload",beforeUnload);
  leave=function(){document.removeEventListener("keydown",keys);document.removeEventListener("selectionchange",onSel);window.removeEventListener("beforeunload",beforeUnload);fmt.remove();if(dirty&&A.status!=="published")save().catch(function(){});};
  state();
  if(!A.title)tt.focus();
}

/* ---------- аналитика ---------- */
var period=30;
var SRC={"Direct traffic":"Прямые заходы","Search engine traffic":"Поисковые системы","Link traffic":"Переходы по ссылкам","Social network traffic":"Соцсети","Internal traffic":"Внутренние переходы","Ad traffic":"Реклама","Messenger traffic":"Мессенджеры","Recommendation system traffic":"Рекомендации","Cached page traffic":"Сохранённые страницы","Not determined":"Не определено","Mailing traffic":"Рассылки"};
var DEV={"Desktop":"Компьютеры","Smartphones":"Смартфоны","Tablets":"Планшеты","TV":"Телевизоры"};
function tr(m,s){return m[s]||s;}
var COMPARE=true;
function delta(c,p,inv){if(!COMPARE)return "";if(!p)return c?'<span class="up">новое</span>':'<span>как и&nbsp;раньше: 0</span>';var d=Math.round((c-p)/p*100);if(!d)return "без изменений";var good=inv?d<0:d>0;return '<b class="'+(good?"up":"down")+'">'+(d>0?"+":"")+d+'%</b> к&nbsp;прошлым '+period+'&nbsp;'+plural(period,"дню","дням","дням");}
function dur(s){s=Math.round(s);return Math.floor(s/60)+" мин "+("0"+s%60).slice(-2)+" с";}
function bars(rows,map){var max=Math.max.apply(null,rows.map(function(r){return r.value;}).concat([1]));if(!rows.length)return '<p class="load" style="padding:0">Пока нет данных</p>';return '<div class="bars">'+rows.map(function(r){return '<div class="b" style="--w:'+(r.value/max*100).toFixed(1)+'%"><span>'+h(tr(map||{},r.name))+'</span><span>'+num(r.value)+'</span><i></i></div>';}).join("")+'</div>';}
function chart(series){if(!series.length)return "";var W=1000,H=220,pad=28,max=Math.max.apply(null,series.map(function(s){return s.visits;}).concat([4]));var n=series.length,bw=(W-pad)/n;
  var out=series.map(function(s,i){var hh=(H-pad)*(s.visits/max);return '<rect x="'+(pad+i*bw+bw*.15).toFixed(1)+'" y="'+(H-pad-hh).toFixed(1)+'" width="'+(bw*.7).toFixed(1)+'" height="'+Math.max(hh,s.visits?2:0).toFixed(1)+'" rx="2" fill="'+(i===n-1?"#f06151":"#2b2526")+'"><title>'+s.date.slice(0,10)+": "+s.visits+'</title></rect>';}).join("");
  var ticks=[0,Math.round(max/2),max].map(function(v){var y=H-pad-(H-pad)*(v/max);return '<text class="ax" x="0" y="'+(y+4)+'">'+v+'</text><line x1="'+pad+'" x2="'+W+'" y1="'+y+'" y2="'+y+'" stroke="rgba(43,37,38,.08)"/>';}).join("");
  var lab=[0,Math.floor(n/2),n-1].map(function(i){var d=new Date(series[i].date.slice(0,10)+"T12:00:00");return '<text class="ax" text-anchor="middle" x="'+(pad+i*bw+bw/2)+'" y="'+(H-6)+'">'+d.getDate()+" "+MONTHS[d.getMonth()].slice(0,3)+'</text>';}).join("");
  return '<svg viewBox="0 0 '+W+' '+H+'" preserveAspectRatio="none" role="img" aria-label="Визиты по дням">'+ticks+out+lab+'</svg>';}
function viewAnalytics(){
  document.title="Аналитика — кабинет Актуалити";
  var pg=shell("an");
  pg.innerHTML='<div class="ph"><div><h1>Аналитика</h1><p id="per">Данные Яндекс Метрики</p></div><div class="seg" id="seg"><button data-d="7">7 дней</button><button data-d="30">30 дней</button><button data-d="90">90 дней</button></div></div><div id="site"><p class="load">Загружаем цифры…</p></div><h2 class="sec">Статьи</h2><div id="arts"><p class="load">Загружаем…</p></div>';
  $$("#seg button").forEach(function(b){b.classList.toggle("on",+b.dataset.d===period);});
  $("#seg").onclick=function(e){if(e.target.dataset.d){period=+e.target.dataset.d;viewAnalytics();}};
  api("GET","/analytics/site?days="+period).then(function(d){var c=d.current,p=d.previous;COMPARE=d.period.compare!==false;
    $("#per").innerHTML="Яндекс Метрика, "+fmtD(d.period.from)+" — "+fmtD(d.period.to);
    if(!c.visits){$("#site").innerHTML='<div class="note">За эти дни визитов нет. Как только на&nbsp;сайт начнут заходить, цифры появятся здесь.</div>';return;}
    $("#site").innerHTML='<div class="kpis"><div class="kpi"><div class="l">Визиты</div><div class="v">'+num(c.visits)+'</div><div class="d">'+delta(c.visits,p.visits)+'</div></div>'+
      '<div class="kpi"><div class="l">Посетители</div><div class="v">'+num(c.users)+'</div><div class="d">'+delta(c.users,p.users)+'</div></div>'+
      '<div class="kpi"><div class="l">Просмотры страниц</div><div class="v">'+num(c.pageviews)+'</div><div class="d">'+delta(c.pageviews,p.pageviews)+'</div></div>'+
      '<div class="kpi"><div class="l">Отказы</div><div class="v">'+Math.round(c.bounce)+'%</div><div class="d">'+delta(c.bounce,p.bounce,true)+'</div></div>'+
      '<div class="kpi"><div class="l">Время на сайте</div><div class="v">'+dur(c.duration)+'</div><div class="d">'+delta(c.duration,p.duration)+'</div></div></div>'+
      '<div class="goals">'+d.goals.map(function(g){var v=c["goal"+g.id]||0;return '<div class="goal"><div class="v">'+num(v)+'</div><div class="l">'+h(g.name)+(COMPARE?' · '+delta(v,p["goal"+g.id]||0):'')+'</div></div>';}).join("")+'</div>'+
      '<div class="chart"><h3>Визиты по&nbsp;дням</h3>'+chart(d.series)+'</div>'+
      '<div class="grid2"><div class="panel"><h3>Откуда приходят</h3>'+bars(d.sources,SRC)+'</div><div class="panel"><h3>Устройства</h3>'+bars(d.devices,DEV)+'</div><div class="panel"><h3>Популярные страницы</h3>'+bars(d.pages.map(function(x){return {name:x.name==="/"?"Главная":x.name,value:x.value};}))+'</div></div>';
  }).catch(function(e){$("#site").innerHTML='<div class="note">'+(e.code==="no_metrika"?"Метрика пока не подключена к кабинету. Как только доступ появится, здесь будут цифры сайта.":h(e.message))+'</div>';});
  api("GET","/analytics/articles?days="+period).then(function(d){var box=$("#arts");
    if(!d.articles.length){box.innerHTML='<div class="note">Опубликованных статей пока нет. После публикации здесь появятся просмотры, время чтения и&nbsp;источники по&nbsp;каждой статье.</div>';return;}
    box.innerHTML='<div class="tbl"><table class="at"><thead><tr><th>Статья</th><th>Просмотры</th><th>Читатели</th><th>Дочитали</th><th>Время визита</th><th>Откуда пришли</th></tr></thead><tbody>'+d.articles.map(function(a){var s=d.stats[a.slug]||{views:0,users:0,reads:0,duration:0,sources:[]};
      var rd=s.views?Math.min(100,Math.round(s.reads/s.views*100))+"%":"—";
      var src=s.sources.slice(0,2).map(function(x){return tr(SRC,x.name)+" "+x.value;}).join(", ")||"—";
      return '<tr><td>'+nb(a.title)+'<small>'+date(a.published_at)+'</small></td><td data-l="Просмотры">'+num(s.views)+'</td><td data-l="Читатели">'+num(s.users)+'</td><td data-l="Дочитали">'+rd+'</td><td data-l="Время визита">'+(s.entries?dur(s.duration):"—")+'</td><td data-l="Откуда">'+h(src)+'</td></tr>';}).join("")+'</tbody></table></div><p style="color:var(--mute);font-size:14px;margin-top:14px">Дочитали: читатель долистал до&nbsp;конца статьи. Время визита считаем по&nbsp;заходам, которые начались со&nbsp;статьи.</p>';
  }).catch(function(e){$("#arts").innerHTML='<div class="note">'+(e.code==="no_metrika"?"Метрика пока не подключена к кабинету.":h(e.message))+'</div>';});
}
function fmtD(s){var d=new Date(s+"T12:00:00");return d.getDate()+" "+MONTHS[d.getMonth()];}

route();
})();
