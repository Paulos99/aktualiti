/* Источник: assets/app.js, строки 68–73. Элементы с классом .rv плавно появляются при прокрутке. */
 // появление при прокрутке
 var rv=[].slice.call(document.querySelectorAll('.rv'));
 if('IntersectionObserver' in window&&!reduce){
  var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add('on');io.unobserve(e.target);}});},{threshold:.12,rootMargin:'0px 0px -40px 0px'});
  rv.forEach(function(el){var sib=[].slice.call(el.parentNode.children).filter(function(c){return c.classList.contains('rv');});el.style.transitionDelay=Math.min(sib.indexOf(el),5)*80+'ms';io.observe(el);});
 } else rv.forEach(function(el){el.classList.add('on');});
