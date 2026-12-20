/* Плашка cookie: показывается, пока посетитель не нажал «Понятно». Отметка хранится в localStorage. */
(function(){
 var KEY='aktualiti_cookie_ok';
 try{if(localStorage.getItem(KEY)==='1')return;}catch(e){}
 var base='/';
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

// Яндекс Метрика: цели «клик по контакту», «переход к КП» и «открытие примера»
(function(){
 var METRIKA_ID=115071024;
 // Только код события и служебные параметры, без значений полей и контактов
 var SAFE=/^(module|from|first|channel|direction|example|type|depth|reason)$/;
 function goal(n,params){if(!METRIKA_ID||typeof window.ym!=='function')return;var p={},has=false;if(params){for(var k in params){if(SAFE.test(k)&&(typeof params[k]==='string'||typeof params[k]==='boolean'||typeof params[k]==='number')){p[k]=typeof params[k]==='string'?params[k].slice(0,32):params[k];has=true;}}}
  try{has?window.ym(METRIKA_ID,'reachGoal',n,p):window.ym(METRIKA_ID,'reachGoal',n);}catch(e){}}
 window.aktGoal=goal;
 document.addEventListener('click',function(e){
  var a=e.target.closest&&e.target.closest('a[href]');if(!a)return;
  var h=a.getAttribute('href')||'';
  if(/^tel:/i.test(h))goal('contact_click',{channel:'tel'});
  else if(/^mailto:/i.test(h))goal('contact_click',{channel:'mailto'});
  else if(/(^|\/\/)(t\.me|telegram\.me)\//i.test(h))goal('contact_click',{channel:'tg'});
  else if(/(^|\/\/)(vk\.com|m\.vk\.com)\//i.test(h))goal('contact_click',{channel:'vk'});
  else if(/(^|\/\/)(yandex\.ru\/maps|maps\.yandex\.ru|2gis\.ru)\//i.test(h))goal('contact_click',{channel:'maps'});
  else if(/(^|\/\/)(wa\.me|api\.whatsapp\.com|chat\.whatsapp\.com)\//i.test(h)||/^whatsapp:/i.test(h))goal('contact_click',{channel:'wa'});
  var kpM=h.match(/kp-niche\/(food|services)\b/i)||h.match(/^https?:\/\/kp\.aktuality\.ru\/(food|services)\b/i);
  if(kpM||/^https?:\/\/kp\.aktuality\.ru\//i.test(h)){
   var dir=kpM?kpM[1].toLowerCase():'other';
   goal('kp_click',{direction:dir});
   goal('example_open',{example:dir==='other'?'kp':'kp_'+dir,type:'kp'});
  }
 },true);
})();
