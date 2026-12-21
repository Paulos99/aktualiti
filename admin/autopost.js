/* Вкладка «Автопостинг»: посты, карусели и видео для Telegram и ВК. Публикация только после согласования. */
(function(){
"use strict";
var A=window.AKT, api=A.api, el=A.el, $=A.$, $$=A.$$, h=A.h, toast=A.toast, confirmBox=A.confirmBox;
var KIND={post:"Пост",carousel:"Карусель",video:"Видео"};
var ST={draft:"Черновик",approved:"Согласован",queued:"В очереди",partial:"Опубликован частично",published:"Опубликован"};
var VK_ENABLED=false, NETS=VK_ENABLED?["tg","vk"]:["tg"];
var WHERE={tg:"в Telegram",vk:"во ВК"};
var NET={tg:"Telegram",vk:"ВК"};
var filter="all", cache={}, urls={};

function dt(ts){if(!ts)return "";var d=new Date(ts*1000);return d.toLocaleDateString("ru-RU",{day:"numeric",month:"long"})+", "+("0"+d.getHours()).slice(-2)+":"+("0"+d.getMinutes()).slice(-2);}
function nets(t){return (t||[]).map(function(n){return NET[n];}).join(" и ")||"";}
function sentNets(p){return NETS.filter(function(n){return p.results&&p.results[n]&&p.results[n].ok;});}
function queuedNets(p){return NETS.filter(function(n){return p.results&&p.results[n]&&p.results[n].queued;});}
function mediaUrl(id){
  if(urls[id])return Promise.resolve(urls[id]);
  return api("GET","/social/media/"+id).then(function(d){
    var bin=atob(d.data),a=new Uint8Array(bin.length);for(var i=0;i<bin.length;i++)a[i]=bin.charCodeAt(i);
    urls[id]=URL.createObjectURL(new Blob([a],{type:d.type}));return urls[id];
  });
}
function fillMedia(root){
  $$("[data-mid]",root).forEach(function(n){
    mediaUrl(n.dataset.mid).then(function(u){n.src=u;}).catch(function(){});
  });
}
function statusLine(s){
  var n=s&&s.nets||{};
  return NETS.map(function(k){var x=n[k]||{};
    return '<span class="ap-net'+(x.ok?" ok":"")+'">'+NET[k]+": "+(x.ok?"подключён":"не подключён")+'</span>';}).join("")+
    (s&&s.dry_run?'<span class="ap-net">сухой режим: ничего не отправляется</span>':"");
}

/* ---------- список ---------- */
function viewList(){
  document.title="Автопостинг — кабинет Актуалити";
  var pg=A.shell("ap");
  pg.innerHTML='<div class="ph"><div><h1>Автопостинг</h1><p>Посты, карусели и&nbsp;видео для '+(VK_ENABLED?'Telegram и&nbsp;ВК':'Telegram')+'. На&nbsp;сайте они не&nbsp;появляются.</p></div>'+
    '<div class="ph-acts ap-new"><button class="btn primary" data-kind="post">+ Пост</button><button class="btn" data-kind="carousel">+ Карусель</button><button class="btn" data-kind="video">+ Видео</button></div></div>'+
    '<div class="ap-status" id="aps"><span class="ap-net">Проверяем подключения…</span><button class="btn quiet" id="chk">Проверить доступ</button></div><div class="load">Загружаем…</div>';
  $$(".ap-new button",pg).forEach(function(b){b.onclick=function(){b.disabled=true;api("POST","/social/posts",{kind:b.dataset.kind}).then(function(p){location.hash="#/autopost/"+p.id;}).catch(function(e){b.disabled=false;toast(e.message,true);});};});
  $("#chk",pg).onclick=function(){var b=this;b.disabled=true;api("POST","/social/check",{}).then(function(d){
    $("#aps",pg).innerHTML=NETS.map(function(k){var x=d[k]||{};return '<span class="ap-net'+(x.ok?" ok":"")+'">'+NET[k]+": "+h(x.text||"")+'</span>';}).join("")+'<button class="btn quiet" id="chk">Проверить доступ</button>';
    $("#chk",pg).onclick=b.onclick;}).catch(function(e){toast(e.message,true);b.disabled=false;});};
  api("GET","/social/posts").then(function(d){
    $(".load",pg).remove();
    $("#aps",pg).innerHTML=statusLine(d.status)+'<button class="btn quiet" id="chk2">Проверить доступ</button>';
    $("#chk2",pg).onclick=function(){$("#chk",pg)&&$("#chk",pg).click();};
    var posts=d.posts;posts.forEach(function(p){cache[p.id]=p;});
    if(!posts.length){pg.appendChild(el('<div class="empty"><p class="big">Материалов пока нет</p><p>Создайте пост, карусель или&nbsp;видео, согласуйте его и&nbsp;опубликуйте '+(VK_ENABLED?'в&nbsp;Telegram, ВК или&nbsp;сразу в&nbsp;оба':'в&nbsp;Telegram')+'.</p></div>'));return;}
    var cnt=function(s){return posts.filter(function(p){return s==="all"||p.status===s||(s==="approved"&&p.status==="queued")||(s==="published"&&p.status==="partial");}).length;};
    var seg=el('<div class="seg" style="margin-bottom:8px">'+[["all","Все"],["draft","Черновики"],["approved","Согласованные"],["published","Опубликованные"]].map(function(x){return '<button data-f="'+x[0]+'">'+x[1]+' '+cnt(x[0])+'</button>';}).join("")+'</div>');
    pg.appendChild(seg);
    var list=el('<div class="ap-list"></div>');pg.appendChild(list);
    function draw(){
      $$("button",seg).forEach(function(b){b.classList.toggle("on",b.dataset.f===filter);});
      var rows=posts.filter(function(p){return filter==="all"||p.status===filter||(filter==="approved"&&p.status==="queued")||(filter==="published"&&p.status==="partial");});
      list.innerHTML=rows.length?rows.map(function(p){
        var m=(p.media||[])[0],th=m?(m.type==="image"?'<img data-mid="'+h(m.id)+'" alt="">':'<span class="ap-vid">видео</span>'):"";
        var res=NETS.filter(function(n){return p.results&&p.results[n]&&p.results[n].ok&&p.results[n].url;}).map(function(n){return '<a href="'+h(p.results[n].url)+'" target="_blank" rel="noopener">'+NET[n]+'</a>';}).join(" ");
        return '<a class="ap-row" href="#/autopost/'+h(p.id)+'"><span class="ap-th">'+th+'</span><span class="ap-main"><b>'+h(p.title||firstLine(p.text)||"Без названия")+'</b>'+
          '<span class="meta"><span>'+KIND[p.kind]+'</span>'+(sentNets(p).length?'<span>'+h(nets(sentNets(p)))+'</span>':"")+((p.media||[]).length>1?'<span>'+p.media.length+' фото</span>':"")+'<span>'+dt(p.updated)+'</span>'+(res?'<span>'+res+'</span>':"")+'</span></span>'+
          '<span class="bst ap-'+p.status+'">'+ST[p.status]+'</span></a>';}).join(""):'<p class="note">Здесь пока пусто</p>';
      fillMedia(list);
    }
    seg.onclick=function(e){var b=e.target.closest("button");if(!b)return;filter=b.dataset.f;draw();};
    draw();
  }).catch(function(e){var l=$(".load",pg);if(l)l.outerHTML='<div class="note">'+h(e.message)+'</div>';});
}
function firstLine(t){t=(t||"").trim().split("\n")[0];return t.length>80?t.slice(0,80)+"…":t;}

/* ---------- редактор ---------- */
function viewEdit(id){
  document.title="Материал — кабинет Актуалити";
  var pg=A.shell("ap");
  pg.innerHTML='<p class="load">Загружаем…</p>';
  api("GET","/social/posts/"+id).then(function(p){editor(pg,p);}).catch(function(e){pg.innerHTML='<div class="note">'+h(e.message)+'</div>';});
}
function editor(pg,P){
  pg.innerHTML='<a class="bback" href="#/autopost">← Все материалы</a><div class="ap-edit">'+
    '<div class="ap-form"><div class="ap-head"><span class="bst ap-'+P.status+'" id="pst">'+ST[P.status]+'</span></div>'+
    '<div class="field"><span>Что публикуем</span><div class="seg" id="kind">'+["post","carousel","video"].map(function(k){return '<button type="button" data-k="'+k+'">'+KIND[k]+'</button>';}).join("")+'</div></div>'+
    '<label class="field"><span>Название</span><input class="inp" id="ti" maxlength="200" placeholder="Чтобы найти материал в списке"><small>Видно только в&nbsp;кабинете.</small></label>'+
    '<label class="field"><span>Текст</span><textarea class="inp" id="tx" rows="8" placeholder="Текст поста"></textarea><small id="cnt"></small></label>'+
    '<div class="field"><span id="ml">Файлы</span><div class="ap-media" id="md"></div><label class="drop" id="drop"><b>Добавить файл</b><span id="dh"></span><input type="file" id="fi" hidden></label></div>'+
    '<div class="ap-pub" id="pub"></div>'+
    '<div class="ap-acts" id="acts"></div><div class="ap-res" id="res"></div></div>'+
    '<aside class="ap-prev"><span class="ap-prev-h">Так увидят подписчики</span><div id="pv"></div></aside></div>';
  $("#ti",pg).value=P.title||"";$("[id=tx]",pg).value=P.text||"";
  var media=(P.media||[]).slice();

  function ro(){return P.status!=="draft";}
  function drawKind(){
    $$("#kind button",pg).forEach(function(b){b.classList.toggle("on",b.dataset.k===P.kind);b.disabled=ro();});
    $("#dh",pg).textContent=P.kind==="video"?"MP4 или WebM до 48 МБ":P.kind==="carousel"?"От 2 до 10 картинок, JPG, PNG или WebP":"Одна картинка, если нужна";
    $("#fi",pg).accept=P.kind==="video"?"video/mp4,video/webm":"image/jpeg,image/png,image/webp";
    $("#fi",pg).multiple=P.kind==="carousel";
    $("#ml",pg).textContent=P.kind==="video"?"Видео":P.kind==="carousel"?"Картинки карусели":"Картинка";
  }
  function drawMedia(){
    $("#md",pg).innerHTML=media.map(function(m,i){return '<div class="ap-m">'+(m.type==="image"?'<img data-mid="'+h(m.id)+'" alt="">':'<video data-mid="'+h(m.id)+'" controls preload="metadata"></video>')+
      (ro()?"":'<div class="ap-m-a">'+(P.kind==="carousel"&&i>0?'<button type="button" data-mv="-1" data-i="'+i+'" aria-label="Левее">←</button>':"")+(P.kind==="carousel"&&i<media.length-1?'<button type="button" data-mv="1" data-i="'+i+'" aria-label="Правее">→</button>':"")+'<button type="button" data-rm="'+i+'" aria-label="Убрать">×</button></div>')+'</div>';}).join("");
    $("#drop",pg).hidden=ro()||(P.kind==="post"&&media.length>=1)||(P.kind==="video"&&media.length>=1)||media.length>=10;
    fillMedia($("#md",pg));
  }
  function drawActs(){
    $("#pst",pg).className="bst ap-"+P.status;$("#pst",pg).textContent=ST[P.status];
    var a=$("#acts",pg),b="";
    if(P.status==="draft")b='<button class="btn" id="sv">Сохранить</button><button class="btn primary" id="ap">Согласовать</button><button class="btn quiet danger" id="dl">Удалить</button>';
    else if(P.status==="approved")b='<button class="btn" id="un">Вернуть в черновики</button><button class="btn quiet danger" id="dl">Удалить</button>';
    a.innerHTML=b;
    ["ti","tx"].forEach(function(i){$("#"+i,pg).disabled=ro();});
    if($("#sv",pg))$("#sv",pg).onclick=function(){save().then(function(){toast("Сохранено");}).catch(function(){});};
    if($("#ap",pg))$("#ap",pg).onclick=function(){save().then(function(){return api("POST","/social/posts/"+P.id+"/approve",{});}).then(function(p){P=p;toast(VK_ENABLED?"Материал согласован. Теперь выберите, куда его опубликовать.":"Материал согласован. Теперь его можно опубликовать в Telegram.");drawAll();}).catch(function(e){toast(e.message,true);});};
    if($("#un",pg))$("#un",pg).onclick=function(){api("POST","/social/posts/"+P.id+"/unapprove",{}).then(function(p){P=p;drawAll();}).catch(function(e){toast(e.message,true);});};
    if($("#dl",pg))$("#dl",pg).onclick=function(){confirmBox("Удалить материал?","Он пропадёт из автопостинга вместе с файлами.","Удалить").then(function(ok){if(!ok)return;api("DELETE","/social/posts/"+P.id).then(function(){toast("Материал удалён");location.hash="#/autopost";}).catch(function(e){toast(e.message,true);});});};
    drawPub();
  }
  function drawPub(){
    var box=$("#pub",pg),sent=sentNets(P),q=queuedNets(P),left=NETS.filter(function(n){return sent.indexOf(n)<0&&q.indexOf(n)<0;});
    if(P.status==="draft"){
      box.innerHTML='<div class="field"><span>Публикация</span><p class="ap-hint">Сначала согласуйте материал. После согласования здесь '+(VK_ENABLED?'можно будет выбрать Telegram, ВК или&nbsp;обе площадки':'появится кнопка публикации в&nbsp;Telegram')+'.</p></div>';
      return;
    }
    var done=sent.length?'<ul class="ap-sent">'+sent.map(function(n){var x=P.results[n];return '<li>'+NET[n]+": опубликовано "+dt(x.at)+(x.dry?' <span class="ap-dry">(пробный режим, на&nbsp;площадку ничего не&nbsp;ушло)</span>':"")+(x.url?' · <a href="'+h(x.url)+'" target="_blank" rel="noopener">открыть</a>':"")+'</li>';}).join("")+'</ul>':"";
    var qbox=q.length?'<div class="ap-queue"><p class="ap-hint">В&nbsp;очереди на&nbsp;отправку '+q.map(function(n){return WHERE[n];}).join(" и&nbsp;")+' — пост появится в&nbsp;канале в&nbsp;течение 1–2&nbsp;минут.</p><button class="btn quiet" type="button" id="apref">Обновить статус</button></div>':"";
    var appr=P.approved_via==="chat"&&P.approved_by?'<p class="ap-hint">Согласовано в&nbsp;чате'+(P.approved_by.name?', владелец токена агента: '+h(P.approved_by.name):"")+'.</p>':"";
    var btns="";
    if(left.length===2)btns='<button class="btn primary" data-send="tg">В&nbsp;Telegram</button><button class="btn primary" data-send="vk">Во&nbsp;ВК</button><button class="btn dark" data-send="tg,vk">В&nbsp;Telegram и&nbsp;ВК</button>';
    else if(left.length===1)btns='<button class="btn primary" data-send="'+left[0]+'">'+(left[0]==="tg"?"В&nbsp;Telegram":"Во&nbsp;ВК")+'</button>';
    box.innerHTML='<div class="field"><span>'+(left.length&&VK_ENABLED?"Куда опубликовать":"Публикация")+'</span>'+appr+done+qbox+(btns?'<div class="ap-acts ap-send">'+btns+'</div><small>Повторная отправка на&nbsp;ту&nbsp;же площадку второй пост не&nbsp;создаёт.</small>':(q.length?'':'<p class="ap-done">'+(VK_ENABLED?"Материал опубликован в&nbsp;Telegram и&nbsp;во&nbsp;ВК.":"Материал опубликован в&nbsp;Telegram.")+'</p>'))+'</div>';
    if($("#apref",box))$("#apref",box).onclick=function(){var b=this;b.disabled=true;api("GET","/social/posts/"+P.id).then(function(p){P=p;drawAll();}).catch(function(e){toast(e.message,true);b.disabled=false;});};
    $$("[data-send]",box).forEach(function(b){b.onclick=function(){
      var ns=b.dataset.send.split(","),label=ns.length===2?"в Telegram и во ВК":WHERE[ns[0]];
      confirmBox("Опубликовать?","Материал уйдёт "+label+".","Опубликовать").then(function(ok){if(!ok)return;
        $$("[data-send]",box).forEach(function(x){x.disabled=true;});b.textContent="Публикуем…";
        api("POST","/social/posts/"+P.id+"/publish",{nets:ns}).then(function(p){var info=p.publish||{};delete p.publish;P=p;drawAll();
          if(info.failed&&info.failed.length)toast("Не вышло: "+info.failed.map(function(n){return NET[n]+" — "+((P.results[n]||{}).error||"ошибка");}).join("; "),true);
          else if(info.queued&&info.queued.length)toast("Поставлено в очередь на отправку "+WHERE[info.queued[0]]+" — появится в канале в течение 1–2 минут");
          else if(info.sent&&info.sent.length)toast((info.dry?"Пробный режим: материал отмечен как опубликованный ":"Опубликовано ")+(info.sent.length===2?"в Telegram и во ВК":WHERE[info.sent[0]])+(info.dry?", на площадку ничего не ушло":""));
          else toast("Материал уже был "+(ns.length===2?"в Telegram и во ВК":WHERE[ns[0]])+", второй пост не создаём");
        }).catch(function(e){toast(e.message,true);drawPub();});});};});
  }
  function drawRes(){
    var r=P.results||{},ks=NETS.filter(function(n){return r[n]&&!r[n].ok&&r[n].error;});
    $("#res",pg).innerHTML=ks.length?'<ul>'+ks.map(function(n){return '<li class="bad">'+NET[n]+": "+h(r[n].error||"ошибка")+'</li>';}).join("")+'</ul>':"";
  }
  function drawPrev(){
    var t=$("#tx",pg).value;
    var mm=media.map(function(m){return m.type==="image"?'<img data-mid="'+h(m.id)+'" alt="">':'<video data-mid="'+h(m.id)+'" muted preload="metadata"></video>';}).join("");
    $("#pv",pg).innerHTML=NETS.map(function(n){return '<div class="ap-card"><span class="ap-card-n">'+NET[n]+'</span>'+(mm?'<div class="ap-card-m'+(media.length>1?" grid":"")+'">'+mm+'</div>':"")+'<div class="ap-card-t">'+(t?h(t).replace(/\n/g,"<br>"):'<span class="faint">Текст поста</span>')+'</div></div>';}).join("");
    var lim=P.kind==="post"&&!media.length?4096:1024;
    $("#cnt",pg).textContent=t.length+" из "+lim+" знаков для Telegram"+(lim===1024?" с картинкой или видео":"");
    fillMedia($("#pv",pg));
  }
  function drawAll(){drawKind();drawMedia();drawActs();drawRes();drawPrev();}
  function collect(){return {kind:P.kind,title:$("#ti",pg).value,text:$("#tx",pg).value,media:media.map(function(m){return m.id;}),
};}
  function save(){if(ro())return Promise.resolve(P);return api("PUT","/social/posts/"+P.id,collect()).then(function(p){P=p;drawActs();return p;}).catch(function(e){toast(e.message,true);throw e;});}

  $("#ti",pg).oninput=$("#tx",pg).oninput=function(){drawPrev();};
  $("#kind",pg).onclick=function(e){var b=e.target.closest("button");if(!b||ro())return;P.kind=b.dataset.k;
    media=media.filter(function(m){return P.kind==="video"?m.type==="video":m.type==="image";});if(P.kind!=="carousel")media=media.slice(0,1);drawKind();drawMedia();drawPrev();};
  $("#md",pg).onclick=function(e){var b=e.target.closest("button");if(!b)return;
    if(b.dataset.rm!==undefined)media.splice(+b.dataset.rm,1);
    if(b.dataset.mv){var i=+b.dataset.i,j=i+ +b.dataset.mv,x=media[i];media[i]=media[j];media[j]=x;}
    drawMedia();drawPrev();};
  var drop=$("#drop",pg),fi=$("#fi",pg);
  drop.ondragover=function(e){e.preventDefault();drop.classList.add("over");};drop.ondragleave=function(){drop.classList.remove("over");};
  drop.ondrop=function(e){e.preventDefault();drop.classList.remove("over");addFiles(e.dataTransfer.files);};
  fi.onchange=function(){addFiles(fi.files);fi.value="";};
  function addFiles(files){
    var arr=Array.prototype.slice.call(files||[]);if(!arr.length)return;
    var next=function(){var f=arr.shift();if(!f){drawMedia();drawPrev();return;}
      toast("Загружаем "+f.name+"…");
      upload(f).then(function(m){if(P.kind!=="carousel")media=[m];else media.push(m);next();}).catch(function(e){toast(e.message||"Не получилось загрузить файл",true);next();});};
    next();
  }
  drawAll();
}
function upload(f){
  var CH=1024*1024;
  return api("POST","/social/upload",{size:f.size,name:f.name}).then(function(u){
    var chain=Promise.resolve();
    for(var i=0;i<u.parts;i++)(function(i){chain=chain.then(function(){
      return f.slice(i*CH,(i+1)*CH).arrayBuffer().then(function(buf){
        var b=new Uint8Array(buf),s="";for(var j=0;j<b.length;j+=8192)s+=String.fromCharCode.apply(null,b.subarray(j,j+8192));
        return api("POST","/social/upload/"+u.id,{index:i,data:btoa(s)});});});})(i);
    return chain.then(function(){return api("POST","/social/upload/"+u.id+"/finish",{});});
  });
}

window.AKTAutopost={list:viewList,edit:viewEdit};
})();
