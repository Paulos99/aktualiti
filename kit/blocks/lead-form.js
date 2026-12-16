/* Источник: assets/app.js, строки 75–105. FORM_ENDPOINT заменить на обработчик заявок клиента. */
 // форма: UTM в скрытые поля, отправка в обработчик заявок (Telegram и почта)
 var METRIKA_ID=0; /* номер счётчика Метрики клиента */
 var FORM_ENDPOINT=''; /* адрес обработчика заявок клиента */
 function goal(name){if(METRIKA_ID&&typeof window.ym==='function'){try{window.ym(METRIKA_ID,'reachGoal',name);}catch(e){}}}
 var f=document.getElementById('lead');
 if(f){var q=new URLSearchParams(location.search);['utm_source','utm_medium','utm_campaign','utm_content','utm_term'].forEach(function(k){var v=q.get(k);if(v)f.elements[k].value=v;});
  var btn=f.querySelector('button[type=submit]'),btnText=btn?btn.textContent:'';
  var fe=document.createElement('p');fe.className='agree-err form-err';fe.id='form-err';fe.setAttribute('role','alert');fe.hidden=true;
  fe.style.marginLeft='0';
  fe.textContent='Заявка не отправилась. Попробуйте ещё раз через минуту или напишите нам на ';
  var ml=document.createElement('a');ml.href='mailto:info@example.ru';ml.textContent='info@example.ru';ml.style.borderBottom='1px solid currentColor';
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
