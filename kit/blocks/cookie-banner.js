/* Плашка cookie: показывается, пока посетитель не нажал «Понятно». Отметка хранится в localStorage. */
(function(){
 var KEY='aktualiti_cookie_ok';
 try{if(localStorage.getItem(KEY)==='1')return;}catch(e){}
 var base=document.body.classList.contains('doc')?'../':'';
 var b=document.createElement('div');
 b.className='ck';b.id='cookie-note';b.setAttribute('role','region');b.setAttribute('aria-label','Уведомление о cookie');b.hidden=true;
 b.innerHTML='<p>Сайт использует cookie и&nbsp;Яндекс&nbsp;Метрику, чтобы работать удобнее. <a href="'+base+'cookies/">Подробнее о&nbsp;cookie</a></p><button type="button" class="ck-ok">Понятно</button>';
 document.body.appendChild(b);
 b.hidden=false;
 requestAnimationFrame(function(){requestAnimationFrame(function(){b.classList.add('on');});});
 b.querySelector('.ck-ok').addEventListener('click',function(){
  try{localStorage.setItem(KEY,'1');}catch(e){}
  b.classList.remove('on');
  setTimeout(function(){b.hidden=true;},350);
 });
})();

// Яндекс Метрика: цели «клик по контакту» и «переход к КП»
(function(){
 var METRIKA_ID=0; /* номер счётчика Метрики клиента */
 function goal(n){if(METRIKA_ID&&typeof window.ym==='function'){try{window.ym(METRIKA_ID,'reachGoal',n);}catch(e){}}}
 document.addEventListener('click',function(e){
  var a=e.target.closest&&e.target.closest('a[href]');if(!a)return;
  var h=a.getAttribute('href')||'';
  if(/^(tel:|mailto:)/i.test(h)||/(^|\/\/)(t\.me|telegram\.me|wa\.me|api\.whatsapp\.com|chat\.whatsapp\.com)\//i.test(h)||/^whatsapp:/i.test(h))goal('contact_click');
  if(/kp-niche\/(food|services)\b/i.test(h)||/^https?:\/\/kp\.aktuality\.ru\//i.test(h))goal('kp_click');
 },true);
})();
