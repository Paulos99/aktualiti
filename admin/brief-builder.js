/* Конструктор персонального брифа в кабинете: #/briefs/new и #/briefs/<slug>/edit.
   Шаблон вопросов: /brief/template.json (собран из брифа ТД «Синтез», без данных этой компании). */
(function(){
"use strict";
var A=window.AKT;

var KINDS={landing:{name:"Лендинг",p:"лендинг",r:"лендинга",e:"лендинге",d:"лендингу",title:"Бриф на\u00a0лендинг",verb:"спроектируем лендинг"},
  site:{name:"Сайт",p:"сайт",r:"сайта",e:"сайте",d:"сайту",title:"Бриф на\u00a0сайт",verb:"спроектируем сайт"},
  redo:{name:"Доработка",p:"сайт",r:"сайта",e:"сайте",d:"сайту",title:"Бриф на\u00a0доработку сайта",verb:"подготовим доработку сайта"}};
var TYPES={text:"Короткий ответ",textarea:"Развёрнутый ответ",chips:"Выбор из\u00a0вариантов",list:"Список",groups:"Группы",blocks:"Блоки страницы",files:"Файлы"};
var TPL=null;

function nbsp(s){return String(s==null?"":s).replace(/(^|[\s(«„"])(в|во|и|а|с|со|к|ко|о|об|у|на|по|не|из|за|от|до|для|но|что|как|при|же|ли|бы|мы) /gi,"$1$2\u00a0");}
function fill(s,k,company){var K=KINDS[k]||KINDS.landing;return String(s==null?"":s).replace(/\{П\}/g,K.p).replace(/\{Пр\}/g,K.r).replace(/\{Пе\}/g,K.e).replace(/\{Пд\}/g,K.d).replace(/\{К\}/g,company||"вашей компании");}
function clone(o){return JSON.parse(JSON.stringify(o));}
function pad(n){return (n<10?"0":"")+n;}

function eachText(B,fn){
  ["title","intro"].forEach(function(k){if(B[k])B[k]=fn(B[k]);});
  B.sections.forEach(function(s){["title","lead"].forEach(function(k){if(s[k])s[k]=fn(s[k]);});
    s.fields.forEach(function(f){["label","hint","placeholder"].forEach(function(k){if(f[k])f[k]=fn(f[k]);});
      if(f.options)f.options=f.options.map(fn);});});
}
function fromTemplate(t){
  var B={company:"",site:"",contact_name:"",contact:"",kind:"landing",title:t.title,intro:t.intro,
    sections:t.sections.map(function(s){var x=clone(s);x.on=true;x.fields.forEach(function(f){f.on=true;});return x;})};
  eachText(B,function(v){return fill(v,"landing","{К}");});
  return B;
}
/* При смене типа проекта меняем слово «лендинг/сайт» в текстах, которые менеджер не переписывал. */
function reword(B,from,to){
  var a=KINDS[from],b=KINDS[to];
  eachText(B,function(v){
    v=v.split(a.verb).join(b.verb);
    return v.replace(/(^|[^а-яё])(лендинг|сайт)(ами|ах|ам|ов|ом|ой|а|у|е)?(?![а-яё])/gi,function(m,pre,w,end){
      var lw=w.toLowerCase();if(lw!==a.p&&!(from==="redo"&&lw==="сайт"))return m;
      var form=end==="а"||end==="ов"?b.r:(end==="е"||end==="ах"?b.e:(end==="у"||end==="ам"?b.d:b.p));
      if(w[0]!==lw[0])form=form[0].toUpperCase()+form.slice(1);
      return pre+form+(end&&form===b.p?end:"");
    });
  });
  if(from==="redo"&&B.title.indexOf("доработку")>=0)B.title=b.title;
  if(to==="redo")B.title=b.title;
}

/* ---------- значения «для проверки» ---------- */
function prefillText(f){var p=f.prefill;if(p==null)return "";
  if(typeof p==="string")return p;
  if(f.type==="groups")return p.map(function(g){return g.name+(g.desc?" — "+g.desc:"");}).join("\n");
  if(f.type==="blocks")return p.map(function(b){return (b.on?"":"- ")+b.name;}).join("\n");
  return p.join("\n");}
function setPrefill(f,txt){var lines=txt.split("\n").map(function(x){return x.trim();}).filter(Boolean);
  if(f.type==="groups")f.prefill=lines.map(function(l){var i=l.indexOf(" — ");return i<0?{name:l,desc:""}:{name:l.slice(0,i).trim(),desc:l.slice(i+3).trim()};});
  else if(f.type==="blocks")f.prefill=lines.map(function(l){var off=/^-\s*/.test(l);return {name:l.replace(/^-\s*/,""),on:!off};});
  else if(f.type==="list"||f.type==="chips")f.prefill=lines;
  else f.prefill=txt.trim();
  if(!lines.length){delete f.prefill;delete f.prefill_note;}
}
function hasPrefill(f){var p=f.prefill;return p!=null&&(typeof p==="string"?!!p.trim():p.length>0);}

function buildConfig(B){
  var k=B.kind,company=B.company.trim();
  var cfg={company:nbsp(company),project:KINDS[k].name,title:nbsp(fill(B.title,k,company)),intro:nbsp(fill(B.intro,k,company)),sections:[]};
  var anyPre=false;
  B.sections.forEach(function(s){if(!s.on)return;var fs=s.fields.filter(function(f){return f.on;});if(!fs.length)return;
    var sec={id:s.id,title:nbsp(fill(s.title,k,company)),fields:fs.map(function(f){var x=clone(f);delete x.on;
      ["label","hint","placeholder"].forEach(function(key){if(x[key])x[key]=nbsp(fill(x[key],k,company));});
      if(x.options)x.options=x.options.map(function(o){return nbsp(fill(o,k,company));});
      if(x.prefill){if(typeof x.prefill==="string")x.prefill=nbsp(x.prefill);else x.prefill=x.prefill.map(function(v){return typeof v==="string"?nbsp(v):v;});}
      if(hasPrefill(x))anyPre=true;return x;})};
    if(s.lead)sec.lead=nbsp(fill(s.lead,k,company));
    cfg.sections.push(sec);});
  if(anyPre)cfg.source_note="Часть ответов мы\u00a0заполнили заранее"+(B.site.trim()?" по\u00a0вашему сайту "+B.site.trim().replace(/^https?:\/\//,"").replace(/\/$/,""):"")+". Такие места отмечены «проверьте»: подтвердите их\u00a0или поправьте.";
  var st=clone(B);cfg.builder={site:B.site.trim(),contact_name:B.contact_name.trim(),contact:B.contact.trim(),kind:k,state:st};
  return cfg;
}

function applyContact(B){
  var name=B.contact_name.trim(),c=B.contact.trim();if(!name&&!c)return;
  B.sections.forEach(function(s){s.fields.forEach(function(f){
    if(f.id==="contact_name"&&name&&!hasPrefill(f)){f.prefill=name;f.prefill_note=true;}
    if(!c)return;
    var id=/@/.test(c)&&!/^@/.test(c)&&/\./.test(c)?"contact_email":(/^@|t\.me/i.test(c)?"contact_tg":(/\d{5,}/.test(c.replace(/\D/g,""))?"contact_phone":null));
    if(id&&f.id===id&&!hasPrefill(f)){f.prefill=c;f.prefill_note=true;}
  });});
}

/* ---------- экран ---------- */
function view(slug){
  var edit=!!slug;
  document.title=(edit?"Правка брифа":"Новый бриф")+" — кабинет Актуалити";
  var pg=A.shell("br");
  pg.innerHTML='<a class="bback" href="#/briefs">← Все брифы</a><div class="ph"><div><h1>'+(edit?"Правка брифа":"Новый бриф")+'</h1><p>Заполните данные клиента, выберите вопросы и&nbsp;нажмите «'+(edit?"Сохранить":"Создать")+'». Ссылка на&nbsp;бриф заработает сразу.</p></div></div><div class="load">Загружаем…</div>';
  var tplP=TPL?Promise.resolve(TPL):fetch("/brief/template.json",{cache:"no-cache"}).then(function(r){if(!r.ok)throw new Error("Шаблон брифа не\u00a0загрузился");return r.json();}).then(function(t){TPL=t;return t;});
  var cfgP=edit?A.api("GET","/briefs/"+slug+"/config"):Promise.resolve(null);
  Promise.all([tplP,cfgP]).then(function(r){
    var B;
    if(edit){var c=r[1];B=c.builder&&c.builder.state&&c.builder.state.sections?c.builder.state:fromConfig(c);}
    else B=fromTemplate(r[0]);
    A.$(".load",pg).remove();draw(pg,B,slug);
  }).catch(function(e){var l=A.$(".load",pg);if(l)l.textContent=e.message;});
}
function fromConfig(c){
  var b=c.builder||{};
  return {company:c.company,site:b.site||"",contact_name:b.contact_name||"",contact:b.contact||"",kind:b.kind||"landing",title:c.title,intro:c.intro,
    sections:c.sections.map(function(s){var x=clone(s);x.on=true;x.fields.forEach(function(f){f.on=true;});return x;})};
}

function draw(pg,B,slug){
  var edit=!!slug,h=A.h;
  var box=A.el('<div class="bld"></div>');pg.appendChild(box);
  function kinds(){return '<div class="bkinds" role="radiogroup" aria-label="Тип проекта">'+Object.keys(KINDS).map(function(k){return '<button type="button" class="bkind'+(B.kind===k?" on":"")+'" data-kind="'+k+'" role="radio" aria-checked="'+(B.kind===k)+'">'+KINDS[k].name+'</button>';}).join("")+'</div>';}
  function fieldHtml(s,f,si,fi){
    var locked=f.id==="contact_name";
    var pf=f.type!=="files";
    var multi=f.type==="list"||f.type==="groups"||f.type==="blocks"||f.type==="textarea";
    return '<div class="bf'+(f.on?"":" off")+'" data-si="'+si+'" data-fi="'+fi+'">'+
      '<label class="bsw"><input type="checkbox" data-fon'+(f.on?" checked":"")+(locked?" disabled":"")+'><span></span></label>'+
      '<div class="bf-b"><div class="bf-top"><input class="bf-label" data-flabel value="'+h(f.label)+'" aria-label="Вопрос">'+'<span class="bf-type">'+TYPES[f.type]+(f.custom?", свой":"")+'</span>'+
      (f.custom?'<button type="button" class="bx" data-fdel aria-label="Удалить вопрос">×</button>':"")+'</div>'+
      '<div class="bf-ed"><label>Подсказка под вопросом<textarea class="inp" rows="2" data-fhint placeholder="Можно оставить пустой">'+h(f.hint||"")+'</textarea></label>'+
      (pf?'<label>'+(f.type==="chips"?"Отмеченные заранее варианты, по&nbsp;одному в&nbsp;строке":(multi?"Ответ, заполненный заранее"+(f.type==="groups"?": группа — описание":"")+(f.type==="blocks"?": по&nbsp;одному в&nbsp;строке, «-» в&nbsp;начале снимает отметку":""):"Ответ, заполненный заранее"))+
        (multi?'<textarea class="inp" rows="'+(f.type==="groups"||f.type==="blocks"?4:2)+'" data-fpre>':'<input class="inp" data-fpre value="')+(multi?h(prefillText(f))+"</textarea>":h(prefillText(f))+'">')+'</label>':"")+
      (f.type==="chips"?'<label>Варианты ответа, по&nbsp;одному в&nbsp;строке<textarea class="inp" rows="3" data-fopts>'+h((f.options||[]).join("\n"))+'</textarea></label>':"")+
      '</div></div></div>';
  }
  function secHtml(s,si){
    var n=s.fields.filter(function(f){return f.on;}).length;
    return '<section class="bsec'+(s.on?"":" off")+'" data-si="'+si+'">'+
      '<div class="bsec-h"><label class="bsw"><input type="checkbox" data-son'+(s.on?" checked":"")+'><span></span></label>'+
      '<span class="bsec-n">'+pad(si+1)+'</span><input class="bsec-t" data-stitle value="'+h(s.title)+'" aria-label="Название раздела">'+
      '<span class="bsec-c">'+n+' из&nbsp;'+s.fields.length+'</span><button type="button" class="bsec-x" data-open aria-expanded="false">Настроить</button></div>'+
      '<div class="bsec-b" hidden><label class="bl-lead">Описание раздела<input class="inp" data-slead value="'+h(s.lead||"")+'"></label>'+
      s.fields.map(function(f,fi){return fieldHtml(s,f,si,fi);}).join("")+
      '<div class="badd"><input class="inp" data-newq placeholder="Свой вопрос"><select class="inp" data-newt aria-label="Тип ответа"><option value="text">Короткий ответ</option><option value="textarea">Развёрнутый ответ</option><option value="list">Список</option><option value="chips">Выбор из&nbsp;вариантов</option></select><button type="button" class="btn" data-addq>+ Добавить вопрос</button></div>'+
      '</div></section>';
  }
  function render(){
    var open={};A.$$(".bsec",box).forEach(function(x){open[x.dataset.si]=!A.$(".bsec-b",x).hidden;});
    box.innerHTML='<div class="bcard"><div class="bgrid">'+
      '<label>Название компании<input class="inp" id="bc-company" value="'+h(B.company)+'" placeholder="Например: ООО «Ромашка»"></label>'+
      '<label>Сайт клиента<input class="inp" id="bc-site" value="'+h(B.site)+'" placeholder="example.ru" inputmode="url"></label>'+
      '<label>Контактное лицо<input class="inp" id="bc-cname" value="'+h(B.contact_name)+'" placeholder="Имя"></label>'+
      '<label>Его телефон, почта или Telegram<input class="inp" id="bc-contact" value="'+h(B.contact)+'" placeholder="+7…, mail@… или @…"></label>'+
      '</div><div class="bkind-l">Тип проекта</div>'+kinds()+
      '<details class="bmore"><summary>Заголовок и&nbsp;приветствие на&nbsp;странице брифа</summary>'+
      '<label>Заголовок<input class="inp" data-btitle value="'+h(B.title)+'"></label>'+
      '<label>Приветствие<textarea class="inp" rows="4" data-bintro>'+h(B.intro)+'</textarea></label>'+
      '<p class="bnote">Вместо {К} на&nbsp;странице брифа будет название компании. Можно написать свой текст.</p></details></div>'+
      '<div class="bsecs-h"><h2>Разделы и&nbsp;вопросы</h2><p>Снимите отметку, чтобы убрать раздел или вопрос. Нажмите «Настроить», чтобы поправить подсказки и&nbsp;ответы, заполненные заранее.</p></div>'+
      '<div class="bsecs">'+B.sections.map(secHtml).join("")+'</div>'+
      '<div class="bfoot"><button type="button" class="btn primary" id="bcreate">'+(edit?"Сохранить":"Создать бриф")+'</button><a class="btn" href="'+(edit?"#/briefs/"+slug:"#/briefs")+'">Отмена</a><span class="berr" id="berr"></span></div>';
    Object.keys(open).forEach(function(si){if(open[si]){var x=A.$('.bsec[data-si="'+si+'"]',box);if(x){A.$(".bsec-b",x).hidden=false;A.$("[data-open]",x).setAttribute("aria-expanded","true");A.$("[data-open]",x).textContent="Свернуть";}}});
    bind();
  }
  function sync(){
    B.company=A.$("#bc-company",box).value;B.site=A.$("#bc-site",box).value;B.contact_name=A.$("#bc-cname",box).value;B.contact=A.$("#bc-contact",box).value;
    B.title=A.$("[data-btitle]",box).value;B.intro=A.$("[data-bintro]",box).value;
  }
  function F(t){var d=t.closest(".bf");return B.sections[+d.dataset.si].fields[+d.dataset.fi];}
  function bind(){
    A.$$("[data-kind]",box).forEach(function(b){b.onclick=function(){sync();var k=b.dataset.kind;if(k!==B.kind){reword(B,B.kind,k);B.kind=k;}render();};});
    A.$$(".bsec",box).forEach(function(x){var si=+x.dataset.si,s=B.sections[si];
      A.$("[data-open]",x).onclick=function(){var b=A.$(".bsec-b",x);b.hidden=!b.hidden;this.setAttribute("aria-expanded",!b.hidden);this.textContent=b.hidden?"Настроить":"Свернуть";};
      A.$("[data-son]",x).onchange=function(){s.on=this.checked;x.classList.toggle("off",!s.on);};
      A.$("[data-stitle]",x).oninput=function(){s.title=this.value;};
      A.$("[data-slead]",x).oninput=function(){s.lead=this.value;};
      A.$("[data-addq]",x).onclick=function(){
        var inp=A.$("[data-newq]",x),lab=inp.value.trim();if(!lab){inp.focus();return;}
        var t=A.$("[data-newt]",x).value,id="q"+Date.now().toString(36);
        var f={id:id,type:t,label:lab,on:true,custom:true};if(t==="chips"){f.options=[];f.multi=true;}
        if(t==="list")f.add="Добавить";
        s.fields.push(f);render();var n=A.$('.bf[data-si="'+si+'"][data-fi="'+(s.fields.length-1)+'"] .bf-label',box);if(n)n.focus();
      };
    });
    A.$$(".bf",box).forEach(function(d){
      var f=F(d);
      A.$("[data-fon]",d).onchange=function(){f.on=this.checked;d.classList.toggle("off",!f.on);var x=d.closest(".bsec"),s=B.sections[+x.dataset.si];A.$(".bsec-c",x).textContent=s.fields.filter(function(q){return q.on;}).length+" из "+s.fields.length;};
      A.$("[data-flabel]",d).oninput=function(){f.label=this.value;};
      A.$("[data-fhint]",d).oninput=function(){f.hint=this.value;};
      var p=A.$("[data-fpre]",d);if(p)p.oninput=function(){setPrefill(f,this.value);if(hasPrefill(f))f.prefill_note=true;};
      var o=A.$("[data-fopts]",d);if(o)o.oninput=function(){f.options=this.value.split("\n").map(function(v){return v.trim();}).filter(Boolean);};
      var del=A.$("[data-fdel]",d);if(del)del.onclick=function(){var s=B.sections[+d.dataset.si];s.fields.splice(+d.dataset.fi,1);render();};
    });
    A.$("#bcreate",box).onclick=function(){
      sync();var err=A.$("#berr",box);err.textContent="";
      if(!B.company.trim()){err.textContent="Укажите название компании";A.$("#bc-company",box).focus();return;}
      applyContact(B);
      var cfg=buildConfig(B);
      if(!cfg.sections.length){err.textContent="Оставьте хотя бы один раздел с вопросами";return;}
      var btn=this;btn.disabled=true;btn.textContent=edit?"Сохраняем…":"Создаём…";
      (edit?A.api("PUT","/briefs/"+slug+"/config",cfg):A.api("POST","/briefs",cfg)).then(function(d){
        A.toast(edit?"Бриф сохранён":"Бриф создан");location.hash="#/briefs/"+d.brief.slug;
      }).catch(function(e){btn.disabled=false;btn.textContent=edit?"Сохранить":"Создать бриф";err.textContent=e.message;});
    };
  }
  render();
}
window.AKT.briefBuilder=view;
})();
