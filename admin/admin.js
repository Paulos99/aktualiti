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
var NET_ERR="Нет связи с сервером. Проверьте интернет.";
var TIMEOUT_ERR="Сервер долго не отвечает. Подождите немного и попробуйте ещё раз.";
var OFFLINE_ERR="Похоже, пропал интернет. Проверьте подключение и попробуйте ещё раз.";
var BIG_ERR="Запрос слишком большой: в нём тяжёлые картинки или очень длинный текст. Уменьшите картинки или разделите статью.";
var RETRY_DELAYS=[1000,2000], REQ_TIMEOUT=15000, UPLOAD_TIMEOUT=90000;
// шлюз Yandex отклоняет тело больше 3 670 016 байт ответом без CORS, и браузер видит это как обрыв связи; держим запас
var MAX_BODY=3000000;
function wait(ms){return new Promise(function(res){setTimeout(res,ms);});}
function byteLen(s){return typeof Blob!=="undefined"?new Blob([s]).size:unescape(encodeURIComponent(s)).length;}
function mb(n){return (n/1048576).toFixed(1).replace(".",",");}
function NetErr(timed){var e=new Error(timed?TIMEOUT_ERR:(navigator.onLine===false?OFFLINE_ERR:NET_ERR));e.net=true;e.timed=!!timed;return e;}
function SizeErr(n){var e=new Error(n?"Запрос слишком большой: "+mb(n)+" МБ при допустимых "+mb(MAX_BODY)+" МБ. Уменьшите картинки или разделите статью.":BIG_ERR);e.big=true;e.status=413;return e;}
var LONG_RE=/^\/(images|import|preview)(\/|$)|^\/social\/(upload|check)|^\/articles\/[a-f0-9]{12}(\/publish|\/social\/(tg|vk))?$|^\/social\/posts\/[a-f0-9]{12}\/publish$/;
function isLong(method,path){return method!=="GET"&&LONG_RE.test(path);}
// повтор безопасен, только если он не создаст вторую статью, файл или публикацию: чтение, запись статьи или материала по его id, проверка и предпросмотр
function canRetry(method,path){return method==="GET"||method==="HEAD"||(method==="PUT"&&/^\/(articles|social\/posts)\/[a-f0-9]{12}$/.test(path))||(method==="POST"&&(path==="/import/check"||path==="/preview"));}
// fetch с таймаутом на весь запрос (включая чтение тела); сетевой сбой или таймаут -> ошибка с net=true
function fetchJson(url,opt,timeout){
  var c=typeof AbortController!=="undefined"?new AbortController():null;
  if(c)opt.signal=c.signal;
  var timed=false,timer=setTimeout(function(){timed=true;if(c)c.abort();},timeout||REQ_TIMEOUT);
  return fetch(url,opt).then(function(r){
    return r.text().then(function(txt){clearTimeout(timer);var d={};try{d=JSON.parse(txt);}catch(e){}if(!d||typeof d!=="object")d={};return {r:r,d:d};},
      function(){clearTimeout(timer);throw NetErr(timed);});
  },function(){clearTimeout(timer);throw NetErr(timed);});
}
function api(method, path, body, attempt){
  attempt=attempt||0;
  var safe=canRetry(method,path);
  function again(err){
    if(safe&&attempt<RETRY_DELAYS.length)return wait(RETRY_DELAYS[attempt]).then(function(){return api(method,path,body,attempt+1);});
    throw err;
  }
  var raw=body!==undefined?JSON.stringify(body):undefined;
  if(raw!==undefined&&byteLen(raw)>MAX_BODY)return Promise.reject(SizeErr(byteLen(raw)));
  var opt={method:method,credentials:"include",headers:hdrs(body),body:raw};
  return fetchJson(API+path,opt,isLong(method,path)?UPLOAD_TIMEOUT:REQ_TIMEOUT).then(function(x){
    var r=x.r,d=x.d;
    if(r.status===401&&path!=="/auth/login"){ME=null;setTok("");go("#/login");throw new Error("Нужно войти");}
    if(r.status===413)throw SizeErr();
    if(r.status>=502&&r.status<=504&&safe){var g=new Error("Сервер не ответил, попробуйте ещё раз");g.status=r.status;return again(g);}
    if(!r.ok){var e=new Error(d.error||"Сервер не ответил, попробуйте ещё раз");e.code=d.code;e.status=r.status;e.errors=d.errors;throw e;}
    return d;
  },function(e){if(e&&e.net)return again(e);throw e;});
}
var toastT;
function toast(msg,bad){var o=$(".toast");if(o)o.remove();var t=el('<div class="toast'+(bad?" bad":"")+'" role="status"></div>');t.textContent=msg;document.body.appendChild(t);clearTimeout(toastT);toastT=setTimeout(function(){t.remove();},bad?(msg&&msg.length>70?9000:5000):2600);}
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
  if(hs.indexOf("#/agent")===0)return viewAgent();
  if(hs.indexOf("#/briefs/new")===0)return AKT.briefBuilder();
  if((m=hs.match(/^#\/briefs\/([a-z0-9-]{3,61})\/edit/)))return AKT.briefBuilder(m[1]);
  if((m=hs.match(/^#\/briefs\/([a-z0-9-]{3,61})/)))return viewBrief(m[1]);
  if(hs.indexOf("#/briefs")===0)return viewBriefs();
  if(hs.indexOf("#/users")===0)return viewUsers();
  if((m=hs.match(/^#\/autopost\/([a-f0-9]{12})/)))return AKTAutopost.edit(m[1]);
  if(hs.indexOf("#/autopost")===0)return AKTAutopost.list();
  return viewList();
}
window.addEventListener("hashchange",route);
function showFatal(e){app.innerHTML='<div class="page"><div class="empty"><p class="big">Кабинет не&nbsp;загрузился</p><p>'+h(e.message)+'</p><button class="btn dark" id="retry" type="button">Повторить</button></div></div>';
  $("#retry").onclick=function(){app.innerHTML='<p class="load" style="padding:40px;text-align:center">Загружаем…</p>';route();};}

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

/* ---------- пользователи и ссылка для смены пароля ---------- */
function viewUsers(){
  document.title="Пользователи — кабинет Актуалити";
  var pg=shell("us");
  pg.innerHTML='<div class="ph"><div><h1>Пользователи</h1><p>Если кто-то забыл пароль, нажмите «Получить ссылку» рядом с&nbsp;его именем. Кабинет выдаст одноразовую ссылку, отправьте её этому человеку, и&nbsp;он задаст новый пароль.</p></div></div><div id="us"><p class="load">Загружаем…</p></div>';
  api("GET","/users").then(function(d){
    var box=$("#us");if(!box)return;
    if(!d.users.length){box.innerHTML='<div class="note">Других пользователей в&nbsp;кабинете пока нет.</div>';return;}
    box.innerHTML='<div class="us-list">'+d.users.map(function(u){
      return '<div class="us-row" data-login="'+h(u.login)+'"><div class="us-head"><div class="us-who"><span class="us-av" aria-hidden="true">'+h((u.name||u.login).slice(0,1).toUpperCase())+'</span><div><h3>'+h(u.name)+'</h3><span class="us-lg">логин '+h(u.login)+'</span></div></div><button class="btn" type="button" data-link="'+h(u.login)+'">Получить ссылку</button></div><div class="us-out" hidden></div></div>';
    }).join("")+'</div>';
    box.onclick=function(e){
      var b=e.target.closest("[data-link]");if(!b)return;
      var row=b.closest(".us-row"),out=$(".us-out",row);b.disabled=true;
      api("POST","/users/"+encodeURIComponent(b.dataset.link)+"/setup-link",{}).then(function(r){
        out.hidden=false;
        out.innerHTML='<p class="us-for">Ссылка для пользователя '+h(r.name)+'. Отправьте её лично, действует до&nbsp;'+dt(r.expires)+' и&nbsp;сработает один раз.</p><div class="secret"><code></code><button class="btn dark" type="button">Скопировать</button></div>';
        $("code",out).textContent=r.url;
        $(".secret .btn",out).onclick=function(){copy(r.url,this);};
        b.textContent="Выдать новую";b.disabled=false;
      }).catch(function(e){b.disabled=false;toast(e.message,true);});
    };
  }).catch(function(e){var box=$("#us");if(box)box.innerHTML='<div class="note">'+h(e.message)+'</div>';});
}

/* ---------- каркас ---------- */
function shell(tab){
  app.innerHTML='<div class="bar"><a class="logo" href="#/">'+LOGO+'<span>АКТУАЛИТИ</span></a><nav class="tabs"><a href="#/"'+(tab==="list"?' class="on"':'')+'>Статьи</a><a href="#/analytics"'+(tab==="an"?' class="on"':'')+'>Аналитика</a><a href="#/agent"'+(tab==="ag"?' class="on"':'')+'>Агент</a><a href="#/briefs"'+(tab==="br"?' class="on"':'')+'>Брифы<span class="tdot" id="brdot" hidden></span></a><a href="#/autopost"'+(tab==="ap"?' class="on"':'')+'>Автопостинг</a></nav><div class="who"><a class="us" href="#/users" title="Пользователи и&nbsp;ссылки для смены пароля"><span class="nm"><b>'+h(ME.name)+'</b><small>Пользователи</small></span><span class="us-m" aria-hidden="true">'+h((ME.name||"?").slice(0,1))+'</span></a><button class="btn quiet" id="out">Выйти</button></div></div><main class="page" id="pg"></main>';
  briefsDot();
  var on=$(".tabs a.on");if(on&&on.parentNode.scrollWidth>on.parentNode.clientWidth)on.parentNode.scrollLeft=on.offsetLeft-on.parentNode.offsetLeft-60;
  $("#out").onclick=function(){api("POST","/auth/logout",{}).catch(function(){}).then(function(){setTok("");ME=null;go("#/login");});};
  return $("#pg");
}

/* ---------- список ---------- */
var listFilter="all";
function viewList(){
  document.title="Статьи — кабинет Актуалити";
  var pg=shell("list");
  pg.innerHTML='<div class="ph"><div><h1>Статьи</h1><p>Блог на&nbsp;<a href="/blog/" target="_blank" rel="noopener">aktuality.ru/blog</a></p></div><div class="ph-acts"><button class="btn" id="imp">Создать из&nbsp;JSON</button><button class="btn primary" id="new">Новая статья</button></div></div><div class="load">Загружаем…</div>';
  $("#new").onclick=newArticle;$("#imp").onclick=importJson;
  api("GET","/articles").then(function(d){
    var arts=d.articles;$(".load",pg).remove();
    if(!arts.length){pg.appendChild(el('<div class="empty"><p class="big">Здесь будут ваши статьи</p><p>Напишите первую: добавьте обложку, заголовок и&nbsp;текст. Черновик сохраняется сам, на&nbsp;сайт статья попадёт только после кнопки «Опубликовать».</p><button class="btn primary">Написать статью</button></div>'));$(".empty .btn",pg).onclick=newArticle;return;}
    var pubN=arts.filter(function(a){return a.status==="published";}).length;
    var seg=el('<div class="seg" style="margin-bottom:8px"><button data-f="all">Все '+arts.length+'</button><button data-f="published">Опубликованные '+pubN+'</button><button data-f="draft">Черновики '+(arts.length-pubN)+'</button></div>');
    pg.appendChild(seg);var list=el('<div class="list"></div>');pg.appendChild(list);
    function draw(){$$("button",seg).forEach(function(b){b.classList.toggle("on",b.dataset.f===listFilter);});
      list.innerHTML=arts.filter(function(a){return listFilter==="all"||a.status===listFilter;}).map(function(a){
        var th=a.cover?' style="background-image:url('+h(a.cover.sm||a.cover.src)+')"':"";
        var row='<a class="row" href="#/edit/'+a.id+'"><div class="th"'+th+'></div><div><h3>'+nb(a.title||"Без заголовка")+'</h3><div class="meta"><span>'+h(a.author&&a.author.name)+'</span><span>'+(a.status==="published"?"Опубликована "+date(a.published_at):"Изменена "+date(a.updated)+" в "+time(a.updated))+'</span>'+(a.reading_min?'<span>'+a.reading_min+' мин чтения</span>':'')+viaTag(a)+'</div></div><span class="st '+(a.status==="published"?"pub":"draft")+'">'+(a.status==="published"?"На сайте":"Черновик")+'</span></a>';
        return '<div class="draft">'+row+(a.status==="published"?pubActs(a):draftActs(a))+'</div>';}).join("")||'<p class="load">Пусто</p>';}
    seg.onclick=function(e){if(e.target.dataset.f){listFilter=e.target.dataset.f;draw();}};
    list.onclick=function(e){var b=e.target.closest("[data-pub]");if(b)draftAction(b,arts,draw);};
    draw();
  }).catch(function(e){toast(e.message,true);});
}
/* кнопки у черновика: «Сайт», «ВК» и «ТГ», каждая делает только своё */
function netBtn(a,n,label){var s=(a.social||{})[n];if(s&&s.queued)return '<button class="btn queued" type="button" data-pub="'+n+'" data-id="'+h(a.id)+'" title="В очереди на отправку с '+date(s.at)+'">'+label+' ⏳</button>';if(s&&s.error)return '<button class="btn err" type="button" data-pub="'+n+'" data-id="'+h(a.id)+'" title="Ошибка: '+h(s.error)+'. Нажмите, чтобы попробовать снова">'+label+' !</button>';return '<button class="btn'+(s?" done":"")+'" type="button" data-pub="'+n+'" data-id="'+h(a.id)+'"'+(s?' title="Уже отправлена '+date(s.at)+'"':"")+'>'+label+(s?" ✓":"")+'</button>';}
var VK_ENABLED=false;
function draftActs(a){
  return '<div class="draft-acts"><span class="draft-acts-l">Опубликовать:</span><button class="btn site" type="button" data-pub="site" data-id="'+h(a.id)+'">Сайт</button>'+(VK_ENABLED?netBtn(a,"vk","ВК"):"")+netBtn(a,"tg","ТГ")+'</div>';
}
/* у статьи, которая уже на сайте, только соцсети */
function pubActs(a){
  return '<div class="draft-acts"><span class="draft-acts-l">Отправить:</span>'+(VK_ENABLED?netBtn(a,"vk","ВК"):"")+netBtn(a,"tg","ТГ")+'</div>';
}
function draftAction(b,arts,draw){
  var id=b.dataset.id,k=b.dataset.pub,a=arts.filter(function(x){return x.id===id;})[0];if(!a)return;
  var box=b.parentNode;$$("button",box).forEach(function(x){x.disabled=true;});
  function done(){$$("button",box).forEach(function(x){x.disabled=false;});}
  if(k==="site"){
    api("POST","/articles/"+id+"/publish",{}).then(function(r){
      a.status="published";a.published_at=r.published_at;a.slug=r.slug;draw();
      toast("Статья на сайте: aktuality.ru/blog/"+r.slug+"/");
    }).catch(function(e){done();toast(e.message,true);});
    return;
  }
  function send(resend){
    api("POST","/articles/"+id+"/social/"+k,resend?{resend:true}:{}).then(function(r){
      if(r.ok&&!r.skipped){a.social=a.social||{};a.social[k]={at:Math.floor(Date.now()/1000),queued:!!r.queued};draw();}else done();
      toast(r.message,!r.ok);
    }).catch(function(e){done();toast(e.message,true);});
  }
  var st=(a.social||{})[k];
  if(k==="tg"&&st&&!st.queued&&!st.error){
    // статья уже уходила в Telegram: спрашиваем, прежде чем ставить её в очередь ещё раз
    confirmBox("Отправить статью в Telegram ещё раз?","Эта статья уже была в Telegram. Если поста в канале больше нет, её можно выложить снова: она выйдет новым постом.","Отправить ещё раз").then(function(yes){
      if(yes)send(true);else done();
    });
    return;
  }
  send(false);
}
function viaTag(a){return a.via==="agent"?'<span class="via">через агента</span>':a.via==="json"?'<span class="via">из JSON</span>':"";}
function newArticle(){api("POST","/articles",{}).then(function(a){go("#/edit/"+a.id);}).catch(function(e){toast(e.message,true);});}

/* ---------- картинки ---------- */
function pickImage(){return new Promise(function(res){var i=document.createElement("input");i.type="file";i.accept="image/jpeg,image/png,image/webp,image/heic";i.onchange=function(){res(i.files[0]||null);};i.click();});}
function drawJpeg(img,w,hh,q){var c=document.createElement("canvas");c.width=w;c.height=hh;var x=c.getContext("2d");x.fillStyle="#fff";x.fillRect(0,0,w,hh);x.drawImage(img,0,0,w,hh);return c.toDataURL("image/jpeg",q);}
// уменьшает картинку до ширины max; если data URL всё равно не влезает в IMG_LIMIT, снижает качество и размер
var IMG_LIMIT=2600000;
function fitJpeg(img,max){
  var w=img.naturalWidth||img.width,hh=img.naturalHeight||img.height;if(w>max){hh=Math.round(hh*max/w);w=max;}
  var out=drawJpeg(img,w,hh,0.9),q=0.9;
  while(out.length>IMG_LIMIT&&(q>0.6||w>1000)){
    if(q>0.6)q=Math.round((q-0.1)*10)/10;else{w=Math.round(w*0.8);hh=Math.round(hh*0.8);}
    out=drawJpeg(img,w,hh,q);
  }
  return out;
}
function shrink(file){return new Promise(function(res,rej){
  var url=URL.createObjectURL(file);var img=new Image();
  img.onload=function(){try{res(fitJpeg(img,2000));}catch(e){rej(new Error("Не получилось открыть картинку. Подойдут JPG, PNG или WebP."));}URL.revokeObjectURL(url);};
  img.onerror=function(){URL.revokeObjectURL(url);rej(new Error("Не получилось открыть картинку. Подойдут JPG, PNG или WebP."));};img.src=url;});}
// встроенная в JSON картинка (data: или голый base64): пережимаем в браузере, как выбранный файл; если браузер её не открыл, отдаём как есть
function shrinkData(data){
  var src=data.indexOf("data:")===0?data:"data:image/jpeg;base64,"+data;
  return new Promise(function(res){var img=new Image();
    img.onload=function(){try{res(fitJpeg(img,2000));}catch(e){res(src);}};
    img.onerror=function(){res(null);};img.src=src;});
}
function uploadImage(kind){return pickImage().then(function(f){if(!f)return null;toast("Загружаем фото…");return shrink(f).then(function(data){return api("POST","/images",{data:data,kind:kind});}).then(function(r){var t=$(".toast");if(t)t.remove();return r;});});}

/* ---------- редактор ---------- */
var TYPES={p:"Текст",h2:"Заголовок",h3:"Подзаголовок",quote:"Цитата",ul:"Список",ol:"Нумерация",img:"Фото",table:"Таблица",faq:"Вопросы",cta:"Призыв",hr:"Разделитель"};
function fqItem(it){var x=el('<div class="fq"><input class="fq-q" placeholder="Вопрос"><div class="fq-a" contenteditable="true" data-ph="Ответ"></div></div>');$(".fq-q",x).value=it.q||"";$(".fq-a",x).innerHTML=it.a||"";return x;}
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
    else if(t==="img"){n=el('<div class="blk img">'+ctl()+'</div>');n.insertBefore(b.src?el('<figure><img alt=""><input class="cap" placeholder="Подпись к фото"><input class="alt-in" placeholder="Что на фото, для поисковиков (alt)"></figure>'):el('<button type="button" class="up" style="width:100%;background:none"><span class="btn dark" style="pointer-events:none">Выбрать фото</span></button>'),n.firstChild);
      if(b.src){$("img",n).src=b.src;$(".cap",n).value=b.caption||"";$(".alt-in",n).value=b.alt||"";}
      n._img=b.src?{src:b.src,sm:b.sm,w:b.w,h:b.h}:null;}
    else if(t==="table"){var hd=b.head&&b.head.length?b.head:null,rw=b.rows&&b.rows.length?b.rows:[["",""],["",""]];var nc=(hd||rw[0]).length;
      n=el('<div class="blk table"><div class="tb-in"><table class="tb"></table></div><div class="tb-acts"><button type="button" class="btn quiet" data-tb="row">+ Строка</button><button type="button" class="btn quiet" data-tb="col">+ Колонка</button><button type="button" class="btn quiet" data-tb="delrow">− Строка</button><button type="button" class="btn quiet" data-tb="delcol">− Колонка</button></div><input class="cap" placeholder="Подпись к таблице">'+ctl()+'</div>');
      var tb=$(".tb",n);tb.innerHTML='<thead><tr>'+(hd||rw[0].map(function(){return "";})).map(function(c){return '<th contenteditable="true">'+c+'</th>';}).join("")+'</tr></thead><tbody>'+rw.map(function(r){return '<tr>'+r.map(function(c){return '<td contenteditable="true">'+c+'</td>';}).join("")+'</tr>';}).join("")+'</tbody>';$(".cap",n).value=b.caption||"";}
    else if(t==="faq"){n=el('<div class="blk faq"><input class="fq-t" placeholder="Заголовок блока"><div class="fq-list"></div><button type="button" class="btn quiet fq-add">+ Вопрос</button>'+ctl()+'</div>');$(".fq-t",n).value=b.title||"Частые вопросы";(b.items&&b.items.length?b.items:[{}]).forEach(function(it){$(".fq-list",n).appendChild(fqItem(it));});}
    else if(t==="cta"){n=el('<div class="blk cta"><input class="ct-t" placeholder="Заголовок призыва"><input class="ct-x" placeholder="Текст, можно оставить пустым"><div class="ct-row"><input class="ct-b" placeholder="Текст кнопки"><input class="ct-u" placeholder="Ссылка кнопки" spellcheck="false"></div>'+ctl()+'</div>');$(".ct-t",n).value=b.title||"";$(".ct-x",n).value=b.text||"";$(".ct-b",n).value=b.button||"Обсудить сайт";$(".ct-u",n).value=b.url||"/#order";}
    else if(t==="hr")n=el('<div class="blk hr" tabindex="0"><hr>'+ctl()+'</div>');
    n.dataset.t=t;return n;}
  (A.blocks||[]).forEach(function(b){bl.appendChild(makeBlock(b));});

  var current=null;
  bl.addEventListener("focusin",function(e){current=e.target.closest(".blk");});
  function addBlock(t,after,data){var n=makeBlock(data||{type:t});var ref=after||current;
    if(ref&&ref.parentNode===bl)ref.after(n);else bl.appendChild(n);
    if(t==="img"&&!(data&&data.src))pickPhoto(n);
    var ce=$(".ce",n)||$(".cap",n)||$(".fq-q",n)||$(".ct-t",n)||n;if(!(t==="img"&&!(data&&data.src)))ce.focus();current=n;changed();return n;}
  function pickPhoto(n){uploadImage("body").then(function(r){if(!r){if(!n._img)n.remove();return;}var m=makeBlock({type:"img",src:r.src,sm:r.sm,w:r.w,h:r.h});n.replaceWith(m);current=m;$(".cap",m).focus();changed();}).catch(function(e){toast(e.message,true);});}
  $("#add").onclick=function(e){var t=e.target.dataset.t;if(t)addBlock(t);};
  bl.addEventListener("click",function(e){var b=e.target.closest("[data-a]"),blk=e.target.closest(".blk");
    if(blk&&blk.dataset.t==="img"&&e.target.closest(".up")){pickPhoto(blk);return;}
    var tbb=e.target.closest("[data-tb]");if(blk&&tbb){var tb=$(".tb",blk),k=tbb.dataset.tb,trs=$$("tr",tb);
      if(k==="row"){var nr=document.createElement("tr");nr.innerHTML=$$("th",tb).map(function(){return '<td contenteditable="true"></td>';}).join("");$("tbody",tb).appendChild(nr);}
      if(k==="col"&&$$("th",tb).length<6)trs.forEach(function(tr,i){var c=document.createElement(i?"td":"th");c.contentEditable="true";tr.appendChild(c);});
      if(k==="delrow"&&$$("tbody tr",tb).length>1)$("tbody",tb).lastElementChild.remove();
      if(k==="delcol"&&$$("th",tb).length>1)trs.forEach(function(tr){tr.lastElementChild.remove();});
      changed();return;}
    if(blk&&e.target.closest(".fq-add")){var q=fqItem({});$(".fq-list",blk).appendChild(q);$(".fq-q",q).focus();changed();return;}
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
      if(t==="img")return n._img?Object.assign({type:"img",caption:$(".cap",n).value},n._img,{alt:$(".alt-in",n).value}):null;
      if(t==="table")return {type:"table",head:$$("th",n).map(function(c){return c.innerHTML;}),rows:$$("tbody tr",n).map(function(tr){return $$("td",tr).map(function(c){return c.innerHTML;});}),caption:$(".cap",n).value};
      if(t==="faq")return {type:"faq",title:$(".fq-t",n).value,items:$$(".fq",n).map(function(x){return {q:$(".fq-q",x).value,a:$(".fq-a",x).innerHTML};})};
      if(t==="cta")return {type:"cta",title:$(".ct-t",n).value,text:$(".ct-x",n).value,button:$(".ct-b",n).value,url:$(".ct-u",n).value};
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
  $("#pv").onclick=function(){api("POST","/preview",collect()).then(function(d){openPreview(d.html);}).catch(function(e){toast(e.message,true);});};
  $("#set").onclick=function(){
    var auto=A.slug||"";var s=el('<div class="shade"><aside class="drawer" role="dialog" aria-label="Настройки статьи"><button class="btn quiet close" data-x>Закрыть</button><h2>Настройки</h2>'+
      '<label class="field"><span>Адрес статьи</span><div class="slugrow"><span>aktuality.ru/blog/</span><input class="inp" id="sl" spellcheck="false" autocapitalize="none"></div><small>Латиница, цифры и&nbsp;дефис. Пустое поле: адрес соберём из&nbsp;заголовка.</small></label>'+
      '<label class="field"><span>Заголовок для поиска <em class="cnt" id="c1"></em></span><input class="inp" id="st" maxlength="120"><small>Если пусто, берём заголовок статьи. Лучше до 60&nbsp;знаков.</small></label>'+
      '<label class="field"><span>Описание для поиска <em class="cnt" id="c2"></em></span><textarea class="inp" id="sd" maxlength="300"></textarea><small>Если пусто, берём вступление. Лучше до 160&nbsp;знаков.</small></label>'+
      '<p style="margin:26px 0 8px;font-weight:600;font-size:14px">Так статью увидят в&nbsp;поиске</p><div class="snip"><div class="u" id="su"></div><div class="t" id="sn"></div><div class="d" id="sdd"></div></div>'+
      '<button class="btn" id="dlj" style="margin:0 0 18px">Скачать JSON</button>'+
      '<p style="color:var(--mute);font-size:14px">Автор: '+h(A.author&&A.author.name)+(A.via==="agent"?", через агента":A.via==="json"?", загружено из&nbsp;JSON":"")+'</p>'+(A.status==="published"?'<button class="btn" id="unp" style="margin:10px 0">Снять с&nbsp;публикации</button><br>':'')+'<button class="btn danger" id="del">Удалить статью</button></aside></div>');
    document.body.appendChild(s);var sl=$("#sl",s),st=$("#st",s),sd=$("#sd",s);sl.value=auto;st.value=A.seo_title||"";sd.value=A.seo_desc||"";
    function upd(){$("#c1",s).textContent=st.value.length;$("#c2",s).textContent=sd.value.length;$("#su",s).textContent="aktuality.ru › blog › "+(sl.value||"…");$("#sn",s).textContent=(st.value||tt.value||"Заголовок статьи")+" — блог Актуалити";$("#sdd",s).textContent=sd.value||ld.value||"Описание появится из вступления.";}
    upd();[sl,st,sd].forEach(function(i){i.addEventListener("input",upd);});
    function close(){var ns=sl.value.trim().toLowerCase().replace(/[^a-z0-9-]+/g,"-").replace(/^-+|-+$/g,"");
      if(ns!==(A.slug||"")||st.value!==(A.seo_title||"")||sd.value!==(A.seo_desc||"")){A.seo_title=st.value;A.seo_desc=sd.value;if(ns!==(A.slug||"")){A.slug=ns;slugTouched=true;}changed();}
      s.remove();}
    s.onclick=function(e){if(e.target===s||e.target.hasAttribute("data-x"))close();};
    $("#dlj",s).onclick=function(){(dirty?save():Promise.resolve()).then(function(){return api("GET","/articles/"+A.id+"/json");}).then(function(d){download(d.filename,JSON.stringify(d.article,null,2));}).catch(function(e){toast(e.message,true);});};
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


/* ---------- общие помощники ---------- */
function openPreview(html){
  var p=el('<div class="pv"><div class="pv-bar"><div class="seg"><button class="on" data-w="pc">Компьютер</button><button data-w="ph">Телефон</button></div><button class="btn" data-x>Закрыть</button></div><iframe title="Предпросмотр"></iframe></div>');
  document.body.appendChild(p);var fr=$("iframe",p);fr.srcdoc=html.replace("<head>",'<head><base href="'+location.origin+'/">');
  p.onclick=function(e){if(e.target.dataset.w){$$(".seg button",p).forEach(function(b){b.classList.toggle("on",b===e.target);});p.classList.toggle("phone",e.target.dataset.w==="ph");}if(e.target.hasAttribute("data-x"))p.remove();};
  document.addEventListener("keydown",function k(e){if(e.key==="Escape"){p.remove();document.removeEventListener("keydown",k);}});
}
function download(name,text){var b=new Blob([text],{type:"application/json"});var u=URL.createObjectURL(b);var a=document.createElement("a");a.href=u;a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(u);},1000);}
function copy(text,btn){var done=function(){var o=btn.textContent;btn.textContent="Скопировано";setTimeout(function(){btn.textContent=o;},1600);};
  if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(text).then(done,function(){toast("Не получилось скопировать, выделите текст вручную",true);});
  else{var t=document.createElement("textarea");t.value=text;document.body.appendChild(t);t.select();try{document.execCommand("copy");done();}catch(e){}t.remove();}}

/* ---------- статья из JSON ---------- */
function importJson(){
  var s=el('<div class="shade"><aside class="drawer wide" role="dialog" aria-label="Статья из JSON"><button class="btn quiet close" data-x>Закрыть</button><h2>Статья из&nbsp;JSON</h2>'+
    '<p class="hint">Загрузите файл .json от&nbsp;агента или вставьте его текст. Статья сохранится черновиком, на&nbsp;сайт она попадёт после кнопки «Опубликовать». Формат описан в&nbsp;<a href="/admin/skill.md" download="aktuality-agent-skill.md">навыке для агента</a>.</p>'+
    '<label class="drop" id="drop"><input type="file" accept=".json,application/json" hidden><b>Выбрать файл</b><span>или перетащите его сюда</span></label>'+
    '<label class="field"><span>Текст JSON</span><textarea class="inp mono" id="js" rows="7" spellcheck="false" placeholder="{ &quot;format&quot;: &quot;aktuality-article/1&quot;, … }"></textarea></label>'+
    '<button class="btn dark" id="chk">Проверить</button><div id="res" aria-live="polite"></div></aside></div>');
  document.body.appendChild(s);
  var ta=$("#js",s),res=$("#res",s),drop=$("#drop",s),inp=$("input",drop),doc=null;
  function close(){s.remove();window.removeEventListener("hashchange",close);}
  window.addEventListener("hashchange",close);
  s.addEventListener("click",function(e){if(e.target===s||e.target.hasAttribute("data-x"))close();});
  s.addEventListener("keydown",function(e){if(e.key==="Escape")close();});
  function readFile(f){if(!f)return;if(f.size>20*1024*1024){toast("Файл больше 20 МБ",true);return;}var r=new FileReader();r.onload=function(){ta.value=r.result;check();};r.readAsText(f,"utf-8");}
  inp.onchange=function(){readFile(inp.files[0]);inp.value="";};
  ["dragenter","dragover"].forEach(function(ev){drop.addEventListener(ev,function(e){e.preventDefault();drop.classList.add("over");});});
  ["dragleave","drop"].forEach(function(ev){drop.addEventListener(ev,function(e){e.preventDefault();drop.classList.remove("over");});});
  drop.addEventListener("drop",function(e){readFile(e.dataTransfer.files[0]);});
  ta.addEventListener("input",function(){doc=null;res.innerHTML="";});
  $("#chk",s).onclick=check;
  function issues(list,cls,title){if(!list||!list.length)return "";return '<div class="iss '+cls+'"><h3>'+title+'</h3><ul>'+list.map(function(x){return '<li><code>'+h(x.path)+'</code> '+nb(x.message)+'</li>';}).join("")+'</ul></div>';}
  // встроенные картинки отправляем по одной, заранее уменьшенными: так ни один запрос не упирается в лимит шлюза
  function embedded(d){
    var imgs=[];if(d&&d.cover&&typeof d.cover==="object"&&typeof d.cover.data==="string"&&d.cover.data)imgs.push({o:d.cover,k:"cover",p:"cover"});
    (d&&Array.isArray(d.body)?d.body:[]).forEach(function(b,i){if(b&&typeof b==="object"&&b.type==="image"&&typeof b.data==="string"&&b.data)imgs.push({o:b,k:"body",p:"body["+i+"]"});});
    return imgs;
  }
  function bigImages(d){
    var imgs=embedded(d);
    if(!imgs.length)return Promise.resolve();
    res.innerHTML='<p class="load" style="padding:20px 0">Загружаем картинки из&nbsp;файла: 0 из&nbsp;'+imgs.length+'…</p>';
    return imgs.reduce(function(p,x,i){return p.then(function(){
      return shrinkData(x.o.data).then(function(data){
        if(data===null){var e=new Error("Картинка не открывается. Подойдут JPG, PNG или WebP.");e.path=x.p;throw e;}
        if(byteLen(JSON.stringify({data:data,kind:x.k}))>MAX_BODY){var e2=new Error("Картинка слишком большая даже после сжатия. Уменьшите её и вставьте в файл снова.");e2.path=x.p;throw e2;}
        return api("POST","/images",{data:data,kind:x.k});
      }).then(function(r){delete x.o.data;x.o.url=r.src;res.innerHTML='<p class="load" style="padding:20px 0">Загружаем картинки из&nbsp;файла: '+(i+1)+' из&nbsp;'+imgs.length+'…</p>';},
        function(e){if(!e.path)e.path=x.p+".data";throw e;});
    });},Promise.resolve());
  }
  function check(){
    var txt=ta.value.trim();if(!txt){res.innerHTML=issues([{path:"файл",message:"пусто: выберите файл или вставьте текст"}],"bad","Нечего проверять");return;}
    var d;try{d=JSON.parse(txt);}catch(e){res.innerHTML=issues([{path:"JSON",message:"файл не читается как JSON. Частые причины: запятая после последнего элемента, комментарии, кавычки «ёлочки» вместо прямых. ("+e.message+")"}],"bad","Не получилось прочитать");return;}
    var b=$("#chk",s);b.disabled=true;
    bigImages(d).then(function(){res.innerHTML='<p class="load" style="padding:20px 0">Проверяем…</p>';return api("POST","/import/check",{article:d});}).then(function(r){b.disabled=false;
      if(!r.ok){doc=null;res.innerHTML=issues(r.errors,"bad","Нужно исправить: "+r.errors.length);return;}
      doc=d;var st=r.stats;
      res.innerHTML='<div class="imp-ok"><p class="k">Файл в&nbsp;порядке</p><h3>'+nb(r.summary.title)+'</h3><p class="m">aktuality.ru/blog/'+h(r.summary.slug)+'/<br>'+st.images+'&nbsp;'+plural(st.images,"картинка","картинки","картинок")+' в&nbsp;тексте · '+r.summary.reading_min+'&nbsp;мин чтения</p>'+
        '<div class="acts-row"><button class="btn" id="ipv">Предпросмотр</button><button class="btn primary" id="mk">Создать черновик</button></div></div>';
      $("#ipv",s).onclick=function(){openPreview(r.html);};
      $("#mk",s).onclick=function(){var m=this;m.disabled=true;m.textContent="Сохраняем картинки и текст…";
        api("POST","/import",{article:doc}).then(function(x){close();toast("Черновик создан");go("#/edit/"+x.article.id);})
        .catch(function(e){m.disabled=false;m.textContent="Создать черновик";if(e.errors)res.insertAdjacentHTML("afterbegin",issues(e.errors,"bad","Не получилось сохранить"));else toast(e.message,true);});};
    }).catch(function(e){b.disabled=false;res.innerHTML=issues([{path:e.path||(e.big?"файл":"сервер"),message:e.message}],"bad","Не получилось проверить");});
  }
}

/* ---------- агент ---------- */
var CLIENTS=[["codex","Codex"],["cursor","Cursor"],["code","Claude Code"],["desktop","Claude Desktop"],["any","Другой клиент"]];
var agentClient="codex";
function snippet(kind,url,tok){var auth="Bearer "+tok;
  if(kind==="codex")return {file:"Файл ~/.codex/config.toml (токен лучше держать в переменной окружения AKTUALITY_TOKEN, подробно в skill.md)",code:'[mcp_servers.aktuality]\nurl = "'+url+'"\nbearer_token_env_var = "AKTUALITY_TOKEN"\n\n# или командой:\n# codex mcp add aktuality --url '+url+' --bearer-token-env-var AKTUALITY_TOKEN'};
  if(kind==="cursor")return {file:"Файл .cursor/mcp.json в проекте или ~/.cursor/mcp.json",code:JSON.stringify({mcpServers:{"aktuality":{url:url,headers:{Authorization:auth}}}},null,2)};
  if(kind==="code")return {file:"Команда в терминале",code:'claude mcp add --transport http aktuality '+url+' --header "Authorization: '+auth+'"'};
  if(kind==="desktop")return {file:"Файл claude_desktop_config.json (Настройки → Developer → Edit Config), нужен Node.js",code:JSON.stringify({mcpServers:{"aktuality":{command:"npx",args:["-y","mcp-remote",url,"--header","Authorization:$"+"{AKT_AUTH}"],env:{AKT_AUTH:auth}}}},null,2)};
  return {file:"Общий mcp.json: подходит клиентам с поддержкой Streamable HTTP",code:JSON.stringify({mcpServers:{"aktuality":{type:"http",url:url,headers:{Authorization:auth}}}},null,2)};}
function viewAgent(){
  document.title="Агент — кабинет Актуалити";
  var pg=shell("ag");
  pg.innerHTML='<div class="ph"><div><h1>Агент</h1><p>Два шага, и&nbsp;ИИ-агент сам пишет статьи в&nbsp;блог черновиками. Подходит Codex и&nbsp;другие агенты. Публикуете вы.</p></div></div><div id="ag"><p class="load">Загружаем…</p></div>';
  api("GET","/agent").then(function(d){drawAgent(d,null);}).catch(function(e){$("#ag").innerHTML='<div class="note">'+h(e.message)+'</div>';});
}
function drawAgent(d,secret){
  var t=d.token,url=d.mcp_url,box=$("#ag");if(!box)return;
  var tokHtml;
  if(secret)tokHtml='<div class="secret"><code id="sec">'+h(secret)+'</code><button class="btn dark" id="cps">Скопировать</button></div><p class="warn">Токен показываем один раз. Сразу передайте его агенту вместе с&nbsp;файлом skill.md: потом в&nbsp;кабинете его не&nbsp;увидеть. Не&nbsp;пересылайте токен в&nbsp;общие чаты.</p>';
  else if(t.active)tokHtml='<p class="tk">Токен выдан '+date(t.created)+', заканчивается на&nbsp;<code>…'+h(t.hint)+'</code>. '+(t.last_used?"Агент заходил "+date(t.last_used)+" в "+time(t.last_used)+".":"Агент ещё не&nbsp;подключался.")+' Потеряли токен? Выпустите новый, старый перестанет работать.</p><div class="acts-row"><button class="btn" id="renew">Выпустить новый</button><button class="btn danger" id="revoke">Отозвать</button></div>';
  else tokHtml='<p class="tk">Токен нужен, чтобы агент подключился к&nbsp;блогу от&nbsp;вашего имени.</p><button class="btn primary" id="mktok">Создать токен</button>';
  box.innerHTML=
    '<section class="ag"><span class="ag-n">1</span><div><h2>Скачайте навык для агента</h2><p>В&nbsp;файле skill.md правила статей, SEO, картинки, формат JSON и&nbsp;инструкция, как агенту подключиться к&nbsp;кабинету: для Codex, Cursor, Claude и&nbsp;других.</p><div class="acts-row"><a class="btn dark" href="/admin/skill.md" download="aktuality-agent-skill.md">Скачать skill.md</a></div></div></section>'+
    '<section class="ag"><span class="ag-n">2</span><div><h2>Создайте токен и&nbsp;отдайте агенту вместе с&nbsp;файлом</h2>'+tokHtml+'<p class="hint">Напишите агенту, например в&nbsp;Codex: «Установи навык из&nbsp;skill.md и&nbsp;подключись к&nbsp;кабинету, вот мой токен». Дальше он всё сделает сам: если нужно что-то нажать или перезапустить, подскажет. Статьи он сохраняет черновиками и&nbsp;присылает ссылку, публикуете вы.</p></div></section>'+
    '<details class="ag-more"><summary>Для ручной настройки</summary><div class="ag-more-in"><p>Адрес сервера блога:</p><div class="secret"><code>'+h(url)+'</code><button class="btn" id="cpu">Скопировать</button></div>'+
      '<div class="seg cl" id="cl">'+CLIENTS.map(function(c){return '<button data-c="'+c[0]+'"'+(c[0]===agentClient?' class="on"':'')+'>'+c[1]+'</button>';}).join("")+'</div><p class="file" id="sf"></p><div class="snip-code"><pre id="sc"></pre><button class="btn" id="cpc">Скопировать</button></div>'+
      '<p>Без MCP: попросите агента собрать статью в&nbsp;файл .json и&nbsp;загрузите его во&nbsp;вкладке «Статьи» кнопкой «Создать из&nbsp;JSON».</p></div></details>';
  function drawSnip(){var sn=snippet(agentClient,url,secret||"ВАШ_ТОКЕН");$("#sf").textContent=sn.file;$("#sc").textContent=sn.code;$$("#cl button").forEach(function(b){b.classList.toggle("on",b.dataset.c===agentClient);});}
  drawSnip();
  $("#cl").onclick=function(e){if(e.target.dataset.c){agentClient=e.target.dataset.c;drawSnip();}};
  $("#cpu").onclick=function(){copy(url,this);};
  $("#cpc").onclick=function(){copy($("#sc").textContent,this);};
  if($("#cps"))$("#cps").onclick=function(){copy(secret,this);};
  function make(){api("POST","/agent/token",{}).then(function(r){drawAgent({token:r.token,mcp_url:r.mcp_url},r.secret);toast("Токен создан");}).catch(function(e){toast(e.message,true);});}
  if($("#mktok"))$("#mktok").onclick=make;
  if($("#renew"))$("#renew").onclick=function(){confirmBox("Выпустить новый токен?","Старый токен сразу перестанет работать. Агенту понадобится новый.","Выпустить").then(function(ok){if(ok)make();});};
  if($("#revoke"))$("#revoke").onclick=function(){confirmBox("Отозвать токен?","Агент больше не сможет подключиться к блогу, пока вы не выпустите новый токен.","Отозвать").then(function(ok){if(!ok)return;api("DELETE","/agent/token").then(function(r){drawAgent({token:r.token,mcp_url:url},null);toast("Токен отозван");}).catch(function(e){toast(e.message,true);});});};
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
var BK="source";
function bkCell(v,status){if(status==="error")return '<span class="bk-err">ошибка</span>';return v===null||v===undefined?'<span class="bk-na">нет данных</span>':num(v);}
function breakdown(b){if(!b||!b.slices)return "";var s=b.slices.filter(function(x){return x.key===BK;})[0]||b.slices[0];
  var head='<style>.bk-wrap{overflow-x:auto}.bk-t{width:100%;border-collapse:collapse;font-size:14px}.bk-t th,.bk-t td{padding:8px 10px;text-align:right;border-bottom:1px solid rgba(0,0,0,.08);white-space:nowrap}.bk-t th:first-child,.bk-t td:first-child{text-align:left}.bk-na{opacity:.55}.bk-err{color:#c0392b}.bk-nolabel td:first-child{opacity:.7}.bk-seg{margin:0 0 12px}.bk-hint{font-size:13px;opacity:.7}<\/style><div class="panel bk" id="bk"><h3>Источники и&nbsp;события</h3><div class="seg bk-seg">'+b.slices.map(function(x){return '<button data-bk="'+x.key+'"'+(x.key===s.key?' class="on"':'')+'>'+h(x.title)+'</button>';}).join("")+'</div>';
  if(s.status==="error")return head+'<div class="note">Ошибка интеграции с&nbsp;Метрикой: '+h(s.error||"")+'</div></div>';
  if(s.status==="empty")return head+'<div class="note">0 визитов за&nbsp;период.</div></div>';
  var miss=b.goals.filter(function(g){return !g.ready;}).map(function(g){return g.key;});
  return head+'<div class="bk-wrap"><table class="bk-t"><thead><tr><th>'+h(s.title)+'</th><th>Визиты</th><th>Отказы</th><th>Открыли демо</th><th>Правки в&nbsp;демо</th><th>Заявки</th><th>Конверсия</th></tr></thead><tbody>'+
    s.rows.map(function(r){return '<tr'+(r.empty?' class="bk-nolabel"':'')+'><td>'+h(r.name)+'</td><td>'+num(r.visits)+'</td><td>'+Math.round(r.bounce)+'%</td><td>'+bkCell(r.demo_open)+'</td><td>'+bkCell(r.demo_change)+'</td><td>'+bkCell(r.leads)+'</td><td>'+(r.conversion===null||r.conversion===undefined?'—':r.conversion+'%')+'</td></tr>';}).join("")+
    '</tbody></table></div>'+(miss.length?'<p class="bk-hint">«Нет данных» — цель ещё не создана в&nbsp;Метрике: '+h(miss.join(", "))+'.</p>':'')+'</div>';}
function bindBreakdown(b){var el=$("#bk");if(!el)return;el.onclick=function(e){var k=e.target.dataset&&e.target.dataset.bk;if(k){BK=k;el.outerHTML=breakdown(b);bindBreakdown(b);}};}
function viewAnalytics(){
  document.title="Аналитика — кабинет Актуалити";
  var pg=shell("an");

  pg.innerHTML='<div class="ph"><div><h1>Аналитика</h1><p id="per">Данные Яндекс Метрики</p></div><div class="seg" id="seg"><button data-d="7">7 дней</button><button data-d="30">30 дней</button><button data-d="90">90 дней</button></div></div><div id="site"><p class="load">Загружаем цифры…</p></div><h2 class="sec">Статьи</h2><div id="arts"><p class="load">Загружаем…</p></div>';
  $$("#seg button").forEach(function(b){b.classList.toggle("on",+b.dataset.d===period);});
  $("#seg").onclick=function(e){if(e.target.dataset.d){period=+e.target.dataset.d;viewAnalytics();}};
  api("GET","/analytics/site?days="+period).then(function(d){var c=d.current,p=d.previous;COMPARE=d.period.compare!==false;
    $("#per").innerHTML="Яндекс Метрика, "+fmtD(d.period.from)+" — "+fmtD(d.period.to)+(d.period.includes_today?" · сегодня неполный день":"");
    if(!c.visits){$("#site").innerHTML='<div class="note">За эти дни визитов нет. Как только на&nbsp;сайт начнут заходить, цифры появятся здесь.</div>';return;}
    $("#site").innerHTML='<div class="kpis"><div class="kpi"><div class="l">Визиты</div><div class="v">'+num(c.visits)+'</div><div class="d">'+delta(c.visits,p.visits)+'</div></div>'+
      '<div class="kpi"><div class="l">Посетители</div><div class="v">'+num(c.users)+'</div><div class="d">'+delta(c.users,p.users)+'</div></div>'+
      '<div class="kpi"><div class="l">Просмотры страниц</div><div class="v">'+num(c.pageviews)+'</div><div class="d">'+delta(c.pageviews,p.pageviews)+'</div></div>'+
      '<div class="kpi"><div class="l">Отказы</div><div class="v">'+Math.round(c.bounce)+'%</div><div class="d">'+delta(c.bounce,p.bounce,true)+'</div></div>'+
      '<div class="kpi"><div class="l">Время на сайте</div><div class="v">'+dur(c.duration)+'</div><div class="d">'+delta(c.duration,p.duration)+'</div></div></div>'+
      '<div class="goals">'+d.goals.map(function(g){var v=c["goal"+g.id]||0;return '<div class="goal"><div class="v">'+num(v)+'</div><div class="l">'+h(g.name)+(COMPARE?' · '+delta(v,p["goal"+g.id]||0):'')+'</div></div>';}).join("")+'</div>'+
      '<div class="chart"><h3>Визиты по&nbsp;дням</h3>'+chart(d.series)+'</div>'+
      '<div class="grid2"><div class="panel"><h3>Откуда приходят</h3>'+bars(d.sources,SRC)+'</div><div class="panel"><h3>Устройства</h3>'+bars(d.devices,DEV)+'</div><div class="panel"><h3>Популярные страницы</h3>'+bars(d.pages.map(function(x){return {name:x.name==="/"?"Главная":x.name,value:x.value};}))+'</div></div>'+breakdown(d.breakdown);bindBreakdown(d.breakdown);
  }).catch(function(e){$("#site").innerHTML='<div class="note">'+(e.code==="no_metrika"?"Метрика пока не подключена к кабинету. Как только доступ появится, здесь будут цифры сайта.":h(e.message))+'</div>';});
  api("GET","/analytics/articles?days="+period).then(function(d){var box=$("#arts");
    if(!d.articles.length){box.innerHTML='<div class="note">Опубликованных статей пока нет. После публикации здесь появятся просмотры, время чтения и&nbsp;источники по&nbsp;каждой статье.</div>';return;}
    box.innerHTML='<div class="tbl"><table class="at"><thead><tr><th>Статья</th><th>Просмотры</th><th>Читатели</th><th>Дочитали</th><th>Время визита</th><th>Откуда пришли</th></tr></thead><tbody>'+d.articles.map(function(a){var s=d.stats[a.slug]||{views:0,users:0,reads:0,duration:0,sources:[]};
      var rd=s.read_rate!=null?Math.round(s.read_rate)+"%":(s.entries?Math.min(100,Math.round(s.reads/s.entries*100))+"%":(s.users?Math.min(100,Math.round((s.read_users||s.reads)/s.users*100))+"%":"—"));
      var src=s.sources.slice(0,2).map(function(x){return tr(SRC,x.name)+" "+x.value;}).join(", ")||"—";
      return '<tr><td>'+nb(a.title)+'<small>'+date(a.published_at)+'</small></td><td data-l="Просмотры">'+num(s.views)+'</td><td data-l="Читатели">'+num(s.users)+'</td><td data-l="Дочитали">'+rd+'</td><td data-l="Время визита">'+(s.entries?dur(s.duration):"—")+'</td><td data-l="Откуда">'+h(src)+'</td></tr>';}).join("")+'</tbody></table></div><p style="color:var(--mute);font-size:14px;margin-top:14px">Дочитали: читатель долистал до&nbsp;конца статьи. Время визита считаем по&nbsp;заходам, которые начались со&nbsp;статьи.</p>';
  }).catch(function(e){$("#arts").innerHTML='<div class="note">'+(e.code==="no_metrika"?"Метрика пока не подключена к кабинету.":h(e.message))+'</div>';});
}
function fmtD(s){var d=new Date(s+"T12:00:00");return d.getDate()+" "+MONTHS[d.getMonth()];}

/* ---------- брифы ---------- */
var SITE_URL="https://aktuality.ru";
function briefsDot(){api("GET","/briefs").then(function(d){var n=d.briefs.filter(function(b){return b.new;}).length;var e=$("#brdot");if(e){e.hidden=!n;e.textContent=n;}}).catch(function(){});}
function dt(ts){return ts?date(ts)+" в "+time(ts):"";}
var BST={empty:"Не заполнен",sent:"Отправлен",updated:"Обновлён"};
function viewBriefs(){
  document.title="Брифы — кабинет Актуалити";
  var pg=shell("br");
  pg.innerHTML='<div class="ph"><div><h1>Брифы</h1><p>Персональные страницы брифов для заказчиков</p></div><div class="ph-acts"><a class="btn primary" href="#/briefs/new">+ Новый бриф</a></div></div><div class="load">Загружаем…</div>';
  api("GET","/briefs").then(function(d){
    $(".load",pg).remove();
    if(!d.briefs.length){pg.appendChild(el('<div class="empty"><p class="big">Брифов пока нет</p><p>Нажмите «Новый бриф», чтобы собрать бриф для клиента.</p></div>'));return;}
    var list=el('<div class="bl"></div>');pg.appendChild(list);
    list.innerHTML=d.briefs.map(function(b){var url=SITE_URL+b.page;
      return '<div class="bi'+(b.new?" new":"")+'"><a class="bi-main" href="#/briefs/'+h(b.slug)+'"><div class="bi-t"><h3>'+nb(b.company)+'</h3>'+(b.new?'<span class="bnew">новый ответ</span>':"")+'</div>'+
        '<div class="meta"><span>'+h(b.project||"")+'</span>'+(b.updated_at?'<span>'+(b.submits>1?"Обновлён ":"Отправлен ")+dt(b.updated_at)+'</span>':"")+(b.contact&&b.contact.name?'<span>'+h(b.contact.name)+'</span>':"")+'</div></a>'+
        '<span class="bst '+b.status+'">'+BST[b.status]+'</span><div class="bi-acts"><a class="btn" href="'+h(url)+'" target="_blank" rel="noopener">Открыть бриф</a><button class="btn" data-copy="'+h(url)+'">Скопировать ссылку</button></div></div>';}).join("");
    $$("[data-copy]",list).forEach(function(b){b.onclick=function(){copy(b.dataset.copy,b);};});
    briefsDot();
  }).catch(function(e){toast(e.message,true);});
}
function fileUrl(slug,id){return api("GET","/briefs/"+slug+"/files/"+id).then(function(d){var bin=atob(d.data);var a=new Uint8Array(bin.length);for(var i=0;i<bin.length;i++)a[i]=bin.charCodeAt(i);return URL.createObjectURL(new Blob([a],{type:d.type}));});}
function ansHtml(f,v,slug){
  if(v==null||v===""||(Array.isArray(v)&&!v.length))return '<span class="none">—</span>';
  if(typeof v==="string")return '<span class="txt">'+nb(v).replace(/\n/g,"<br>")+'</span>';
  if(f.type==="files"||v.every(function(x){return x&&typeof x==="object"&&x.id&&x.kind;}))
    return '<div class="bfiles">'+v.map(function(x){return '<a class="bfile" href="#" data-file="'+h(x.id)+'" data-name="'+h(x.name||"file")+'"><span class="bthumb" data-thumb="'+h(x.id)+'"></span><span>'+h(x.name||"файл")+'</span></a>';}).join("")+'</div>';
  if(f.type==="groups")return '<ol class="bgrp">'+v.map(function(g){return '<li><b>'+nb(g.name||"Без названия")+'</b>'+(g.desc?'<span>'+nb(g.desc)+'</span>':"")+(g.photo?'<small>'+h(g.photo)+'</small>':"")+'</li>';}).join("")+'</ol>';
  if(f.type==="blocks"){var k=0;return '<ol class="bblk">'+v.map(function(b){if(b.on)k++;return '<li class="'+(b.on?"":"off")+'"><i>'+(b.on?k:"")+'</i><span>'+nb(b.name||"")+'</span>'+(b.on?"":'<small>не нужен</small>')+'</li>';}).join("")+'</ol>';}
  if(v.every(function(x){return typeof x==="string";}))return f.type==="list"?'<ul class="blist">'+v.map(function(x){return '<li>'+nb(x)+'</li>';}).join("")+'</ul>':'<div class="btags">'+v.map(function(x){return '<span>'+nb(x)+'</span>';}).join("")+'</div>';
  return '<span class="txt">'+h(JSON.stringify(v))+'</span>';
}
function viewBrief(slug){
  document.title="Бриф — кабинет Актуалити";
  var pg=shell("br");pg.innerHTML='<div class="load">Загружаем…</div>';
  api("GET","/briefs/"+slug).then(function(d){
    var b=d.brief,url=SITE_URL+b.page,A=d.answers||{};
    var known={};var secs=(d.sections&&d.sections.length)?d.sections:[];
    var body="";
    if(b.status==="empty")body='<div class="empty"><p class="big">Заказчик ещё не отправил бриф</p><p>Отправьте ему ссылку на&nbsp;страницу брифа. Когда он&nbsp;нажмёт «Сохранить и&nbsp;отправить», ответы появятся здесь.</p></div>';
    else{
      var used={};
      body=secs.map(function(s,i){var rows=s.fields.map(function(f){used[f.id]=1;return '<div class="ba"><div class="ba-l">'+nb(f.label)+'</div><div class="ba-v">'+ansHtml(f,A[f.id],slug)+'</div></div>';}).join("");
        return '<section class="bs"><div class="bs-h"><span>'+("0"+(i+1)).slice(-2)+'</span><h2>'+nb(s.title)+'</h2></div><div class="bs-b">'+rows+'</div></section>';}).join("");
      var extra=Object.keys(A).filter(function(k){return !used[k];});
      if(extra.length)body+='<section class="bs"><div class="bs-h"><h2>Другие ответы</h2></div><div class="bs-b">'+extra.map(function(k){return '<div class="ba"><div class="ba-l">'+h(k)+'</div><div class="ba-v">'+ansHtml({id:k},A[k],slug)+'</div></div>';}).join("")+'</div></section>';
    }
    var hist=(d.history||[]).length>1?'<p class="bhist">Отправок: '+d.history.length+'. Первая '+dt(d.history[0].at)+', последняя '+dt(d.history[d.history.length-1].at)+'.</p>':"";
    pg.innerHTML='<a class="bback" href="#/briefs">← Все брифы</a><div class="ph bph"><div><h1>'+nb(b.company)+'</h1><p><span class="bst '+b.status+'">'+BST[b.status]+'</span>'+(b.updated_at?' <span>'+(b.submits>1?"обновлён ":"отправлен ")+dt(b.updated_at)+'</span>':"")+'</p></div>'+
      '<div class="ph-acts"><a class="btn" href="'+h(url)+'" target="_blank" rel="noopener">Открыть бриф</a><button class="btn" id="bcopy">Скопировать ссылку</button>'+(b.status!=="empty"?'<button class="btn dark" id="bdl">Скачать JSON</button><button class="btn quiet danger" id="bdel">Очистить ответы</button>':"")+'</div></div>'+
      (b.custom?'<div class="ph-acts bmanage"><a class="btn" href="#/briefs/'+h(slug)+'/edit">Изменить вопросы</a><button class="btn quiet danger" id="bdrop">Удалить бриф</button></div>':"")+'<p class="burl">'+h(url)+'</p>'+hist+'<div class="bview">'+body+'</div>';
    $("#bcopy").onclick=function(){copy(url,this);};
    if($("#bdl"))$("#bdl").onclick=function(){download("brief-"+slug+".json",JSON.stringify({company:b.company,slug:slug,status:b.status,submitted_at:b.submitted_at,updated_at:b.updated_at,history:d.history,sections:d.sections,answers:A},null,2));};
    if($("#bdel"))$("#bdel").onclick=function(){confirmBox("Очистить ответы?","Бриф снова станет «не заполнен», загруженные файлы удалятся.","Очистить").then(function(ok){if(!ok)return;api("DELETE","/briefs/"+slug+"/answers").then(function(){toast("Ответы удалены");viewBrief(slug);}).catch(function(e){toast(e.message,true);});});};
    $$("[data-thumb]").forEach(function(t){fileUrl(slug,t.dataset.thumb).then(function(u){var a=t.parentNode;{var im=new Image();im.onload=function(){t.style.backgroundImage="url("+u+")";};im.src=u;a.href=u;a.download=a.dataset.name;}}).catch(function(){});});
    if($("#bdrop"))$("#bdrop").onclick=function(){confirmBox("Удалить бриф?","Ссылка на бриф перестанет открываться, ответы клиента и загруженные файлы тоже удалятся.","Удалить").then(function(ok){if(!ok)return;api("DELETE","/briefs/"+slug).then(function(){toast("Бриф удалён");go("#/briefs");}).catch(function(e){toast(e.message,true);});});};
    if(b.new)api("POST","/briefs/"+slug+"/seen",{}).then(briefsDot).catch(function(){});
  }).catch(function(e){pg.innerHTML='<div class="note">'+h(e.message)+'</div>';});
}

window.AKT={api:api,shell:shell,el:el,$:$,$$:$$,h:h,toast:toast,confirmBox:confirmBox};
route();
})();
