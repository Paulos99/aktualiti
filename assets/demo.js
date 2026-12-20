(function(){
 var MON=['января','февраля','марта','апреля','мая','июня','июля','августа','сентября','октября','ноября','декабря'];
 var WD=['вс','пн','вт','ср','чт','пт','сб'];
 var WDL=['воскресенье','понедельник','вторник','среда','четверг','пятница','суббота'];
 var NBS='\u00a0';
 function nb(t){var f=function(m,a,b){return a+b+NBS;},r=/(^|[\s(«])(в|и|а|с|к|о|у|на|не|но|по|за|из|от|до|для|что|как|же|ли|бы|то|во|со|ко|об|без|при|над|под|про|или|уже|ваш|вы|мы)\s/gi;return t.replace(r,f).replace(r,f);}
 function esc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');}
 function pd(iso){var p=iso.split('-');return new Date(Date.UTC(+p[0],+p[1]-1,+p[2]));}
 function dm(d){return d.getUTCDate()+' '+MON[d.getUTCMonth()];}
 function z2(n){return (n<10?'0':'')+n;}
 function ru2iso(v){var m=/^(\d{2})\.(\d{2})\.(\d{4})$/.exec(v.trim());if(!m)return '';var d=+m[1],mo=+m[2],y=+m[3];if(mo<1||mo>12||d<1||y<2000)return '';var t=new Date(Date.UTC(y,mo-1,d));if(t.getUTCDate()!==d||t.getUTCMonth()!==mo-1)return '';return y+'-'+z2(mo)+'-'+z2(d);}
 function mask(el){var g=el.value.replace(/\D/g,'').slice(0,8),o=g.slice(0,2);if(g.length>2)o+='.'+g.slice(2,4);if(g.length>4)o+='.'+g.slice(4,8);el.value=o;}
 function range(a,b){var x=pd(a),y=pd(b);if(x.getUTCMonth()===y.getUTCMonth())return 'с '+x.getUTCDate()+' по '+dm(y);return 'с '+dm(x)+' по '+dm(y);}
 function money(n){if(n===null||isNaN(n))return '—';return String(n).replace(/\B(?=(\d{3})+(?!\d))/g,NBS)+NBS+'₽';}
 var seq=100;
 var D={
  dishes:[
   {id:'d1',cat:'Супы',n:'Борщ с говядиной',p:420,off:false,w:'Сметана, чёрный хлеб · 350 г'},
   {id:'d2',cat:'Супы',n:'Куриный суп с лапшой',p:360,off:false,w:'Домашняя лапша, зелень · 300 г'},
   {id:'d3',cat:'Горячее',n:'Форель на гриле',p:690,off:false,w:'Соус из зелени, печёный картофель · 300 г'},
   {id:'d4',cat:'Горячее',n:'Утиная грудка с яблоками',p:780,off:false,w:'Яблоки, красный лук, тимьян · 280 г'},
   {id:'d5',cat:'Горячее',n:'Паста с грибами',p:520,off:false,w:'Сливки, пармезан, трюфельное масло · 300 г'},
   {id:'d6',cat:'Горячее',n:'Куриная котлета с пюре',p:450,off:false,w:'Картофельное пюре, соус · 280 г'},
   {id:'d7',cat:'Десерты',n:'Медовик',p:290,off:false,w:'Медовые коржи, сметанный крем · 130 г'},
   {id:'d8',cat:'Десерты',n:'Сырники со сметаной',p:310,off:false,w:'Сметана, ягодный соус · 180 г'}],
  services:[
   {id:'s1',n:'Замена масла и фильтра',p:1800,t:40},
   {id:'s2',n:'Диагностика ходовой',p:1200,t:30},
   {id:'s3',n:'Замена тормозных колодок',p:2400,t:90},
   {id:'s4',n:'Шиномонтаж, четыре колеса',p:2000,t:60},
   {id:'s5',n:'Компьютерная диагностика',p:1500,t:30},
   {id:'s6',n:'Развал‑схождение',p:2800,t:60}],
  promos:[
   {id:'p1',t:'Бизнес‑ланч 390 ₽ по будням',a:'2026-12-14',b:'2026-12-31',on:true},
   {id:'p2',t:'Десерт в подарок в день рождения',a:'2026-12-14',b:'2026-12-31',on:false},
   {id:'p3',t:'Глинтвейн к любому горячему',a:'2026-12-18',b:'2026-12-24',on:false}],
  events:[
   {id:'e1',n:'Вечер винила: диджей‑сет',d:'2026-12-17',tm:'20:00',x:false},
   {id:'e2',n:'Живая музыка: трио «Сквер»',d:'2026-12-18',tm:'21:00',x:false},
   {id:'e3',n:'Стендап‑вечер',d:'2026-12-19',tm:'20:30',x:false},
   {id:'e4',n:'Рождественский джаз',d:'2026-12-25',tm:'20:00',x:false},
   {id:'e5',n:'Новогодняя ночь',d:'2026-12-31',tm:'23:00',x:false}],
  masters:[{id:'m1',n:'Анна'},{id:'m2',n:'Ирина'}],
  days:['2026-12-14','2026-12-15','2026-12-16','2026-12-17','2026-12-18','2026-12-19'],
  busy:{},off:{'m2|2026-12-17':true},selDay:'2026-12-14',selMaster:'m1'
 };
 var SLOTS=['10:00','11:00','12:00','13:00','14:00','15:00','16:00','17:00','18:00'];
 D.masters.forEach(function(m,mi){D.days.forEach(function(dy,i){var a=mi?(i*3)%9:(i*2+1)%9,b=mi?(i*3+4)%9:(i*2+5)%9;D.busy[m.id+'|'+dy]=a===b?[SLOTS[a]]:[SLOTS[a],SLOTS[b]];});});
 var M=[
  {id:'menu',name:'Меню и стоп‑лист',biz:'Ресторан «Тмин»',intro:'Поставьте блюдо в стоп‑лист, и оно исчезнет с сайта. Цену можно поправить прямо в строке.'},
  {id:'price',name:'Цены и услуги',biz:'Автосервис «Гараж 12»',intro:'Поменяйте цену или время работы, и карточка услуги на сайте обновится.'},
  {id:'promo',name:'Акции',biz:'Ресторан «Тмин»',intro:'Включите готовую акцию или создайте новую. Баннер на сайте появится и пропадёт сразу.'},
  {id:'afisha',name:'Афиша и мероприятия',biz:'Бар «Янтарь»',intro:'Добавьте вечер или отмените существующий. Афиша на сайте перестроится сама.'},
  {id:'sched',name:'Расписание и запись',biz:'Студия «Ольха»',intro:'Закройте время или поставьте мастеру выходной. Свободные окна на сайте обновятся сразу.'}];
 var editing=null;
 function iso2ru(iso){var p=iso.split('-');return p[2]+'.'+p[1]+'.'+p[0];}
 function eb(kind,id){return '<button type="button" class="tb te" data-act="edit" data-kind="'+kind+'" data-id="'+id+'" data-k="ed:'+kind+id+'">Изменить</button>';}
 function ef(kind,id,fields){return '<form class="ef" data-edit="'+kind+'" data-id="'+id+'" novalidate>'+fields+'<p class="err" role="alert"></p><div class="ea"><button class="pb" type="submit">Сохранить</button><button type="button" class="tb" data-act="edit-cancel" data-k="ed:'+kind+id+'">Отмена</button></div></form>';}
 function fl(label,input){return '<label>'+label+input+'</label>';}
 function ti(name,val){return '<input type="text" maxlength="60" name="'+name+'" value="'+esc(val)+'">';}
 function ni(name,val,max){return '<input type="number" inputmode="numeric" min="0" max="'+max+'" name="'+name+'" value="'+(val===null?'':val)+'">';}
 function di(name,iso){return '<input type="text" inputmode="numeric" maxlength="10" placeholder="дд.мм.гггг" autocomplete="off" name="'+name+'" value="'+iso2ru(iso)+'" data-date>';}
 function isEd(kind,id){return editing&&editing.kind===kind&&editing.id===id;}
 function mod(id){for(var i=0;i<M.length;i++)if(M[i].id===id)return M[i];}
 function byId(a,id){for(var i=0;i<a.length;i++)if(a[i].id===id)return a[i];}

 /* ---- кабинет ---- */
 function sw(act,id,on,label,k){return '<button type="button" class="sw" role="switch" aria-checked="'+on+'" data-act="'+act+'" data-id="'+id+'" data-k="'+k+'"><span class="tr"></span><span class="sl">'+label+'</span></button>';}
 function cabMenu(){var s='<div class="cl">';D.dishes.forEach(function(d){
   s+='<div class="cr'+(d.off?' is-off':'')+'"><div class="cn"><b>'+esc(d.n)+'</b><span>'+d.cat+(d.off?' · в стоп‑листе':'')+'</span></div>'
    +'<label class="fld"><input type="number" inputmode="numeric" min="0" max="99999" value="'+(d.p===null?'':d.p)+'" data-in="dish-p" data-id="'+d.id+'" data-k="dishp:'+d.id+'" aria-label="Цена, '+esc(d.n)+'"><i>₽</i></label>'
    +sw('dish-off',d.id,d.off,'Стоп‑лист','dish:'+d.id)+'</div>';});
  return s+'</div>';}
 function cabMenu(){var s='<div class="cl">';D.dishes.forEach(function(d){
  if(isEd('dish',d.id)){s+='<div class="cr ed">'+ef('dish',d.id,fl('Название блюда',ti('n',d.n))+'<div class="two">'+fl('Цена, ₽',ni('p',d.p,99999))+fl('Раздел','<select name="cat">'+['Супы','Горячее','Десерты'].map(function(c){return '<option'+(c===d.cat?' selected':'')+'>'+c+'</option>';}).join('')+'</select>')+'</div>')+'</div>';return;}
  s+='<div class="cr'+(d.off?' is-off':'')+'"><div class="cn"><b>'+esc(d.n)+'</b><span>'+d.cat+(d.off?' · в стоп‑листе':'')+'</span></div>'
   +'<label class="fld"><input type="number" inputmode="numeric" min="0" max="99999" value="'+(d.p===null?'':d.p)+'" data-in="dish-p" data-id="'+d.id+'" data-k="dishp:'+d.id+'" aria-label="Цена, '+esc(d.n)+'"><i>₽</i></label>'
   +sw('dish-off',d.id,d.off,'Стоп‑лист','dish:'+d.id)+eb('dish',d.id)+'</div>';});
  return s+'</div>';}
 function cabPrice(){var s=demoBox()+'<div class="cl">';D.services.forEach(function(v){
  if(isEd('svc',v.id)){s+='<div class="cr ed">'+ef('svc',v.id,fl('Название услуги',ti('n',v.n))+'<div class="two">'+fl('Цена, ₽',ni('p',v.p,99999))+fl('Время, мин',ni('t',v.t,600))+'</div>')+'</div>';return;}
   s+='<div class="cr"><div class="cn"><b>'+esc(v.n)+'</b></div>'
    +'<label class="fld"><input type="number" inputmode="numeric" min="0" max="99999" value="'+(v.p===null?'':v.p)+'" data-in="svc-p" data-id="'+v.id+'" data-k="svcp:'+v.id+'" aria-label="Цена, '+esc(v.n)+'"><i>₽</i></label>'
    +'<label class="fld"><input type="number" inputmode="numeric" min="5" max="600" value="'+(v.t===null?'':v.t)+'" data-in="svc-t" data-id="'+v.id+'" data-k="svct:'+v.id+'" aria-label="Время, минут, '+esc(v.n)+'"><i>мин</i></label>'+eb('svc',v.id)+'</div>';});
  return s+'</div>';}
 function cabPromo(){var s='<div class="cl">';D.promos.forEach(function(p){
   if(isEd('promo',p.id)){s+='<div class="cr ed">'+ef('promo',p.id,fl('Название акции',ti('t',p.t))+'<div class="two">'+fl('С',di('a',p.a))+fl('По',di('b',p.b))+'</div>')+'</div>';return;}
  s+='<div class="cr"><div class="cn"><b>'+esc(p.t)+'</b><span>'+range(p.a,p.b)+'</span></div>'+sw('promo-on',p.id,p.on,'На сайте','promo:'+p.id)+eb('promo',p.id)+'</div>';});
  s+='</div><form class="cf" data-form="promo" novalidate><h3>Новая акция</h3>'
   +'<label>Название<input type="text" name="t" maxlength="60" placeholder="Например, кофе в подарок к десерту" data-k="promo-t"></label>'
   +'<div class="two"><label>С<input type="text" inputmode="numeric" maxlength="10" placeholder="дд.мм.гггг" autocomplete="off" name="a" value="14.12.2026" data-date></label><label>По<input type="text" inputmode="numeric" maxlength="10" placeholder="дд.мм.гггг" autocomplete="off" name="b" value="20.12.2026" data-date></label></div>'
   +'<p class="err" role="alert"></p><button class="pb" type="submit">Добавить акцию</button></form>';return s;}
 function evSort(){return D.events.slice().sort(function(a,b){return (a.d+a.tm)<(b.d+b.tm)?-1:1;});}
 function evWhen(e){var d=pd(e.d);return WD[d.getUTCDay()]+', '+dm(d)+' · '+e.tm;}
 function cabAfisha(){var s='<div class="cl">';evSort().forEach(function(e){
   if(isEd('ev',e.id)){s+='<div class="cr ed">'+ef('ev',e.id,fl('Название события',ti('n',e.n))+'<div class="two">'+fl('Дата',di('d',e.d))+fl('Время','<input type="time" name="tm" value="'+e.tm+'">')+'</div>')+'</div>';return;}
  s+='<div class="cr'+(e.x?' is-off':'')+'"><div class="cn"><b>'+esc(e.n)+'</b><span>'+evWhen(e)+(e.x?' · отменено':'')+'</span></div>'
    +'<div class="acts">'+eb('ev',e.id)+'<button type="button" class="tb" data-act="ev-x" data-id="'+e.id+'" data-k="ev:'+e.id+'">'+(e.x?'Вернуть':'Отменить')+'</button></div></div>';});
  s+='</div><form class="cf" data-form="event" novalidate><h3>Новое событие</h3>'
   +'<label>Название<input type="text" name="n" maxlength="60" placeholder="Например, вечер настольных игр" data-k="ev-n"></label>'
   +'<div class="two"><label>Дата<input type="text" inputmode="numeric" maxlength="10" placeholder="дд.мм.гггг" autocomplete="off" name="d" value="26.12.2026" data-date></label><label>Время<input type="time" name="tm" value="21:00"></label></div>'
   +'<p class="err" role="alert"></p><button class="pb" type="submit">Добавить событие</button></form>';return s;}
 function cabSched(){var m=byId(D.masters,D.selMaster),key=m.id+'|'+D.selDay,off=!!D.off[key],bz=D.busy[key]||[];
  var s='<p class="gl">Мастер</p><div class="seg" role="group" aria-label="Мастер">';
  D.masters.forEach(function(x){s+='<button type="button" aria-pressed="'+(x.id===D.selMaster)+'" data-act="s-master" data-id="'+x.id+'" data-k="sm:'+x.id+'">'+x.n+'</button>';});
  s+='</div><p class="gl">День</p><div class="chips" role="group" aria-label="День">';
  D.days.forEach(function(dy){var d=pd(dy);s+='<button type="button" aria-pressed="'+(dy===D.selDay)+'" data-act="s-day" data-id="'+dy+'" data-k="sd:'+dy+'">'+WD[d.getUTCDay()]+' '+d.getUTCDate()+'</button>';});
  s+='</div><div class="cr off-row"><div class="cn"><b>Выходной: '+m.n+'</b><span>'+WDL[pd(D.selDay).getUTCDay()]+', '+dm(pd(D.selDay))+'</span></div>'+sw('s-off',m.id,off,'Выходной','soff')+'</div>';
  s+='<p class="gl">Мастера</p><div class="cl">';D.masters.forEach(function(x){
   if(isEd('master',x.id)){s+='<div class="cr ed">'+ef('master',x.id,fl('Имя мастера',ti('n',x.n)))+'</div>';return;}
   s+='<div class="cr"><div class="cn"><b>'+esc(x.n)+'</b></div>'+eb('master',x.id)+'</div>';});s+='</div>';
  s+='<p class="gl">Время'+(off?' (выходной, запись закрыта)':'')+'</p><div class="slots'+(off?' dis':'')+'">';
  SLOTS.forEach(function(t){var b=bz.indexOf(t)>-1;s+='<button type="button" class="slb'+(b?' busy':'')+'" aria-pressed="'+b+'" data-act="slot" data-id="'+t+'" data-k="slot:'+t+'"'+(off?' disabled':'')+'><b>'+t+'</b><span>'+(b?'занято':'свободно')+'</span></button>';});
  return s+'</div>';}

 /* ---- сайт ---- */
 var touched={};
 var SK={menu:'tmin',price:'garage',promo:'tmin',afisha:'yantar',sched:'olha'};
 var IMG='assets/img/';
 function t(s){return nb(esc(s));}
 function pic(f,alt,pos,w,h){return '<img src="'+IMG+f+'" alt="'+alt+'" width="'+w+'" height="'+h+'" decoding="sync"'+(f==='dm-olha.webp'?' data-cursor="light"':'')+' style="object-position:'+pos+'">';}
 function kTop(logo,nav,cta){var n='';nav.forEach(function(x,i){n+='<span'+(i===0?' class="on"':'')+'>'+x+'</span>';});
  return '<header class="k-top"><span class="k-logo">'+logo+'</span><nav class="k-nav" aria-hidden="true">'+n+'</nav><span class="k-cta">'+cta+'</span></header>';}
 function kHero(img,kick,h1){return '<section class="k-hero">'+img+'<div class="k-ht"><p class="k-kick">'+t(kick)+'</p><h1 class="k-h1">'+h1+'</h1></div></section>';}
 var S1P=1800,PMAX=50000;
 function demoBox(){var o=byId(D.services,'s1');
  var s='<form class="dx" data-form="svcdemo" novalidate><p class="dx-h">Измените цену и'+NBS+'посмотрите, что увидит клиент</p><p class="dx-n">Данные учебные и'+NBS+'не'+NBS+'сохраняются.</p>'
   +'<label class="dx-l" for="dx-p">'+esc(o.n)+', ₽</label><div class="dx-r"><input id="dx-p" name="p" type="text" inputmode="numeric" autocomplete="off" value="'+(o.p===null?'':o.p)+'" aria-describedby="dx-err" data-k="svcdemo"><button type="submit" class="dx-go">Изменить</button></div>'
   +'<p class="err dx-err" id="dx-err" role="alert"></p>';
  if(D.demoDone){s+='<div class="dx-res" role="status"><p class="dx-ok">Готово! Клиент уже видит новую цену</p><div class="dx-b"><button type="button" class="dx-want" data-act="demo-want">Хочу такой сайт</button><button type="button" class="dx-reset" data-act="demo-reset" data-k="svcdemo">Сбросить</button></div></div>';}
  return s+'</form>';}
 function demoCheck(v){v=String(v).replace(/\s+/g,'');if(v==='')return {e:'Укажите цену'};if(!/^-?\d+$/.test(v))return {e:'Укажите цену целым числом'};var n=parseInt(v,10);if(n<0)return {e:'Цена не может быть меньше нуля'};if(n>PMAX)return {e:'Укажите цену от'+NBS+'0 до'+NBS+'50'+NBS+'000'+NBS+'₽'};return {n:n};}
 function goal(name,params){try{if(typeof window.aktGoal==='function')window.aktGoal(name,params);}catch(e){}}
 function demoChanged(m){var first=false;try{var k='akt_dc_'+m;if(!sessionStorage.getItem(k)){sessionStorage.setItem(k,'1');first=true;}}catch(e){}goal('demo_change',{module:m,first:first});}
 window.aktDemoCheck=demoCheck;
 var TMIN_H='Готовим на'+NBS+'открытом огне';
 function siteMenu(){var s=kTop('Тмин',['Меню','Вино','Афиша','Контакты'],'Забронировать')
   +kHero(pic('dm-tmin-menu.webp','Утиная грудка с овощами на тёмной тарелке','30% 40%',840,560),'Ресторан авторской кухни · ужин с 18:00',TMIN_H)
   +'<div class="k-body"><h2 class="k-h2">Меню</h2>',n=0;
  ['Супы','Горячее','Десерты'].forEach(function(c){var it=D.dishes.filter(function(d){return d.cat===c&&!d.off;});if(!it.length)return;n+=it.length;s+='<h3 class="k-cat">'+c+'</h3><ul class="k-menu">';
   it.forEach(function(d){s+='<li data-k="dish:'+d.id+'"><div class="k-row"><span class="k-n">'+t(d.n)+'</span><i class="k-dt"></i><b class="k-p">'+money(d.p)+'</b></div>'+(d.w?'<small>'+t(d.w)+'</small>':'')+'</li>';});s+='</ul>';});
  if(!n)s+='<p class="k-e">Сегодня всё разобрали. Завтра приготовим новое.</p>';return s+'</div>';}
 function siteSvc(){var s=kTop('ГАРАЖ <b>12</b>',['Цены','Шины','ТО','Отзывы'],'Записаться')
   +'<section class="k-hero">'+pic('dm-garage.webp','Пустой бокс мастерской с подъёмником под лампой','50% 40%',900,506)+'<div class="k-ht"><p class="k-kick">Пн–сб 8:00–20:00 · 4'+NBS+'подъёмника</p><h1 class="k-h1">Небольшая<br>мастерская<br><span>с'+NBS+'большим<br>опытом</span></h1></div></section>'
   +'<div class="k-body"><h2 class="k-h2">Услуги и цены</h2><ul class="k-pl">';
  D.services.forEach(function(v){s+='<li data-k="svc:'+v.id+'"'+(D.demoDone&&v.id==='s1'?' class="k-new"':'')+'><span class="k-n">'+t(v.n)+'</span><span class="k-t">'+(v.t===null?'—':v.t+NBS+'мин')+'</span><b class="k-p">'+money(v.p)+'</b></li>';});
  return s+'</ul><p class="k-note">Мастер сам смотрит машину и'+NBS+'объясняет, что'+NBS+'с'+NBS+'ней не'+NBS+'так. Лишних работ не'+NBS+'навязываем.</p><span class="k-btn">Записаться на время</span></div>';}
 function sitePromo(){var on=D.promos.filter(function(p){return p.on;}),s=kTop('Тмин',['Меню','Вино','Афиша','Контакты'],'Забронировать')
   +kHero(pic('dm-tmin-lunch.webp','Суп, салат и горячее на деревянном столе','50% 50%',840,437),'Ресторан авторской кухни · ужин с 18:00',TMIN_H)
   +'<div class="k-body"><h2 class="k-h2">Акции</h2>';
  on.forEach(function(p){s+='<div class="k-ban" data-k="promo:'+p.id+'"><b>'+t(p.t)+'</b><span>'+range(p.a,p.b)+'</span></div>';});
  if(!on.length)s+='<p class="k-e">Сейчас акций нет. Загляните позже.</p>';return s+'</div>';}
 function siteAfisha(){var s=kTop('Янтарь',['Коктейли','Афиша','Бар','Контакты'],'Забронировать')
   +kHero(pic('dm-yantar.webp','Коктейль с апельсиновой цедрой на барной стойке','50% 60%',840,505),'Коктейльный бар · с 18:00 до последнего гостя','Авторские коктейли, настойки и'+NBS+'живая музыка')
   +'<div class="k-body"><h2 class="k-h2">Афиша вечеров</h2>',it=evSort().filter(function(e){return !e.x;});
  it.forEach(function(e){var d=pd(e.d);s+='<div class="k-ev" data-k="ev:'+e.id+'"><div class="k-d"><b>'+d.getUTCDate()+'</b><span>'+MON[d.getUTCMonth()]+', '+WD[d.getUTCDay()]+'</span></div><div class="k-w"><b>'+t(e.n)+'</b><span>Начало в'+NBS+e.tm+'</span></div></div>';});
  if(!it.length)s+='<p class="k-e">Ближайших событий нет.</p>';return s+'</div>';}
 function siteSched(){var dd=pd(D.selDay),s=kTop('Ольха',['Услуги и'+NBS+'цены','Мастера','Акции','Контакты'],'Записаться')
   +'<section class="k-hero"><div class="k-ht"><p class="k-kick">Студия Ольха · ежедневно 9–21</p><h1 class="k-h1">Красота<br>без'+NBS+'спешки</h1></div>'+pic('dm-olha.webp','Девушка с короткой стрижкой у окна, рядом ваза с веткой','50% 25%',640,640)+'</section>'
   +'<div class="k-body"><p class="k-kick">Запись на '+WDL[dd.getUTCDay()]+', '+dm(dd)+'</p><h2 class="k-h2">Стрижка · 60'+NBS+'мин</h2>';
  D.masters.forEach(function(m){var key=m.id+'|'+D.selDay;s+='<div class="k-m" data-k="m:'+m.id+'"><div class="k-mh"><i>'+esc(m.n.charAt(0))+'</i><h3>'+esc(m.n)+'</h3></div>';
   if(D.off[key])s+='<p class="k-e">Выходной. Запись закрыта.</p>';
   else{s+='<div class="k-sl">';SLOTS.forEach(function(tm){var b=(D.busy[key]||[]).indexOf(tm)>-1;s+=b?'<span class="busy" data-k="slot:'+m.id+tm+'">'+tm+'<i class="sr"> занято</i></span>':'<span data-k="slot:'+m.id+tm+'">'+tm+'</span>';});s+='</div>';}
   s+='</div>';});return s+'</div>';}
 var CAB={menu:cabMenu,price:cabPrice,promo:cabPromo,afisha:cabAfisha,sched:cabSched},SITE={menu:siteMenu,price:siteSvc,promo:sitePromo,afisha:siteAfisha,sched:siteSched};

 /* ---- окно ---- */
 var root,box,cab,site,tabs,toastEl,updEl,segCab,segSite,cur='menu',last=null,tt,mq=window.matchMedia('(max-width:960px)');
 function build(){if(root)return;
  root=document.createElement('div');root.className='dm';root.innerHTML=
   '<div class="dm-box" role="dialog" aria-modal="true" aria-label="Демо кабинета администратора" data-pane="cab">'
   +'<div class="dm-top"><div class="dm-tabs" role="tablist" aria-label="Модули кабинета"></div><button type="button" class="dm-x">Закрыть</button></div>'
   +'<div class="dm-seg" role="group" aria-label="Что показать"><button type="button" data-pane="cab" aria-pressed="true">Кабинет</button><button type="button" data-pane="site" aria-pressed="false">Сайт</button></div>'
   +'<div class="dm-body"><section class="dm-cab" aria-label="Кабинет администратора"><div class="dm-cap">Кабинет администратора</div><div class="dm-in"></div></section>'
   +'<section class="dm-site" aria-label="Сайт, как его видит гость"><div class="dm-cap">Сайт, как его видит гость<span class="upd" hidden>Обновлено только что</span></div><div class="dm-st"></div></section></div>'
   +'<div class="dm-toast" role="status" aria-live="polite"></div></div>';
  document.body.appendChild(root);
  box=root.querySelector('.dm-box');cab=root.querySelector('.dm-in');site=root.querySelector('.dm-st');tabs=root.querySelector('.dm-tabs');toastEl=root.querySelector('.dm-toast');updEl=root.querySelector('.upd');
  segCab=root.querySelector('.dm-seg [data-pane=cab]');segSite=root.querySelector('.dm-seg [data-pane=site]');
  M.forEach(function(m){var b=document.createElement('button');b.type='button';b.setAttribute('role','tab');b.dataset.id=m.id;b.textContent=nb(m.name);tabs.appendChild(b);});
  tabs.addEventListener('click',function(e){var b=e.target.closest('[role=tab]');if(b&&b.dataset.id!==cur){setMod(b.dataset.id,true);goal('demo_open',{module:b.dataset.id,from:'tab'});}});
  tabs.addEventListener('keydown',function(e){var i=0;M.forEach(function(m,n){if(m.id===cur)i=n;});if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();i=(i+(e.key==='ArrowRight'?1:M.length-1))%M.length;setMod(M[i].id,true);}});
  root.querySelector('.dm-x').addEventListener('click',close);
  root.addEventListener('mousedown',function(e){if(e.target===root&&!mq.matches)close();});
  root.querySelector('.dm-seg').addEventListener('click',function(e){var b=e.target.closest('button');if(b)setPane(b.dataset.pane);});
  cab.addEventListener('click',onClick);cab.addEventListener('input',function(e){if(e.target.hasAttribute('data-date'))mask(e.target);});cab.addEventListener('input',onInput);cab.addEventListener('submit',onSubmit);
  root.addEventListener('keydown',onKey);
 }
 function setPane(p){box.dataset.pane=p;segCab.setAttribute('aria-pressed',p==='cab');segSite.setAttribute('aria-pressed',p==='site');if(p==='site'){segSite.classList.remove('new');segSite.textContent='Сайт';if(pend.length&&!setPane.busy){var kk=pend.slice();pend=[];setTimeout(function(){hl(kk);},60);}}
  var sc=root.querySelector(p==='site'?'.dm-site':'.dm-cab');if(sc)sc.scrollTop=0;}
 function setMod(id,focus){cur=id;editing=null;touched[id]=touched[id]||false;[].forEach.call(tabs.children,function(b){var on=b.dataset.id===id;b.setAttribute('aria-selected',on);b.tabIndex=on?0:-1;if(on&&focus)b.focus();if(on&&b.scrollIntoView)tabs.scrollLeft=Math.max(0,b.offsetLeft-20);});
  cab.innerHTML='<h2 class="dm-h">'+nb(mod(id).name)+'</h2><p class="dm-biz">'+mod(id).biz+'</p><div class="dm-cc">'+CAB[id]()+'</div>';
  renderSite();cab.parentNode.scrollTop=0;site.parentNode.scrollTop=0;root.querySelector('.dm-body').scrollTop=0;}
 function reveal(e){var sc=site.parentNode;if(!sc.getClientRects().length)return;var a=e.getBoundingClientRect(),b=sc.getBoundingClientRect();if(a.top<b.top+70)sc.scrollTop-=b.top+70-a.top;else if(a.bottom>b.bottom-24)sc.scrollTop+=a.bottom-b.bottom+24;}
 var pend=[],RM=window.matchMedia('(prefers-reduced-motion:reduce)');
 function addPend(k){if(k&&pend.indexOf(k)<0)pend.push(k);}
 function hl(keys){var first=null;keys.forEach(function(k){var e=site.querySelector('[data-k="'+k+'"]');if(!e)return;if(!first)first=e;e.classList.remove('flash','hl');void e.offsetWidth;e.classList.add('hl');setTimeout(function(){e.classList.remove('hl');},2300);});if(first){var sc=site.parentNode;if(sc.getClientRects().length){var a=first.getBoundingClientRect(),b=sc.getBoundingClientRect();if(a.top<b.top+70||a.bottom>b.bottom-24){var y=sc.scrollTop+a.top-b.top-b.height/3;sc.scrollTo({top:Math.max(0,y),behavior:RM.matches?'auto':'smooth'});}}}}
 function goSite(k){addPend(k);var keys=pend.slice();pend=[];if(mq.matches&&box.dataset.pane==='cab'){setPane.busy=1;setPane('site');setPane.busy=0;var ps=root.querySelector('.dm-site');ps.classList.remove('dm-enter');void ps.offsetWidth;ps.classList.add('dm-enter');setTimeout(function(){hl(keys);},RM.matches?0:260);}else hl(keys);}
 function renderSite(fk){site.parentNode.setAttribute('data-skin',SK[cur]);site.parentNode.setAttribute('data-cursor',SK[cur]==='olha'?'light':'dark');site.innerHTML=SITE[cur]();updEl.hidden=!touched[cur];if(fk){var e=site.querySelector('[data-k="'+fk+'"]');if(e){reveal(e);e.classList.remove('flash');void e.offsetWidth;e.classList.add('flash');}}}
 function rerenderCab(fk){var sc=cab.parentNode.scrollTop;root.querySelector('.dm-cc').innerHTML=CAB[cur]();cab.parentNode.scrollTop=sc;if(fk){var e=cab.querySelector('[data-k="'+fk+'"]');if(e&&!e.disabled)e.focus({preventScroll:true});}}
 function changed(fk,site_k){touched[cur]=true;demoChanged(cur);renderSite(site_k||fk);toast();if(mq.matches&&box.dataset.pane==='cab'){segSite.classList.add('new');segSite.textContent='Сайт: обновлено';}}
 var tt2;function toast(){clearTimeout(tt);toastEl.textContent='Готово, на сайте уже новое';toastEl.classList.add('on');tt=setTimeout(function(){toastEl.classList.remove('on');},mq.matches?2000:2800);}
 function num(v,max){if(v==='')return null;var n=parseInt(v,10);if(isNaN(n)||n<0)return null;return Math.min(n,max);}
 function onClick(e){var b=e.target.closest('[data-act]');if(!b||b.disabled)return;var a=b.dataset.act,id=b.dataset.id,k=b.dataset.k,o;
  if(a==='edit'){editing={kind:b.dataset.kind,id:id};rerenderCab();var f0=cab.querySelector('.ef input');if(f0)f0.focus({preventScroll:true});}
  else if(a==='demo-reset'){byId(D.services,'s1').p=S1P;D.demoDone=false;rerenderCab('svcdemo');renderSite();}
  else if(a==='demo-want'){last=null;close();var od=document.getElementById('order');if(od){od.scrollIntoView({block:'start'});var fi=od.querySelector('input,select,textarea');if(fi)fi.focus({preventScroll:true});}}
  else if(a==='edit-cancel'){editing=null;rerenderCab(k);}
  else if(a==='dish-off'){o=byId(D.dishes,id);o.off=!o.off;rerenderCab(k);changed(k);}
  else if(a==='promo-on'){o=byId(D.promos,id);o.on=!o.on;rerenderCab(k);changed(k);}
  else if(a==='ev-x'){o=byId(D.events,id);o.x=!o.x;rerenderCab(k);changed(k);}
  else if(a==='s-master'){D.selMaster=id;rerenderCab(k);renderSite();}
  else if(a==='s-day'){D.selDay=id;rerenderCab(k);renderSite();}
  else if(a==='s-off'){var key=D.selMaster+'|'+D.selDay;if(D.off[key])delete D.off[key];else D.off[key]=true;rerenderCab(k);changed(k,'m:'+D.selMaster);}
  else if(a==='slot'){var key2=D.selMaster+'|'+D.selDay,arr=D.busy[key2]||(D.busy[key2]=[]),i=arr.indexOf(id);if(i>-1)arr.splice(i,1);else arr.push(id);rerenderCab(k);changed(k,'slot:'+D.selMaster+id);}}
 var ttx;function onInput(e){var t=e.target,w=t.dataset.in;if(!w)return;var o;
  if(w==='dish-p'){o=byId(D.dishes,t.dataset.id);o.p=num(t.value,99999);}
  else if(w==='svc-p'){o=byId(D.services,t.dataset.id);o.p=num(t.value,99999);}
  else if(w==='svc-t'){o=byId(D.services,t.dataset.id);o.t=num(t.value,600);}
  else return;
  var fk=(w==='dish-p'?'dish:':'svc:')+t.dataset.id;touched[cur]=true;if(mq.matches)addPend(fk);renderSite(fk);clearTimeout(ttx);ttx=setTimeout(function(){toast();if(mq.matches&&box.dataset.pane==='cab'){segSite.classList.add('new');segSite.textContent='Сайт: обновлено';}},600);}
 function onSubmit(e){e.preventDefault();var f=e.target;if(f.dataset.form==='svcdemo'){demoSubmit(f);return;}if(f.dataset.edit){saveEdit(f);return;}var err=f.querySelector('.err');err.textContent='';var v=function(n){var el=f.elements[n];return el.hasAttribute('data-date')?ru2iso(el.value):el.value.trim();};
  var badDate=function(n){var el=f.elements[n];if(!el.hasAttribute('data-date'))return false;return !ru2iso(el.value);};
  if(f.dataset.form==='promo'){if(!v('t')){err.textContent='Напишите название акции.';f.elements.t.focus();return;}if(badDate('a')){err.textContent='Напишите дату начала в виде дд.мм.гггг.';f.elements.a.focus();return;}if(badDate('b')){err.textContent='Напишите дату окончания в виде дд.мм.гггг.';f.elements.b.focus();return;}if(v('b')<v('a')){err.textContent='Дата окончания не может быть раньше начала.';f.elements.b.focus();return;}
   var id='p'+(seq++);D.promos.unshift({id:id,t:v('t'),a:v('a'),b:v('b'),on:true});rerenderCab('promo-t');cab.querySelector('[name=t]').value='';changed('promo:'+id);}
  else{if(!v('n')){err.textContent='Напишите название события.';f.elements.n.focus();return;}if(badDate('d')){err.textContent='Напишите дату в виде дд.мм.гггг.';f.elements.d.focus();return;}if(!v('tm')){err.textContent='Укажите время.';return;}
   var id2='e'+(seq++);D.events.push({id:id2,n:v('n'),d:v('d'),tm:v('tm'),x:false});rerenderCab('ev-n');changed('ev:'+id2);}}
 function demoSubmit(f){var err=f.querySelector('.dx-err'),inp=f.elements.p,r=demoCheck(inp.value);err.textContent='';inp.removeAttribute('aria-invalid');
  if(r.e){err.textContent=r.e;inp.setAttribute('aria-invalid','true');inp.focus();return;}
  byId(D.services,'s1').p=r.n;D.demoDone=true;touched[cur]=true;rerenderCab('svcdemo');renderSite();demoChanged('price');goSite('svc:s1');}
 function saveEdit(f){var err=f.querySelector('.err'),kind=f.dataset.edit,id=f.dataset.id;err.textContent='';
  var v=function(n){var el=f.elements[n];return el.hasAttribute('data-date')?ru2iso(el.value):el.value.trim();};
  var bad=function(n){return f.elements[n].hasAttribute('data-date')&&!ru2iso(f.elements[n].value);};
  var fail=function(msg,n){err.textContent=msg;f.elements[n].focus();};
  var o,fk;
  if(kind==='dish'){o=byId(D.dishes,id);if(!v('n'))return fail('Напишите название блюда.','n');o.n=v('n');o.p=num(v('p'),99999);o.cat=f.elements.cat.value;fk='dish:'+id;}
  else if(kind==='svc'){o=byId(D.services,id);if(!v('n'))return fail('Напишите название услуги.','n');o.n=v('n');o.p=num(v('p'),99999);o.t=num(v('t'),600);fk='svc:'+id;}
  else if(kind==='promo'){o=byId(D.promos,id);if(!v('t'))return fail('Напишите название акции.','t');if(bad('a'))return fail('Напишите дату начала в виде дд.мм.гггг.','a');if(bad('b'))return fail('Напишите дату окончания в виде дд.мм.гггг.','b');if(v('b')<v('a'))return fail('Дата окончания не может быть раньше начала.','b');o.t=v('t');o.a=v('a');o.b=v('b');fk='promo:'+id;}
  else if(kind==='ev'){o=byId(D.events,id);if(!v('n'))return fail('Напишите название события.','n');if(bad('d'))return fail('Напишите дату в виде дд.мм.гггг.','d');if(!v('tm'))return fail('Укажите время.','tm');o.n=v('n');o.d=v('d');o.tm=v('tm');fk='ev:'+id;}
  else if(kind==='master'){o=byId(D.masters,id);if(!v('n'))return fail('Напишите имя мастера.','n');o.n=v('n');fk='m:'+id;}
  editing=null;rerenderCab('ed:'+kind+id);if(kind==='svc'||kind==='dish'){touched[cur]=true;demoChanged(cur);renderSite();goSite(fk);}else changed(fk);}
 function focusables(){return [].filter.call(root.querySelectorAll('button,input,a[href],select,textarea,[tabindex]:not([tabindex="-1"])'),function(el){return !el.disabled&&el.offsetParent!==null&&el.tabIndex>=0;});}
 function onKey(e){if(e.key==='Escape'){e.preventDefault();close();return;}
  if(e.key==='Tab'){var f=focusables();if(!f.length)return;var a=document.activeElement,i=f.indexOf(a);if(e.shiftKey&&(i<=0)){e.preventDefault();f[f.length-1].focus();}else if(!e.shiftKey&&(i===f.length-1||i<0)){e.preventDefault();f[0].focus();}}}
 function others(on){[].forEach.call(document.body.children,function(el){if(el===root)return;if(on){el.setAttribute('inert','');}else el.removeAttribute('inert');});}
 function open(id,trigger,from){build();last=trigger;var was=root.classList.contains('open');setPane('cab');setMod(id,false);root.classList.add('open');document.documentElement.classList.add('dm-lock');others(true);
  var t=tabs.querySelector('[aria-selected=true]');if(t)t.focus({preventScroll:true});
  if(!was)goal('demo_open',{module:id,from:from||(trigger&&trigger.dataset.from)||'cabinet'});
  if(id==='price'&&from==='hash'){var di=cab.querySelector('#dx-p');if(di)di.focus({preventScroll:true});}
  if(id==='price'&&from==='hash_price_request'){if(mq.matches)setPane('site');toast('Так клиент видит прайс — откройте «Кабинет», чтобы поменять цену за 30 секунд');var di2=cab.querySelector('#dx-p');if(di2&&!mq.matches)di2.focus({preventScroll:true});}}
 function close(){if(!root||!root.classList.contains('open'))return;root.classList.remove('open');document.documentElement.classList.remove('dm-lock');others(false);toastEl.classList.remove('on');if(last&&last.focus)last.focus();if((location.hash==='#demo-price'||location.hash==='#price-request'||location.hash==='#price')&&history.replaceState)history.replaceState(null,'',location.pathname+location.search);}
 window.aktDemo={open:open};
 document.addEventListener('click',function(e){var b=e.target.closest('[data-demo]');if(b){e.preventDefault();open(b.dataset.demo,b);}});
})();
