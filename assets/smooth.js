/* Плавная прокрутка (Lenis 1.3.30). На сенсорных экранах остаётся обычная прокрутка. */
(function(){
 if(!window.Lenis)return;
 var lenis=new Lenis({lerp:.1,smoothWheel:true,syncTouch:false,autoRaf:true,allowNestedScroll:true,respectReducedMotion:true});
 window.__lenis=lenis;
 // внутренние прокручиваемые области: список выбора в форме и демо-окно кабинета
 var l=document.querySelector('.ns-list');if(l)l.setAttribute('data-lenis-prevent','');
 new MutationObserver(function(ms){ms.forEach(function(m){m.addedNodes.forEach(function(n){if(n.nodeType===1&&n.classList.contains('dm'))n.setAttribute('data-lenis-prevent','');});});}).observe(document.body,{childList:true});
 // якоря меню и кнопок: плавно; шапка закреплена, поэтому отступ на её высоту
 document.addEventListener('click',function(e){
  if(e.defaultPrevented||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;
  var a=e.target.closest&&e.target.closest('a[href^="#"]');if(!a||a.hasAttribute('download')||(a.target&&a.target!=='_self'))return;
  var h=a.getAttribute('href');if(!h||h==='#')return;
  var id;try{id=decodeURIComponent(h.slice(1));}catch(x){return;}
  var t=id==='top'?(document.getElementById('top')||document.documentElement):document.getElementById(id);
  if(!t)return;
  e.preventDefault();
  var hh=(document.querySelector('.top')||{}).offsetHeight||0;
  lenis.scrollTo(id==='top'?0:t,{offset:id==='top'?0:-(hh+16),duration:1.1,easing:function(x){return Math.min(1,1.001-Math.pow(2,-10*x));}});
  if(history.pushState)history.pushState(null,'',h);
 });
 // демо-окно кабинета блокирует страницу (html.dm-lock): на это время останавливаем Lenis
 var html=document.documentElement;
 function sync(){if(html.classList.contains('dm-lock'))lenis.stop();else lenis.start();}
 new MutationObserver(sync).observe(html,{attributes:true,attributeFilter:['class']});
})();
