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
 function goal(name){if(METRIKA_ID&&typeof window.ym==='function'){try{window.ym(METRIKA_ID,'reachGoal',name);}catch(e){}}}
 var f=document.getElementById('lead');
 if(f){var q=new URLSearchParams(location.search);['utm_source','utm_medium','utm_campaign','utm_content','utm_term'].forEach(function(k){var v=q.get(k);if(v)f.elements[k].value=v;});
  var btn=f.querySelector('button[type=submit]'),btnText=btn?btn.textContent:'';
  var fe=document.createElement('p');fe.className='agree-err form-err';fe.id='form-err';fe.setAttribute('role','alert');fe.hidden=true;
  fe.style.marginLeft='0';
  fe.textContent='Заявка не отправилась. Попробуйте ещё раз через минуту или напишите нам на ';
  var ml=document.createElement('a');ml.href='mailto:smmsfera2026@mail.ru';ml.textContent='smmsfera2026@mail.ru';ml.style.borderBottom='1px solid currentColor';
  fe.appendChild(ml);fe.appendChild(document.createTextNode('.'));
  if(btn)btn.parentNode.insertBefore(fe,btn);
  var sending=false;
  f.addEventListener('submit',function(e){e.preventDefault();if(sending)return;var nm=f.elements.name,ph=f.elements.phone;
   if(!nm.value.trim()){nm.focus();return;}if(ph.value.replace(/\D/g,'').length<10){ph.focus();return;}
   var ag=f.elements.agree,er=document.getElementById('agree-err');
   if(ag&&!ag.checked){ag.classList.add('bad');ag.setAttribute('aria-invalid','true');if(er)er.hidden=false;ag.focus();return;}
   var data={agree:true};
   ['name','phone','sphere','utm_source','utm_medium','utm_campaign','utm_content','utm_term','hp_check_2614'].forEach(function(k){if(f.elements[k])data[k]=String(f.elements[k].value||'').trim();});
   sending=true;fe.hidden=true;if(btn){btn.disabled=true;btn.textContent='Отправляем…';btn.setAttribute('aria-busy','true');}
   var ctl=window.AbortController?new AbortController():null,to=setTimeout(function(){if(ctl)ctl.abort();},20000);
   fetch(FORM_ENDPOINT,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data),signal:ctl?ctl.signal:undefined})
    .then(function(r){return r.json().catch(function(){return {};}).then(function(j){return r.ok&&j&&j.ok===true;});})
    .catch(function(){return false;})
    .then(function(ok){clearTimeout(to);sending=false;
     if(btn){btn.disabled=false;btn.textContent=btnText;btn.removeAttribute('aria-busy');}
     if(ok){f.classList.add('done');goal('form_submit');}else{fe.hidden=false;try{fe.scrollIntoView({block:'center',behavior:'smooth'});}catch(e){}}});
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
// Скрытый вход в кабинет: 5 быстрых кликов или тапов по логотипу в подвале
(function(){
 var lg=document.querySelector('footer .logo');if(!lg)return;
 var taps=[];
 lg.addEventListener('click',function(){
  var now=Date.now();taps=taps.filter(function(t){return now-t<2000;});taps.push(now);
  if(taps.length>=5){taps=[];location.href='/admin/';}
 });
})();
