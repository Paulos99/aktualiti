(function(){
 var reduce=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
 var S=[
  {n:'Ресторан',o:'Меню, стоп‑лист и бронь стола',s:'Меню, стоп‑лист, бронь',i:'n-restaurant',p:'50% 55%'},
  {n:'Бар',o:'Коктейльная карта и афиша вечеров',s:'Коктейли и афиша',i:'n-bar',p:'100% 50%'},
  {n:'Клуб',o:'Афиша, билеты и списки гостей',s:'Афиша, билеты, гости',i:'n-club',p:'60% 50%'},
  {n:'Музей',o:'Экскурсии, билеты и расписание',s:'Экскурсии и билеты',i:'n-museum',p:'35% 50%'},
  {n:'Автосервис',o:'Прайс, запись на бокс и статус ремонта',s:'Прайс, запись, ремонт',i:'n-auto',p:'50% 55%'},
  {n:'Салон красоты',o:'Услуги, мастера и онлайн-запись',s:'Услуги и запись',i:'n-salon',p:'50% 45%'}
 ];
 var NB='\u00a0';
 function nb(t){return t.replace(/(^|\s)(в|и|а|с|к|о|у|на|не|по|за|из|от|до|для)\s/gi,function(m,a,b){return a+b+NB;});}
 var win=document.getElementById('win'),plateEl=document.getElementById('plate'),pv=document.getElementById('pv'),cnt=document.getElementById('cnt'),stage=document.getElementById('stage');
 if(!win)return;
 S.forEach(function(s){var im=new Image();im.src='assets/img/'+s.i+'.webp';});
 var cur=0,busy=false,timer=null,paused=false;
 function mk(k){var d=document.createElement('div');d.className='slide';var im=document.createElement('img');im.src='assets/img/'+S[k].i+'.webp';im.alt=S[k].n;im.style.objectPosition=S[k].p;d.appendChild(im);return d;}
 var first=mk(0);first.classList.add('cur');win.appendChild(first);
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
  busy=true;n.classList.add('in');
  win.appendChild(n);
  requestAnimationFrame(function(){requestAnimationFrame(function(){n.classList.add('show');});});
  setTimeout(function(){if(old&&old.parentNode)old.parentNode.removeChild(old);n.classList.remove('in','show');n.classList.add('cur');busy=false;},reduce?280:1130);
  cur=k;plate(k);
  cnt.innerHTML='<b>'+('0'+(k+1)).slice(-2)+'</b> / 0'+S.length;
  restart();
 }
 function restart(){clearTimeout(timer);if(reduce||paused)return;timer=setTimeout(function(){go(cur+1);},3000+1100);}
 document.getElementById('next').addEventListener('click',function(){go(cur+1);});
 document.getElementById('prev').addEventListener('click',function(){go(cur-1);});
 stage.addEventListener('mouseenter',function(){paused=true;clearTimeout(timer);});
 stage.addEventListener('mouseleave',function(){paused=false;restart();});
 document.addEventListener('keydown',function(e){if(e.target.closest&&e.target.closest('input,select,textarea'))return;if(e.key==='ArrowRight')go(cur+1);if(e.key==='ArrowLeft')go(cur-1);});
 var x0=null,moved=false;
 stage.addEventListener('pointerdown',function(e){x0=e.clientX;moved=false;stage.classList.add('drag');});
 window.addEventListener('pointerup',function(e){if(x0===null)return;var dx=e.clientX-x0;stage.classList.remove('drag');x0=null;
  if(Math.abs(dx)>40){go(dx<0?cur+1:cur-1);}else if(e.target.closest&&e.target.closest('#stage')&&e.pointerType==='mouse'){go(cur+1);}});
 window.addEventListener('pointercancel',function(){x0=null;stage.classList.remove('drag');});
 stage.addEventListener('dragstart',function(e){e.preventDefault();});
 setTimeout(restart,1200);
 document.addEventListener('visibilitychange',function(){if(document.hidden)clearTimeout(timer);else restart();});

 // вкладки кабинета
 var tabs=[].slice.call(document.querySelectorAll('.tabs button')),shots=[].slice.call(document.querySelectorAll('#shots img'));
 tabs.forEach(function(t){t.addEventListener('click',function(){var k=+t.dataset.shot;tabs.forEach(function(b){b.setAttribute('aria-selected',b===t?'true':'false');});shots.forEach(function(s,i){s.classList.toggle('off',i!==k);});});});

 // появление при прокрутке
 var rv=[].slice.call(document.querySelectorAll('.rv'));
 if('IntersectionObserver' in window&&!reduce){
  var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add('on');io.unobserve(e.target);}});},{threshold:.12,rootMargin:'0px 0px -40px 0px'});
  rv.forEach(function(el){var sib=[].slice.call(el.parentNode.children).filter(function(c){return c.classList.contains('rv');});el.style.transitionDelay=Math.min(sib.indexOf(el),5)*80+'ms';io.observe(el);});
 } else rv.forEach(function(el){el.classList.add('on');});

 // параллакс буквы
 if(!reduce&&window.innerWidth>860){var tk=false;window.addEventListener('scroll',function(){if(tk)return;tk=true;requestAnimationFrame(function(){var y=window.scrollY;if(y<1200)stage.style.transform='translateY('+(y*.12)+'px)';tk=false;});},{passive:true});}

 // форма: UTM в скрытые поля, отправка-заглушка
 var f=document.getElementById('lead');
 if(f){var q=new URLSearchParams(location.search);['utm_source','utm_medium','utm_campaign','utm_content','utm_term'].forEach(function(k){var v=q.get(k);if(v)f.elements[k].value=v;});
  f.addEventListener('submit',function(e){e.preventDefault();var nm=f.elements.name,ph=f.elements.phone;
   if(!nm.value.trim()){nm.focus();return;}if(ph.value.replace(/\D/g,'').length<10){ph.focus();return;}
   // TODO: отправить new FormData(f) в обработчик заявок
   f.classList.add('done');});}
})();