(function(){
 var reduce=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
 var S=[
  {n:'Автосервис',o:'Онлайн-запись и очередь',s:'Онлайн-запись и очередь',i:'n-auto',p:'50% 55%'},
  {n:'Клуб',o:'Свежая афиша и фотоотчёты',s:'Свежая афиша и фотоотчёты',i:'n-club',p:'60% 50%'},
  {n:'Магазин одежды',o:'Цены и наличие всегда свежие',s:'Цены и наличие всегда свежие',i:'n-shop',p:'50% 50%'},
  {n:'Салон красоты',o:'Быстрая запись и портфолио',s:'Быстрая запись и портфолио',i:'n-salon',p:'50% 45%'},
  {n:'Ресторан',o:'Меню и бронь стола',s:'Меню и бронь стола',i:'n-restaurant',p:'50% 55%'},
  {n:'Фитнес-студия',o:'Расписание и абонементы',s:'Расписание и абонементы',i:'n-fitness',p:'50% 45%'},
  {n:'Оптовая компания',o:'Каталог и прайс одной таблицей',s:'Каталог и прайс одной таблицей',i:'n-wholesale',p:'50% 50%'},
  {n:'Музей',o:'Актуальное расписание и бронь',s:'Актуальное расписание и бронь',i:'n-museum',p:'35% 50%'},
  {n:'Клиника',o:'Услуги, цены и запись к врачу',s:'Услуги, цены и запись к врачу',i:'n-clinic',p:'50% 50%'},
  {n:'Бар',o:'Хиты и сезонные новинки',s:'Хиты и сезонные новинки',i:'n-bar',p:'0% 50%'}
 ];
 var NB='\u00a0';
 function nb(t){return t.replace(/(^|\s)(в|и|а|с|к|о|у|на|не|по|за|из|от|до|для|без)\s/gi,function(m,a,b){return a+b+NB;});}
 var win=document.getElementById('win'),plateEl=document.getElementById('plate'),pv=document.getElementById('pv'),stage=document.getElementById('stage');
 if(!win)return;
 var lite=(navigator.hardwareConcurrency&&navigator.hardwareConcurrency<=2)||(navigator.deviceMemory&&navigator.deviceMemory<=2)||!!(navigator.connection&&navigator.connection.saveData);
 if(lite)document.documentElement.classList.add('lite');
 var small=window.matchMedia('(max-width:860px)').matches;
 function src(k){return 'assets/img/'+S[k].i+(small?'-s':'')+'.webp';}
 function idle(f){(window.requestIdleCallback||function(g){setTimeout(g,1500);})(f,{timeout:3000});}
 window.addEventListener('load',function(){idle(function(){S.forEach(function(s,k){if(k){var im=new Image();im.src=src(k);}});});});
 var cur=0,busy=false,timer=null,paused=false,firstHold=true;
 function mk(k){var d=document.createElement('div');d.className='slide';var im=document.createElement('img');im.src=src(k);im.decoding='async';im.alt=S[k].n;im.style.objectPosition=S[k].p;d.appendChild(im);return d;}
 var first=mk(0);first.classList.add('cur','first');first.querySelector('img').fetchPriority='high';win.appendChild(first);
 document.fonts.ready.then(function(){pv.innerHTML=html(cur);});
 window.addEventListener('resize',function(){[].slice.call(plateEl.querySelectorAll('.v')).forEach(function(e){var k=e===pv?cur:null;});pv.innerHTML=html(cur);[].slice.call(plateEl.querySelectorAll('.v')).forEach(function(e){if(e!==pv)e.parentNode.removeChild(e);});});
 function narrow(){return plateEl.offsetWidth<300;}
 function html(k){return '<span class="nm">'+S[k].n+'</span><span class="of">'+nb(narrow()?S[k].s:S[k].o)+'</span>';}
 function plate(k){var h=html(k);
  var old=pv;
  if(reduce||!old.animate){old.innerHTML=h;return;}
  var nw=old.cloneNode(false);nw.removeAttribute('id');nw.innerHTML=h;
  plateEl.appendChild(nw);
  var E='cubic-bezier(.4,0,.2,1)';
  old.animate([{transform:'translateY(0)',opacity:1},{transform:'translateY(-115%)',opacity:0}],{duration:700,easing:E,fill:'forwards'});
  var b2=nw.animate([{transform:'translateY(115%)',opacity:0},{transform:'translateY(0)',opacity:1}],{duration:700,delay:60,easing:'cubic-bezier(.16,1,.3,1)',fill:'both'});
  b2.onfinish=function(){if(old.parentNode)old.parentNode.removeChild(old);nw.id='pv';pv=nw;};}
 function go(k){
  if(busy)return;k=(k+S.length)%S.length;if(k===cur)return;
  var old=win.querySelector('.slide.cur');var n=mk(k);
  firstHold=false;busy=true;n.classList.add('in');
  win.appendChild(n);
  requestAnimationFrame(function(){requestAnimationFrame(function(){n.classList.add('show');});});
  setTimeout(function(){if(old&&old.parentNode)old.parentNode.removeChild(old);n.classList.remove('in','show');n.classList.add('cur');busy=false;},reduce?280:1130);
  cur=k;plate(k);
  restart();
 }
 var offscreen=false;
 function restart(){clearTimeout(timer);if(reduce||paused||offscreen||document.hidden)return;timer=setTimeout(function(){go(cur+1);},firstHold?Math.max(2000,(reduce?1200:3750)+1100):3000); /* дальше слайд меняется раз в 3 с; отсчёт от начала перехода (1,13 с), переход успевает закончиться. Первый слайд держим дольше: окно «А» проявляется только к ~3,5 с */}
 if('IntersectionObserver' in window){new IntersectionObserver(function(es){offscreen=!es[0].isIntersecting;if(offscreen)clearTimeout(timer);else restart();},{threshold:.15}).observe(stage);}
 stage.addEventListener('mouseenter',function(){paused=true;clearTimeout(timer);});
 stage.addEventListener('mouseleave',function(){paused=false;restart();});
 document.addEventListener('keydown',function(e){if(e.target.closest&&e.target.closest('input,select,textarea'))return;if(e.key==='ArrowRight')go(cur+1);if(e.key==='ArrowLeft')go(cur-1);});
 var x0=null,moved=false;
 stage.addEventListener('pointerdown',function(e){x0=e.clientX;moved=false;stage.classList.add('drag');});
 window.addEventListener('pointerup',function(e){if(x0===null)return;var dx=e.clientX-x0;stage.classList.remove('drag');x0=null;
  if(Math.abs(dx)>40){go(dx<0?cur+1:cur-1);}else if(e.target.closest&&e.target.closest('#stage')&&e.pointerType==='mouse'){go(cur+1);}});
 window.addEventListener('pointercancel',function(){x0=null;stage.classList.remove('drag');});
 stage.addEventListener('dragstart',function(e){e.preventDefault();});
 setTimeout(restart,reduce?1200:3750);
 document.addEventListener('visibilitychange',function(){if(document.hidden)clearTimeout(timer);else restart();});

 // вкладки кабинета

 // появление при прокрутке
 var rv=[].slice.call(document.querySelectorAll('.rv'));
 if('IntersectionObserver' in window&&!reduce){
  var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add('on');io.unobserve(e.target);}});},{threshold:.12,rootMargin:'0px 0px -40px 0px'});
  rv.forEach(function(el){var sib=[].slice.call(el.parentNode.children).filter(function(c){return c.classList.contains('rv');});el.style.transitionDelay=Math.min(sib.indexOf(el),5)*80+'ms';io.observe(el);});
 } else rv.forEach(function(el){el.classList.add('on');});

 // форма: UTM в скрытые поля, отправка в обработчик заявок (Telegram и почта)
 var METRIKA_ID=115071024;
 var FORM_ENDPOINT='https://aktuality-bot.pavel-antsibor.workers.dev/lead';
 function goal(name,params){if(METRIKA_ID&&typeof window.ym==='function'){try{if(params)window.ym(METRIKA_ID,'reachGoal',name,params);else window.ym(METRIKA_ID,'reachGoal',name);}catch(e){}}}
 window.__aktGoal=goal;
 function once(k){try{if(sessionStorage.getItem('akt_g_'+k))return false;sessionStorage.setItem('akt_g_'+k,'1');}catch(e){if(once.m[k])return false;}once.m[k]=1;return true;}once.m={};window.__aktOnce=once;
 var f=document.getElementById('lead');
 if(f){f.addEventListener('focusin',function(){if(once('lead_start'))goal('lead_start');});var q=new URLSearchParams(location.search);['utm_source','utm_medium','utm_campaign','utm_content','utm_term'].forEach(function(k){var v=q.get(k);if(v)f.elements[k].value=v;});
  var btn=f.querySelector('button[type=submit]'),btnText=btn?btn.textContent:'';
  var fe=document.createElement('p');fe.className='agree-err form-err';fe.id='form-err';fe.setAttribute('role','alert');fe.hidden=true;
  fe.style.marginLeft='0';
  fe.textContent='Заявка не отправилась. Попробуйте ещё раз через минуту или напишите нам на ';
  var ml=document.createElement('a');ml.href='mailto:info@aktuality.ru';ml.textContent='info@aktuality.ru';ml.style.borderBottom='1px solid currentColor';
  fe.appendChild(ml);fe.appendChild(document.createTextNode('.'));
  if(btn)btn.parentNode.insertBefore(fe,btn);
  function parseContact(raw){
   var s=String(raw||'').trim();if(!s)return {ok:false};
   var tg=s.replace(/^https?:\/\/(t\.me|telegram\.me)\//i,'@').replace(/^(t\.me|telegram\.me)\//i,'@');
   if(tg.charAt(0)==='@'){
    if(/^@[a-zA-Z][a-zA-Z0-9_]{4,31}$/.test(tg))return {ok:true,type:'telegram',value:tg};
    return {ok:false};
   }
   if(/[a-zA-Zа-яА-ЯёЁ@]/.test(s))return {ok:false};
   var d=s.replace(/\D/g,'');
   if(d.length>=10&&d.length<=15)return {ok:true,type:'phone',value:s};
   return {ok:false};
  }
  var cer=document.getElementById('contact-err');
  if(f.elements.phone)f.elements.phone.addEventListener('input',function(){this.classList.remove('bad');this.removeAttribute('aria-invalid');if(cer)cer.hidden=true;});
  var sending=false;
  f.addEventListener('submit',function(e){e.preventDefault();if(sending)return;var ph=f.elements.phone;
   var ct=parseContact(ph&&ph.value);
   if(!ct.ok){if(ph){ph.classList.add('bad');ph.setAttribute('aria-invalid','true');ph.focus();}if(cer)cer.hidden=false;goal('lead_error',{reason:'contact'});return;}
   if(cer)cer.hidden=true;
   var ag=f.elements.agree,er=document.getElementById('agree-err');
   if(ag&&!ag.checked){ag.classList.add('bad');ag.setAttribute('aria-invalid','true');if(er)er.hidden=false;ag.focus();goal('lead_error',{reason:'agree'});return;}
   var data={agree:true,contact:ct.value,contact_type:ct.type};
   ['name','phone','sphere','utm_source','utm_medium','utm_campaign','utm_content','utm_term','hp_check_2614'].forEach(function(k){if(f.elements[k])data[k]=String(f.elements[k].value||'').trim();});
   data.phone=ct.value;
   sending=true;fe.hidden=true;if(btn){btn.disabled=true;btn.textContent='Отправляем…';btn.setAttribute('aria-busy','true');}
   var ctl=window.AbortController?new AbortController():null,to=setTimeout(function(){if(ctl)ctl.abort();},20000);
   fetch(FORM_ENDPOINT,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data),signal:ctl?ctl.signal:undefined})
    .then(function(r){return r.json().catch(function(){return {};}).then(function(j){return r.ok&&j&&j.ok===true;});})
    .catch(function(){return false;})
    .then(function(ok){clearTimeout(to);sending=false;
     if(btn){btn.disabled=false;btn.textContent=btnText;btn.removeAttribute('aria-busy');}
     if(ok){f.classList.add('done');if(!f.dataset.leadSent){f.dataset.leadSent='1';goal('lead_success');goal('form_submit');}}else{fe.hidden=false;goal('lead_error',{reason:'network'});try{fe.scrollIntoView({block:'center',behavior:'smooth'});}catch(e){}}});
  });
  if(f.elements.agree)f.elements.agree.addEventListener('change',function(){if(this.checked){this.classList.remove('bad');this.removeAttribute('aria-invalid');var er=document.getElementById('agree-err');if(er)er.hidden=true;}});}
})();
// FAQ: плавное раскрытие ответов
(function(){
 var rm=window.matchMedia('(prefers-reduced-motion:reduce)');
 document.querySelectorAll('.faq details').forEach(function(d){
  var s=d.querySelector('summary'),anim=null;
  s.addEventListener('click',function(e){
   if(rm.matches||!d.animate)return;
   e.preventDefault();
   if(anim){anim.cancel();}
   var start=d.offsetHeight,opening=!d.open||d.classList.contains('closing');
   d.classList.remove('closing');
   if(opening){d.open=true;}
   var end=opening?d.scrollHeight:s.offsetHeight;
   if(!opening)d.classList.add('closing');
   d.style.overflow='hidden';
   anim=d.animate({height:[start+'px',end+'px']},{duration:opening?320:260,easing:'cubic-bezier(.22,.61,.36,1)'});
   var p=d.querySelector('p');
   if(p)p.animate({opacity:opening?[0,1]:[1,0]},{duration:opening?320:200,easing:'ease'});
   anim.onfinish=function(){anim=null;d.style.overflow='';if(!opening){d.open=false;d.classList.remove('closing');}};
  });
 });
})();
// Скрытый вход в кабинет: долгое нажатие (2 с) на значок логотипа в шапке
(function(){
 var logo=document.querySelector('header.top .logo'),mark=logo&&logo.querySelector('svg');if(!mark)return;
 var HOLD=2000,rm=window.matchMedia('(prefers-reduced-motion:reduce)');
 var ring=null,timer=null,pid=null,done=false,sx=0,sy=0;
 function mkRing(){
  var b=mark.getBoundingClientRect(),pad=7,w=b.width+pad*2,h=b.height+pad*2,R=Math.max(w,h)/2-1.5;
  ring=document.createElementNS('http://www.w3.org/2000/svg','svg');
  ring.setAttribute('class','adm-ring');ring.setAttribute('aria-hidden','true');
  ring.setAttribute('viewBox','0 0 '+w+' '+h);
  ring.style.cssText='left:'+(b.left+scrollX-pad)+'px;top:'+(b.top+scrollY-pad)+'px;width:'+w+'px;height:'+h+'px';
  var c=document.createElementNS('http://www.w3.org/2000/svg','circle');
  c.setAttribute('cx',w/2);c.setAttribute('cy',h/2);c.setAttribute('r',R);
  var L=2*Math.PI*R;c.style.strokeDasharray=L;c.style.strokeDashoffset=L;
  ring.appendChild(c);document.body.appendChild(ring);
  ring.getBoundingClientRect();
  c.style.transition='stroke-dashoffset '+HOLD+'ms linear';
  c.style.strokeDashoffset=0;
 }
 function dropRing(){
  if(!ring)return;var r=ring,c=r.firstChild;ring=null;
  c.style.transition='stroke-dashoffset 320ms ease';c.style.strokeDashoffset=c.style.strokeDasharray;
  r.style.transition='opacity 320ms ease';r.style.opacity=0;setTimeout(function(){r.remove();},340);
 }
 function cancel(){if(pid===null||done)return;clearTimeout(timer);pid=null;mark.classList.remove('adm-hold');dropRing();}
 function finish(){
  done=true;pid=null;
  if(rm.matches){location.href='/admin/';return;}
  mark.classList.remove('adm-hold');mark.classList.add('adm-open');
  if(ring){var rr=ring;ring=null;setTimeout(function(){rr.style.transition='opacity .3s ease';rr.style.opacity=0;setTimeout(function(){rr.remove();},320);},250);}
  var b=mark.getBoundingClientRect(),x=b.left+b.width/2,y=b.top+b.height/2;
  var rad=Math.hypot(Math.max(x,innerWidth-x),Math.max(y,innerHeight-y))+10;
  var o=document.createElement('div');o.className='adm-reveal';
  o.style.clipPath='circle(0px at '+x+'px '+y+'px)';document.body.appendChild(o);
  o.getBoundingClientRect();
  o.style.clipPath='circle('+rad+'px at '+x+'px '+y+'px)';
  setTimeout(function(){location.href='/admin/';},520);
 }
 mark.addEventListener('pointerdown',function(e){
  if(done||(e.pointerType==='mouse'&&e.button!==0))return;
  pid=e.pointerId;sx=e.clientX;sy=e.clientY;
  try{mark.setPointerCapture(pid);}catch(_){}
  if(!rm.matches){mark.classList.add('adm-hold');mkRing();}
  timer=setTimeout(finish,HOLD);
 });
 mark.addEventListener('pointermove',function(e){if(pid!==null&&Math.hypot(e.clientX-sx,e.clientY-sy)>12)cancel();});
 ['pointerup','pointercancel'].forEach(function(t){mark.addEventListener(t,cancel);});
 mark.addEventListener('contextmenu',function(e){e.preventDefault();});
 mark.addEventListener('dragstart',function(e){e.preventDefault();});
 logo.addEventListener('click',function(e){if(done){e.preventDefault();}});
 window.addEventListener('pageshow',function(e){if(e.persisted){done=false;mark.classList.remove('adm-open');var o=document.querySelector('.adm-reveal');if(o)o.remove();}});
})();

(function(){var h=document.querySelector('header.top');if(!h)return;function u(){h.classList.toggle('scrolled',scrollY>40)}addEventListener('scroll',u,{passive:true});u()})();
(function(){var h=document.querySelector('header.top'),b=h&&h.querySelector('.burger');if(!b)return;function c(){h.classList.remove('open');b.setAttribute('aria-expanded','false')}
b.addEventListener('click',function(e){e.stopPropagation();var o=h.classList.toggle('open');b.setAttribute('aria-expanded',o?'true':'false')});
h.querySelectorAll('.nav a').forEach(function(a){a.addEventListener('click',c)});document.addEventListener('click',function(e){if(!h.contains(e.target))c()});
addEventListener('scroll',function(){if(scrollY<=40)c()},{passive:true})})();

// глубина прокрутки: scroll_25/50/75/100 + scroll_depth, по 1 разу за визит
(function(){
 var g=window.__aktGoal,once=window.__aktOnce;if(!g||!once)return;
 var marks=[25,50,75,90],tick=false;
 function check(){tick=false;var d=document.documentElement,h=d.scrollHeight;if(!h)return;
  var p=Math.min(100,(window.scrollY+window.innerHeight)/h*100+0.5);
  marks.forEach(function(m){if(p>=m&&once('scroll_'+m)){g('scroll_'+m);if(m===90)g('scroll_100');g('scroll_depth',{depth:m});}});}
 window.addEventListener('scroll',function(){if(!tick){tick=true;requestAnimationFrame(check);}},{passive:true});
 setTimeout(check,1500);
})();

// живые iframe по клику в блоке кейсов
(function(){
 var boxes=document.querySelectorAll('.case-live[data-live-url]');
 if(!boxes.length)return;
 boxes.forEach(function(box){
  var ro=null,bar=null,stage=null,iframe=null,onResize=null,onScroll=null,loadTimer=null;
  function layout(){
   if(!stage||!iframe)return;
   var w=stage.clientWidth,h=stage.clientHeight;
   if(!w||!h)return;
   if(w>=520){
    var scale=w/1280;
    iframe.style.width='1280px';
    iframe.style.height=Math.ceil(h/scale)+'px';
    iframe.style.transform='scale('+scale+')';
    iframe.style.transformOrigin='top left';
   }else{
    iframe.style.width='100%';
    iframe.style.height='100%';
    iframe.style.transform='none';
    iframe.style.transformOrigin='top left';
   }
  }
  function closeLive(e){
   if(e)e.stopPropagation();
   if(loadTimer){clearTimeout(loadTimer);loadTimer=null;}
   if(ro){ro.disconnect();ro=null;}
   if(onResize){window.removeEventListener('resize',onResize);onResize=null;}
   if(onScroll){window.removeEventListener('scroll',onScroll);onScroll=null;}
   if(bar){bar.remove();bar=null;}
   if(stage){stage.remove();stage=null;}
   iframe=null;
   box.classList.remove('is-live');
   box.setAttribute('role','button');
   box.setAttribute('tabindex','0');
  }
  function openLive(){
   if(box.classList.contains('is-live'))return;
   var url=box.getAttribute('data-live-url');
   var label=box.getAttribute('data-live-label')||url;
   var title=box.getAttribute('data-live-title')||label;
   var exCode=/eslavia/i.test(url)?'eslavia':(/multiframe/i.test(url)?'multiframe':'case');
   if(window.aktGoal)window.aktGoal('example_open',{example:exCode,type:'live_iframe'});
   box.classList.add('is-live');
   box.removeAttribute('role');
   box.removeAttribute('tabindex');

   bar=document.createElement('div');
   bar.className='case-live-bar';
   var dom=document.createElement('span');
   dom.className='case-live-domain';
   dom.textContent=label;
   dom.title=label;
   var ctrls=document.createElement('div');
   ctrls.className='case-live-ctrls';
   var ext=document.createElement('a');
   ext.className='case-live-ext';
   ext.href=url;
   ext.target='_blank';
   ext.rel='noopener';
   ext.textContent='Открыть в новой вкладке ↗';
   ext.addEventListener('click',function(){if(window.aktGoal)window.aktGoal('example_open',{example:exCode,type:'external_site'});});
   var cls=document.createElement('button');
   cls.type='button';
   cls.className='case-live-close';
   cls.setAttribute('aria-label','Закрыть живой просмотр');
   cls.textContent='Закрыть ×';
   cls.addEventListener('click',closeLive);
   ctrls.appendChild(ext);
   ctrls.appendChild(cls);
   bar.appendChild(dom);
   bar.appendChild(ctrls);

   stage=document.createElement('div');
   stage.className='case-live-stage';
   stage.setAttribute('data-lenis-prevent','');
   var loader=document.createElement('div');
   loader.className='case-live-loading';
   loader.textContent='Загружаем сайт…';

   iframe=document.createElement('iframe');
   iframe.src=url;
   iframe.loading='eager';
   iframe.title=title;
   iframe.setAttribute('referrerpolicy','no-referrer-when-downgrade');
   function markLoaded(){if(loadTimer){clearTimeout(loadTimer);loadTimer=null;}if(stage)stage.classList.add('is-loaded');}
   iframe.addEventListener('load',markLoaded);
   loadTimer=setTimeout(markLoaded,4500);

   stage.appendChild(loader);
   stage.appendChild(iframe);
   box.appendChild(bar);
   box.appendChild(stage);

   layout();
   if(typeof ResizeObserver==='function'){
    ro=new ResizeObserver(layout);
    ro.observe(stage);
   }else{
    onResize=layout;
    window.addEventListener('resize',onResize);
   }
   var lastY=window.scrollY||window.pageYOffset||0;
   onScroll=function(){
    var y=window.scrollY||window.pageYOffset||0;
    var down=y>lastY;
    lastY=y;
    if(!down)return;
    var r=box.getBoundingClientRect();
    if(r.bottom<=40)closeLive();
   };
   window.addEventListener('scroll',onScroll,{passive:true});
  }
  box.addEventListener('click',function(){
   if(!box.classList.contains('is-live'))openLive();
  });
  box.addEventListener('keydown',function(e){
   if(!box.classList.contains('is-live')&&(e.key==='Enter'||e.key===' ')){
    e.preventDefault();
    openLive();
   }
  });
 });
})();

// событие example_open при переходе на разбор кейса
(function(){document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('#case a.case-link, #case a.case-more');if(!a||!window.aktGoal)return;var h=a.getAttribute('href')||'';var ex=/eslavia/i.test(h)?'eslavia':(/multiframe/i.test(h)?'multiframe':'case');window.aktGoal('example_open',{example:ex,type:'case_article'});});})();
