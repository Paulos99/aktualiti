(function(){
"use strict";
/* Рендер брифа по конфигу /brief/<slug>/config.json (формат aktuality-brief/1).
   Типы полей: text, textarea, chips (multi), list, groups, blocks, files. */
var API = location.hostname === "localhost" ? "/api" : "https://d5d1betb4qraln5a5q1e.g3ab4gln.apigw.yandexcloud.net";
var app = document.getElementById("app");
var SLUG = (location.pathname.match(/\/brief\/([a-z0-9-]{3,61})\/?/) || [])[1];
var CFG = null, A = {}, META = {submitted:false};
var LS = "akt_brief_" + SLUG;
var LOGO = '<svg viewBox="0 0 257 224" aria-hidden="true"><g transform="translate(-127 -146)"><path fill="currentColor" d="M234 146H278L384 370H351L330 321H308L255 209L179 370H127Z"/><path fill="#f06151" d="M215 321H329L351 370H190Z"/></g></svg>';

function h(s){return String(s==null?"":s).replace(/[&<>"']/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});}
function nb(s){return h(s).replace(/(^|[\s(«„"])(в|во|и|а|с|со|к|ко|о|об|у|на|по|не|из|за|от|до|для|но|что|как|при|же|ли|бы|мы) /gi,"$1$2\u00a0");}
function $(s,r){return (r||document).querySelector(s);}
function $$(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s));}
function pad(n){return (n<10?"0":"")+n;}

function load(){try{var d=JSON.parse(localStorage.getItem(LS)||"null");if(d&&d.answers){A=d.answers;META.submitted=!!d.submitted;META.at=d.at;}}catch(e){}}
var saveT;
function save(){clearTimeout(saveT);saveT=setTimeout(function(){try{localStorage.setItem(LS,JSON.stringify({answers:A,submitted:META.submitted,at:META.at}));}catch(e){}
  var s=$("#saved");if(s)s.textContent="Сохранено в\u00a0браузере";},300);var s=$("#saved");if(s)s.textContent="Сохраняем…";}

function fields(){var out=[];CFG.sections.forEach(function(s){s.fields.forEach(function(f){out.push(f);});});return out;}
function isFilled(f){var v=A[f.id];if(v==null)return false;if(typeof v==="string")return !!v.trim();
  if(Array.isArray(v))return v.some(function(x){return typeof x==="string"?!!x.trim():(x&&(x.name||x.id));});return false;}
function initPrefill(){fields().forEach(function(f){if(A[f.id]!==undefined||f.prefill===undefined)return;
  if(f.type==="groups")A[f.id]=f.prefill.map(function(g){return {name:g.name,desc:g.desc||"",photo:""};});
  else if(f.type==="blocks")A[f.id]=f.prefill.map(function(b){return {name:b.name,on:!!b.on};});
  else A[f.id]=JSON.parse(JSON.stringify(f.prefill));});}

/* ---------- разметка полей ---------- */
function checkNote(f){return f.prefill_note?'<span class="chk">проверьте</span>':"";}
function label(f){return '<div class="fl"><span>'+nb(f.label)+'</span>'+checkNote(f)+(f.required?'<span class="req">обязательно</span>':"")+'</div>'+(f.hint?'<p class="fh">'+nb(f.hint)+'</p>':"");}
function chips(f){var v=A[f.id];var sel=f.multi?(Array.isArray(v)?v:[]):[v];
  var opts=(f.options||[]).slice();sel.forEach(function(x){if(x&&opts.indexOf(x)<0)opts.push(x);});
  return '<div class="chips" data-chips="'+f.id+'" data-multi="'+(f.multi?1:0)+'" role="group">'+opts.map(function(o){
    return '<button type="button" class="chip'+(sel.indexOf(o)>=0?" on":"")+'" data-v="'+h(o)+'" aria-pressed="'+(sel.indexOf(o)>=0)+'">'+nb(o)+'</button>';}).join("")+
    '<button type="button" class="chip add" data-other>+ свой вариант</button></div>';}
function listRows(f){var v=Array.isArray(A[f.id])?A[f.id]:[];
  return '<div class="rows" data-list="'+f.id+'">'+v.map(function(x,i){return '<div class="row"><input class="inp" data-i="'+i+'" value="'+h(x)+'" placeholder="Напишите коротко"><button type="button" class="ic del" data-del="'+i+'" aria-label="Убрать">×</button></div>';}).join("")+
    '</div><button type="button" class="more" data-add="'+f.id+'">+ '+h(f.add||"Добавить")+'</button>';}
function moveBtns(i,n){return '<div class="mv"><button type="button" class="ic" data-up="'+i+'" aria-label="Выше"'+(i===0?" disabled":"")+'>↑</button><button type="button" class="ic" data-down="'+i+'" aria-label="Ниже"'+(i===n-1?" disabled":"")+'>↓</button><button type="button" class="ic del" data-del="'+i+'" aria-label="Убрать">×</button></div>';}
function groups(f){var v=Array.isArray(A[f.id])?A[f.id]:[];var po=f.photo_options||["Есть фото","Нужно сделать фото","Без фото"];
  return '<div class="groups" data-groups="'+f.id+'">'+v.map(function(g,i){return '<div class="grp"><div class="grp-n"><span class="num">'+pad(i+1)+'</span><textarea class="inp gn" rows="1" data-i="'+i+'" data-k="name" placeholder="Название группы">'+h(g.name)+'</textarea></div>'+moveBtns(i,v.length)+
    '<textarea class="inp gd" data-i="'+i+'" data-k="desc" rows="2" placeholder="Что входит в\u00a0группу, пара слов">'+h(g.desc)+'</textarea>'+
    '<div class="chips sm" data-gphoto="'+i+'">'+po.map(function(o){return '<button type="button" class="chip'+(g.photo===o?" on":"")+'" data-v="'+h(o)+'">'+nb(o)+'</button>';}).join("")+'</div></div>';}).join("")+
    '</div><button type="button" class="more" data-gadd="'+f.id+'">+ '+h(f.add||"Добавить группу")+'</button>';}
function blocks(f){var v=Array.isArray(A[f.id])?A[f.id]:[];
  return '<div class="blocks" data-blocks="'+f.id+'">'+v.map(function(b,i){return '<div class="blk'+(b.on?"":" off")+'"><button type="button" class="sw" role="switch" aria-checked="'+(!!b.on)+'" data-tog="'+i+'"><i></i></button><span class="num">'+pad(i+1)+'</span>'+
    '<input class="inp bn" data-i="'+i+'" value="'+h(b.name)+'">'+moveBtns(i,v.length)+'</div>';}).join("")+
    '</div><button type="button" class="more" data-badd="'+f.id+'">+ '+h(f.add||"Добавить блок")+'</button>';}
function files(f){var v=Array.isArray(A[f.id])?A[f.id]:[];
  return '<div class="files" data-files="'+f.id+'">'+v.map(function(x,i){return '<div class="file"><span class="fi">'+(x.kind==="svg"?"SVG":"IMG")+'</span><span class="fn">'+h(x.name||"файл")+'</span><button type="button" class="ic del" data-fdel="'+i+'" aria-label="Убрать файл">×</button></div>';}).join("")+
    '</div><label class="upload"><input type="file" hidden multiple data-up="'+f.id+'" accept="'+(f.accept==="image+svg"?"image/*,.svg,image/svg+xml":"image/jpeg,image/png,image/webp,image/heic")+'"><span>Загрузить '+(f.accept==="image+svg"?"файл":"фото")+'</span></label><span class="upst" data-upst="'+f.id+'"></span>';}
function field(f){
  var inner="";
  if(f.type==="chips")inner=chips(f);
  else if(f.type==="list")inner=listRows(f);
  else if(f.type==="groups")inner=groups(f);
  else if(f.type==="blocks")inner=blocks(f);
  else if(f.type==="files")inner=files(f);
  else if(f.type==="textarea")inner='<textarea class="inp" data-f="'+f.id+'" rows="3" placeholder="'+h(f.placeholder||"")+'">'+h(typeof A[f.id]==="string"?A[f.id]:"")+'</textarea>';
  else inner='<input class="inp" data-f="'+f.id+'" value="'+h(typeof A[f.id]==="string"?A[f.id]:"")+'" placeholder="'+h(f.placeholder||"")+'"'+(f.autocomplete?' autocomplete="'+f.autocomplete+'"':"")+(f.inputmode?' inputmode="'+f.inputmode+'"':"")+'>';
  return '<div class="fld" data-fld="'+f.id+'" data-type="'+f.type+'">'+label(f)+inner+'<p class="fe" data-err="'+f.id+'"></p></div>';
}
function rerender(id){var f=fields().filter(function(x){return x.id===id;})[0];var box=$('[data-fld="'+id+'"]');if(!f||!box)return;
  var tmp=document.createElement("div");tmp.innerHTML=field(f);box.replaceWith(tmp.firstElementChild);wire($('[data-fld="'+id+'"]'));progress();}

/* ---------- страница ---------- */
function render(){
  document.title="Бриф для "+CFG.company.replace(/\u00a0/g," ")+" — Актуалити";
  var n=CFG.sections.length;
  app.innerHTML='<header class="hero"><div class="wrap"><div class="top"><a class="logo" href="/" aria-label="Актуалити">'+LOGO+'<span>АКТУАЛИТИ</span></a><span class="who">Бриф для '+nb(CFG.company)+'</span></div>'+
    '<div class="hero-in"><p class="eyebrow">'+nb(CFG.project||"Бриф")+'</p><h1>'+nb(CFG.title||"Бриф")+'<br><span>для '+nb(CFG.company)+'</span></h1><p class="intro">'+nb(CFG.intro)+'</p>'+
    (CFG.source_note?'<p class="src">'+nb(CFG.source_note)+'</p>':"")+
    '<a class="btn" href="#s-'+CFG.sections[0].id+'" id="start">'+(META.submitted?"Посмотреть и\u00a0дополнить ответы":"Начать заполнение")+'</a></div></div></header>'+
    '<div class="prog" id="progbar"><div class="wrap"><div class="prog-t"><span id="progtxt"></span><span id="saved"></span></div><div class="prog-l"><i id="progl"></i></div>'+
    '<nav class="snav" id="snav" aria-label="Разделы брифа">'+CFG.sections.map(function(s,i){return '<a href="#s-'+s.id+'" data-nav="'+s.id+'"><b>'+pad(i+1)+'</b>'+nb(s.title)+'</a>';}).join("")+'</nav></div></div>'+
    '<main class="wrap form">'+CFG.sections.map(function(s,i){return '<section class="sec" id="s-'+s.id+'" data-sec="'+s.id+'"><div class="sec-h"><span class="sec-n">'+pad(i+1)+' <i>/ '+pad(n)+'</i></span><h2>'+nb(s.title)+'</h2>'+(s.lead?'<p>'+nb(s.lead)+'</p>':"")+'</div><div class="sec-b">'+s.fields.map(field).join("")+'</div></section>';}).join("")+
    '<div class="hp" aria-hidden="true"><label>Сайт<input type="text" id="website" name="website" tabindex="-1" autocomplete="off"></label></div>'+
    '<section class="send"><div><h2>'+(META.submitted?"Отправить обновлённый бриф":"Сохранить и\u00a0отправить")+'</h2><p>Бриф придёт нам в\u00a0кабинет. Если что-то вспомните позже, откройте эту страницу снова, поправьте ответы и\u00a0отправьте ещё раз.</p>'+
    '<p class="need">Для отправки нужны ваше имя и\u00a0телефон, почта или Telegram.</p><p class="serr" id="serr" role="alert"></p></div><button class="btn big" id="send" type="button">'+(META.submitted?"Отправить обновления":"Сохранить и\u00a0отправить")+'</button></section></main>'+
    '<footer class="foot"><div class="wrap"><span>Актуалити · сайты для бизнеса</span><a href="https://aktuality.ru">aktuality.ru</a></div></footer>';
  wire(app);progress();spy();
  $("#send").onclick=send;
  $("#start").onclick=function(e){e.preventDefault();var t=$("#s-"+CFG.sections[0].id);window.scrollTo({top:t.getBoundingClientRect().top+scrollY-($("#progbar").offsetHeight+12),behavior:"smooth"});};
  $$("#snav a").forEach(function(a){a.onclick=function(e){e.preventDefault();var t=$(a.getAttribute("href"));window.scrollTo({top:t.getBoundingClientRect().top+scrollY-($("#progbar").offsetHeight+12),behavior:"smooth"});};});
}

function wire(root){
  $$("[data-f]",root).forEach(function(i){i.oninput=function(){A[i.dataset.f]=i.value;autosize(i);save();progress();clearErr(i.dataset.f);};autosize(i);});
  $$("[data-chips]",root).forEach(function(c){var id=c.dataset.chips,multi=c.dataset.multi==="1";
    $$(".chip",c).forEach(function(b){
      if(b.hasAttribute("data-other")){b.onclick=function(){var inp=document.createElement("input");inp.className="chip-in";inp.placeholder="Свой вариант";b.replaceWith(inp);inp.focus();
        var done=function(){var v=inp.value.trim();if(v){if(multi){var a=Array.isArray(A[id])?A[id]:[];if(a.indexOf(v)<0)a.push(v);A[id]=a;}else A[id]=v;save();}rerender(id);};
        inp.onblur=done;inp.onkeydown=function(e){if(e.key==="Enter"){e.preventDefault();inp.blur();}if(e.key==="Escape"){inp.value="";inp.blur();}};};return;}
      b.onclick=function(){var v=b.dataset.v;if(multi){var a=Array.isArray(A[id])?A[id].slice():[];var k=a.indexOf(v);if(k>=0)a.splice(k,1);else a.push(v);A[id]=a;}else A[id]=A[id]===v?"":v;
        save();rerender(id);};});});
  $$("[data-list]",root).forEach(function(c){var id=c.dataset.list;
    $$("input",c).forEach(function(i){i.oninput=function(){A[id][+i.dataset.i]=i.value;save();progress();};});
    $$("[data-del]",c).forEach(function(b){b.onclick=function(){A[id].splice(+b.dataset.del,1);save();rerender(id);};});});
  $$("[data-add]",root).forEach(function(b){b.onclick=function(){var id=b.dataset.add;if(!Array.isArray(A[id]))A[id]=[];A[id].push("");save();rerender(id);var ins=$$('[data-list="'+id+'"] input');if(ins.length)ins[ins.length-1].focus();};});
  $$("[data-groups]",root).forEach(function(c){var id=c.dataset.groups;
    $$("[data-k]",c).forEach(function(i){i.oninput=function(){A[id][+i.dataset.i][i.dataset.k]=i.value.replace(/\n/g," ");autosize(i);save();progress();};i.onkeydown=function(e){if(e.key==="Enter")e.preventDefault();};autosize(i);});
    $$("[data-gphoto]",c).forEach(function(p){$$(".chip",p).forEach(function(b){b.onclick=function(){var g=A[id][+p.dataset.gphoto];g.photo=g.photo===b.dataset.v?"":b.dataset.v;save();rerender(id);};});});
    order(c,id);});
  $$("[data-gadd]",root).forEach(function(b){b.onclick=function(){var id=b.dataset.gadd;if(!Array.isArray(A[id]))A[id]=[];A[id].push({name:"",desc:"",photo:""});save();rerender(id);var ins=$$('[data-groups="'+id+'"] .gn');if(ins.length)ins[ins.length-1].focus();};});
  $$("[data-blocks]",root).forEach(function(c){var id=c.dataset.blocks;
    $$("[data-tog]",c).forEach(function(b){b.onclick=function(){var x=A[id][+b.dataset.tog];x.on=!x.on;save();rerender(id);};});
    $$(".bn",c).forEach(function(i){i.oninput=function(){A[id][+i.dataset.i].name=i.value;save();};});
    order(c,id);});
  $$("[data-badd]",root).forEach(function(b){b.onclick=function(){var id=b.dataset.badd;if(!Array.isArray(A[id]))A[id]=[];A[id].push({name:"",on:true});save();rerender(id);var ins=$$('[data-blocks="'+id+'"] .bn');if(ins.length)ins[ins.length-1].focus();};});
  $$("[data-files]",root).forEach(function(c){var id=c.dataset.files;$$("[data-fdel]",c).forEach(function(b){b.onclick=function(){A[id].splice(+b.dataset.fdel,1);save();rerender(id);};});});
  $$("[data-up]",root).forEach(function(i){i.onchange=function(){upload(i.dataset.up,Array.prototype.slice.call(i.files));};});
}
function order(c,id){
  $$("[data-del]",c).forEach(function(b){b.onclick=function(){A[id].splice(+b.dataset.del,1);save();rerender(id);};});
  $$("[data-up]",c).forEach(function(b){b.onclick=function(){var i=+b.dataset.up;if(i>0){var t=A[id][i-1];A[id][i-1]=A[id][i];A[id][i]=t;save();rerender(id);}};});
  $$("[data-down]",c).forEach(function(b){b.onclick=function(){var i=+b.dataset.down;if(i<A[id].length-1){var t=A[id][i+1];A[id][i+1]=A[id][i];A[id][i]=t;save();rerender(id);}};});
}
function autosize(t){if(t.tagName!=="TEXTAREA")return;t.style.height="auto";t.style.height=(t.scrollHeight+2)+"px";}

/* ---------- загрузка файлов ---------- */
function readFile(f){return new Promise(function(res,rej){
  if(/svg/i.test(f.type)||/\.svg$/i.test(f.name)){if(f.size>2*1024*1024)return rej(new Error("SVG больше 2 МБ"));var r=new FileReader();r.onload=function(){res(r.result);};r.onerror=function(){rej(new Error("Не получилось прочитать файл"));};r.readAsDataURL(f);return;}
  var url=URL.createObjectURL(f),img=new Image();
  img.onload=function(){var max=2200,w=img.naturalWidth,hh=img.naturalHeight;if(w>max){hh=Math.round(hh*max/w);w=max;}if(hh>max){w=Math.round(w*max/hh);hh=max;}
    var c=document.createElement("canvas");c.width=w;c.height=hh;var x=c.getContext("2d");var png=/png|webp/i.test(f.type);if(!png){x.fillStyle="#fff";x.fillRect(0,0,w,hh);}x.drawImage(img,0,0,w,hh);URL.revokeObjectURL(url);
    res(png?c.toDataURL("image/png"):c.toDataURL("image/jpeg",0.9));};
  img.onerror=function(){URL.revokeObjectURL(url);rej(new Error("Не получилось открыть «"+f.name+"». Подойдут JPG, PNG, WebP или SVG."));};img.src=url;});}
function upload(id,list){if(!list.length)return;var f=fields().filter(function(x){return x.id===id;})[0];if(!Array.isArray(A[id]))A[id]=[];
  var st=function(t){var e=$('[data-upst="'+id+'"]');if(e)e.textContent=t;};
  var max=(f&&f.max)||20;
  (function next(k){if(k>=list.length){st("");save();rerender(id);return;}
    if(A[id].length>=max){st("Можно загрузить не\u00a0больше "+max+" файлов");save();rerender(id);return;}
    st("Загружаем "+(k+1)+" из "+list.length+"…");
    readFile(list[k]).then(function(data){return fetch(API+"/public/briefs/"+SLUG+"/file",{method:"POST",headers:{"Content-Type":"application/json","X-Akt":"1"},body:JSON.stringify({data:data,name:list[k].name})});})
    .then(function(r){return r.json().then(function(d){if(!r.ok)throw new Error(d.error||"Не получилось загрузить файл");return d;});})
    .then(function(d){A[id].push({id:d.id,name:d.name||list[k].name,kind:d.kind});next(k+1);})
    .catch(function(e){st(e.message||"Нет связи с\u00a0сервером");next(k+1);});})(0);}

/* ---------- прогресс ---------- */
function secFilled(s){return s.fields.some(isFilled);}
function progress(){var n=CFG.sections.length,done=CFG.sections.filter(secFilled).length;
  var t=$("#progtxt");if(t)t.textContent="Заполнено "+done+" из "+n+" разделов";var l=$("#progl");if(l)l.style.width=(done/n*100)+"%";
  CFG.sections.forEach(function(s){var a=$('[data-nav="'+s.id+'"]');if(a)a.classList.toggle("done",secFilled(s));});}
function spy(){if(!("IntersectionObserver" in window))return;var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){var id=e.target.dataset.sec;
  $$("#snav a").forEach(function(a){var on=a.dataset.nav===id;a.classList.toggle("cur",on);if(on&&a.parentNode.scrollWidth>a.parentNode.clientWidth){a.parentNode.scrollTo({left:a.offsetLeft-a.parentNode.offsetLeft-20,behavior:"smooth"});}});}});},{rootMargin:"-30% 0px -60% 0px"});
  $$(".sec").forEach(function(s){io.observe(s);});}

/* ---------- отправка ---------- */
function clearErr(id){var e=$('[data-err="'+id+'"]');if(e)e.textContent="";var b=$('[data-fld="'+id+'"]');if(b)b.classList.remove("bad");}
function setErr(id,msg){var e=$('[data-err="'+id+'"]');if(e)e.textContent=msg;var b=$('[data-fld="'+id+'"]');if(b)b.classList.add("bad");}
function gotoField(id){var b=$('[data-fld="'+id+'"]');if(!b)return;window.scrollTo({top:b.getBoundingClientRect().top+scrollY-($("#progbar").offsetHeight+24),behavior:"smooth"});var i=$("input,textarea",b);if(i)setTimeout(function(){i.focus({preventScroll:true});},500);}
function cleanAnswers(){var out={};Object.keys(A).forEach(function(k){var v=A[k];
  if(typeof v==="string"){if(v.trim())out[k]=v.trim();}
  else if(Array.isArray(v)){var a=v.filter(function(x){return typeof x==="string"?!!x.trim():(x&&(x.name||x.id));}).map(function(x){return typeof x==="string"?x.trim():x;});if(a.length)out[k]=a;}});return out;}
function send(){
  var btn=$("#send");$("#serr").textContent="";
  var name=(A.contact_name||"").trim(),ph=(A.contact_phone||"").trim(),em=(A.contact_email||"").trim(),tg=(A.contact_tg||"").trim();
  var bad=null;if(!name){setErr("contact_name","Напишите, как к\u00a0вам обращаться");bad=bad||"contact_name";}
  if(!ph&&!em&&!tg){setErr("contact_phone","Оставьте телефон, почту или Telegram");bad=bad||"contact_phone";}
  if(em&&!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(em)){setErr("contact_email","Проверьте адрес почты");bad=bad||"contact_email";}
  if(bad){$("#serr").textContent="Проверьте контакт для связи в\u00a0разделе «Проект и\u00a0связь».";gotoField(bad);return;}
  btn.disabled=true;btn.textContent="Отправляем…";
  var body={answers:cleanAnswers(),website:($("#website")||{}).value||"",sections:CFG.sections.map(function(s){return {id:s.id,title:s.title,fields:s.fields.map(function(f){return {id:f.id,label:f.label,type:f.type};})};})};
  fetch(API+"/public/briefs/"+SLUG,{method:"POST",headers:{"Content-Type":"application/json","X-Akt":"1"},body:JSON.stringify(body)})
  .then(function(r){return r.json().catch(function(){return {};}).then(function(d){if(!r.ok){var e=new Error(d.error||"Сервер не\u00a0ответил, попробуйте ещё раз");e.field=d.field;throw e;}return d;});})
  .then(function(d){META.submitted=true;META.at=d.at;try{localStorage.setItem(LS,JSON.stringify({answers:A,submitted:true,at:d.at}));}catch(e){}success(d.updated);})
  .catch(function(e){btn.disabled=false;btn.textContent=META.submitted?"Отправить обновления":"Сохранить и\u00a0отправить";$("#serr").textContent=e.message||"Нет связи с\u00a0сервером. Проверьте интернет и\u00a0попробуйте ещё раз.";if(e.field)gotoField(e.field);});
}
function success(updated){
  document.body.classList.add("done-page");
  app.innerHTML='<section class="ok"><div class="wrap"><a class="logo" href="/">'+LOGO+'<span>АКТУАЛИТИ</span></a><div class="ok-in"><p class="eyebrow">'+nb(CFG.company)+'</p><h1>'+(updated?"Обновления<br>получили":"Спасибо,<br>бриф у\u00a0нас")+'</h1>'+
    '<p class="intro">Мы\u00a0изучим ответы и\u00a0свяжемся с\u00a0вами, чтобы обсудить лендинг. Если захотите что-то дополнить, вернитесь на\u00a0эту страницу: ответы сохранены, их\u00a0можно поправить и\u00a0отправить снова.</p>'+
    '<div class="ok-acts"><button class="btn" id="back" type="button">Вернуться к\u00a0ответам</button><a class="lnk" href="/">Сайт Актуалити</a></div></div></div></section>';
  window.scrollTo(0,0);
  $("#back").onclick=function(){document.body.classList.remove("done-page");render();};
}

if(!SLUG){app.innerHTML='<p class="boot">Бриф не\u00a0найден</p>';return;}
fetch("config.json",{cache:"no-cache"}).then(function(r){if(!r.ok)throw new Error();return r.json();},function(){throw new Error();})
  .catch(function(){return fetch(API+"/public/briefs/"+SLUG+"/config",{cache:"no-cache"}).then(function(r){if(!r.ok){var e=new Error();e.none=r.status===404;throw e;}return r.json();});})
  .then(function(c){CFG=c;load();initPrefill();render();
  fetch(API+"/public/briefs/"+SLUG).then(function(r){return r.ok?r.json():null;}).then(function(d){if(d&&d.submitted&&!META.submitted){META.submitted=true;var s=$("#start");if(s)s.textContent="Посмотреть и\u00a0дополнить ответы";var b=$("#send");if(b)b.textContent="Отправить обновления";}}).catch(function(){});
}).catch(function(err){app.innerHTML='<p class="boot">'+(err&&err.none?'Такого брифа нет или ссылка устарела.':'Бриф не\u00a0загрузился. Обновите страницу.</p>');});
})();
