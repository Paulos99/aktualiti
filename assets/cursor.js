(function(){
var mq=window.matchMedia('(hover:hover) and (pointer:fine)');
if(!mq.matches)return;
var lite=document.documentElement.classList.contains('lite')||(navigator.hardwareConcurrency&&navigator.hardwareConcurrency<=2)||(navigator.deviceMemory&&navigator.deviceMemory<=2)||!!(navigator.connection&&navigator.connection.saveData);
var c=document.createElement('div');c.className='acur';c.setAttribute('aria-hidden','true');
c.innerHTML='<i><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 273 240"><g transform="translate(8 8) translate(-127 -146)"><path class="mk" d="M215 321H344L356.4 370H190Z"/><path fill="currentColor" d="M234 146H278L384 370H351L330 321H308L255 209L179 370H127Z"/></g></svg></i>';
document.body.appendChild(c);
var root=document.documentElement,W=28.4,H=25,cx=W/2,cy=H/2,MX=3,MY=9;// MX,MY: центр кораллового маркера относительно центра курсора
var rm=window.matchMedia('(prefers-reduced-motion:reduce)').matches,px=-100,py=-100,lt=0,x=-100,y=-100,moved=false,raf=0,inside=false,lastEl=null,lastCheck=0,lastCol='',lastHov=null,textMode=false;
var INTER='a,button,summary,select,label,[role=button],[role=option]';
var TEXT='input:not([type=button]):not([type=submit]):not([type=checkbox]):not([type=radio]):not([type=range]),textarea,[contenteditable]';
function parse(s){var m=s&&s.match(/[\d.]+/g);if(!m)return null;return [+m[0],+m[1],+m[2],m.length>3?+m[3]:1];}
function lum(r,g,b){function f(v){v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4);}return .2126*f(r)+.7152*f(g)+.0722*f(b);}
// фон под точкой: ближайший data-cursor, иначе собираем полупрозрачные слои до непрозрачного фона
function bgAt(el){
 var layers=[],node=el;
 while(node&&node.nodeType===1){
  var dc=node.getAttribute('data-cursor');
  if(dc==='light'||dc==='dark')return {force:dc};
  if(node.tagName==='IMG'||node.tagName==='VIDEO'){layers.push([43,37,38,1]);break;}
  var cs=getComputedStyle(node);
  if(cs.backgroundImage&&cs.backgroundImage.indexOf('url(')>-1){layers.push([43,37,38,1]);break;}
  var col=parse(cs.backgroundColor);
  if(col&&col[3]>0){layers.push(col);if(col[3]>=.999)break;}
  node=node.parentElement;
 }
 var base=[245,242,239];
 for(var i=layers.length-1;i>=0;i--){var L=layers[i],a=L[3];base=[L[0]*a+base[0]*(1-a),L[1]*a+base[1]*(1-a),L[2]*a+base[2]*(1-a)];}
 return {rgb:base};
}
var coral=false;
function decide(el){
 var b=bgAt(el),black;coral=false;
 if(b.force)black=b.force==='light';
 else{var r=b.rgb;coral=Math.abs(r[0]-240)+Math.abs(r[1]-97)+Math.abs(r[2]-81)<70;var l=lum(r[0],r[1],r[2]);var cw=1.05/(l+.05),ck=(l+.05)/.05;black=ck>=cw;}
 return black;
}
// тающий след: коралловый, на коралловом фоне белый
var trail=!(lite||rm),cv,cx2,pts=[],DPR=Math.min(2,window.devicePixelRatio||1),LIFE=240;
if(trail){cv=document.createElement('canvas');cv.className='acur-trail';cv.setAttribute('aria-hidden','true');document.body.appendChild(cv);cx2=cv.getContext('2d');
 var rs=function(){cv.width=innerWidth*DPR;cv.height=innerHeight*DPR;cv.style.width=innerWidth+'px';cv.style.height=innerHeight+'px';};rs();addEventListener('resize',rs,{passive:true});}
function drawTrail(t){
 while(pts.length&&t-pts[0].t>LIFE)pts.shift();
 cx2.setTransform(DPR,0,0,DPR,0,0);cx2.clearRect(0,0,innerWidth,innerHeight);
 var n=pts.length;if(n<2)return n>0;
 // одна сплошная лента одного цвета: сужается к хвосту, без наложения отрезков
 var L=[],R=[],i,a,b,dx,dy,d,w;
 for(i=0;i<n;i++){a=pts[Math.max(0,i-1)];b=pts[Math.min(n-1,i+1)];dx=b.x-a.x;dy=b.y-a.y;d=Math.hypot(dx,dy)||1;
  w=3*Math.max(0,1-(t-pts[i].t)/LIFE)*(i/(n-1));L.push([pts[i].x-dy/d*w,pts[i].y+dx/d*w]);R.push([pts[i].x+dy/d*w,pts[i].y-dx/d*w]);}
 cx2.fillStyle=pts[n-1].w?'rgba(255,255,255,.9)':'rgba(240,97,81,.9)';
 cx2.beginPath();cx2.moveTo(L[0][0],L[0][1]);for(i=1;i<n;i++)cx2.lineTo(L[i][0],L[i][1]);
 for(i=n-1;i>=0;i--)cx2.lineTo(R[i][0],R[i][1]);cx2.closePath();cx2.fill();
 var h=pts[n-1];cx2.beginPath();cx2.arc(h.x,h.y,3,0,6.2832);cx2.fill();
 return true;
}
function frame(t){
 raf=0;
 var dt=lt?Math.min(64,t-lt):16;lt=t;
 if(moved){
  if(rm||px<-50){px=x;py=y;}else{var k=1-Math.pow(1-.28,dt/16.7);px+=(x-px)*k;py+=(y-py)*k;}
  c.style.transform='translate3d('+(px-cx).toFixed(2)+'px,'+(py-cy).toFixed(2)+'px,0)';
  if(Math.abs(x-px)>.15||Math.abs(y-py)>.15)moved=true;else{moved=false;px=x;py=y;}
 }
 if(trail){var last=pts[pts.length-1];if(inside&&(!last||Math.abs(last.x-px-MX)+Math.abs(last.y-py-MY)>.5))pts.push({x:px+MX,y:py+MY,t:t,w:coral});if(drawTrail(t)&&!raf)raf=requestAnimationFrame(frame);}
 if(moved&&!raf)raf=requestAnimationFrame(frame);
 if(!inside){if(!moved)lt=0;return;}
 if(lite&&t-lastCheck<80&&lastEl){if(!raf)raf=requestAnimationFrame(frame);return;}
 lastCheck=t;
 var el=document.elementFromPoint(x,y);
 if(!el){if(!moved)lt=0;return;}
 var tm=!!(el.closest&&el.closest(TEXT));
 if(tm!==textMode){textMode=tm;if(tm)c.classList.remove('on');else c.classList.add('on');}
 if(tm)return;
 var hov=!!(el.closest&&el.closest(INTER));
 if(hov!==lastHov){lastHov=hov;c.classList.toggle('hov',hov);}
 var black=decide(el);
 var col=black?'k':'w';
 if(col!==lastCol){lastCol=col;c.classList.toggle('k',black);}
 c.classList.toggle('cor',coral);
 lastEl=el;
 if(!moved)lt=0;
}
function schedule(){if(!raf)raf=requestAnimationFrame(frame);}
document.addEventListener('pointermove',function(e){
 if(e.pointerType&&e.pointerType!=='mouse')return;
 x=e.clientX;y=e.clientY;moved=true;
 if(!inside){inside=true;root.classList.add('acur-on');if(!textMode)c.classList.add('on');}
 schedule();
},{passive:true});
document.addEventListener('pointerover',function(){schedule();},{passive:true});
window.addEventListener('scroll',function(){if(inside)schedule();},{passive:true});
document.documentElement.addEventListener('mouseleave',function(){inside=false;c.classList.remove('on');root.classList.remove('acur-on');});
window.addEventListener('blur',function(){inside=false;c.classList.remove('on');});
mq.addEventListener&&mq.addEventListener('change',function(){if(!mq.matches){c.classList.remove('on');root.classList.remove('acur-on');}});
})();
