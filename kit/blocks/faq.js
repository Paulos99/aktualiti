/* Источник: assets/app.js, строки 106–127. Плавное раскрытие details. */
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
