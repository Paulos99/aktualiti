(function(){
var sel=document.getElementById('f-sphere');if(!sel)return;
var form=sel.form,label=form.querySelector('label[for=f-sphere]');
var opts=[].slice.call(sel.options),otherOpt=opts.filter(function(o){return o.text.trim()==='Другое';})[0];
sel.classList.add('ns-native');sel.tabIndex=-1;sel.setAttribute('aria-hidden','true');
var wrap=document.createElement('div');wrap.className='ns';
var btn=document.createElement('button');btn.type='button';btn.className='ns-btn';btn.id='f-sphere-btn';
btn.setAttribute('aria-haspopup','listbox');btn.setAttribute('aria-expanded','false');btn.setAttribute('aria-controls','f-sphere-list');
if(label){label.id=label.id||'f-sphere-label';label.htmlFor='f-sphere-btn';btn.setAttribute('aria-labelledby',label.id+' f-sphere-btn');}
btn.innerHTML='<span class="ns-val"></span><span class="ns-ch" aria-hidden="true"></span>';
var val=btn.querySelector('.ns-val');
var list=document.createElement('ul');list.className='ns-list';list.id='f-sphere-list';list.setAttribute('role','listbox');list.tabIndex=-1;
if(label)list.setAttribute('aria-labelledby',label.id);
var items=opts.map(function(o,i){var li=document.createElement('li');li.id='f-sphere-opt-'+i;li.setAttribute('role','option');li.textContent=o.text;list.appendChild(li);return li;});
wrap.appendChild(btn);wrap.appendChild(list);sel.parentNode.insertBefore(wrap,sel.nextSibling);
// поле «Ваша сфера»
var ow=document.createElement('div');ow.className='ns-other';ow.setAttribute('aria-hidden','true');
ow.innerHTML='<div><label for="f-sphere-other">Ваша сфера</label><input id="f-sphere-other" type="text" maxlength="80" placeholder="Например, фитнес-студия" autocomplete="off" disabled></div>';
wrap.parentNode.insertBefore(ow,wrap.nextSibling);
var other=ow.querySelector('input'),rm=window.matchMedia('(prefers-reduced-motion:reduce)').matches;
var open=false,act=sel.selectedIndex,typed='',typeT=0;
function isOther(){return otherOpt&&sel.selectedIndex===opts.indexOf(otherOpt);}
function sync(){
 val.textContent=sel.options[sel.selectedIndex].text;
 items.forEach(function(li,i){li.setAttribute('aria-selected',i===sel.selectedIndex?'true':'false');});
 var o=isOther();
 ow.classList.toggle('on',o);ow.setAttribute('aria-hidden',o?'false':'true');other.disabled=!o;
 if(o)other.required=true;else{other.required=false;other.classList.remove('bad');}
 return o;
}
function setAct(i){act=Math.max(0,Math.min(items.length-1,i));items.forEach(function(li,k){li.classList.toggle('act',k===act);});list.setAttribute('aria-activedescendant',items[act].id);
 var li=items[act];if(li.offsetTop<list.scrollTop)list.scrollTop=li.offsetTop;else if(li.offsetTop+li.offsetHeight>list.scrollTop+list.clientHeight)list.scrollTop=li.offsetTop+li.offsetHeight-list.clientHeight;}
function doOpen(){if(open)return;open=true;wrap.classList.add('open');btn.setAttribute('aria-expanded','true');setAct(sel.selectedIndex);list.focus({preventScroll:true});}
function doClose(back){if(!open)return;open=false;wrap.classList.remove('open');btn.setAttribute('aria-expanded','false');if(back)btn.focus({preventScroll:true});}
function choose(i,fromUser){sel.selectedIndex=i;sel.dispatchEvent(new Event('change',{bubbles:true}));var o=sync();doClose(true);
 if(o&&fromUser){setTimeout(function(){other.focus({preventScroll:true});other.scrollIntoView({block:'nearest',behavior:rm?'auto':'smooth'});},rm?0:120);}}
btn.addEventListener('click',function(){open?doClose(true):doOpen();});
btn.addEventListener('keydown',function(e){var k=e.key;
 if(k==='ArrowDown'||k==='ArrowUp'){e.preventDefault();doOpen();}
 else if(k==='Home'||k==='End'){e.preventDefault();doOpen();setAct(k==='Home'?0:items.length-1);}});
list.addEventListener('keydown',function(e){var k=e.key;
 if(k==='ArrowDown'){e.preventDefault();setAct(act+1);}
 else if(k==='ArrowUp'){e.preventDefault();setAct(act-1);}
 else if(k==='Home'){e.preventDefault();setAct(0);}
 else if(k==='End'){e.preventDefault();setAct(items.length-1);}
 else if(k==='Enter'||k===' '){e.preventDefault();choose(act,true);}
 else if(k==='Escape'){e.preventDefault();doClose(true);}
 else if(k==='Tab'){doClose(false);}
 else if(k.length===1&&!e.ctrlKey&&!e.metaKey&&!e.altKey){clearTimeout(typeT);typed+=k.toLowerCase();typeT=setTimeout(function(){typed='';},600);
  for(var j=0;j<items.length;j++){var n=(act+ (typed.length>1?0:1)+j)%items.length;if(items[n].textContent.toLowerCase().indexOf(typed)===0){setAct(n);break;}}}});
list.addEventListener('pointermove',function(e){var li=e.target.closest('[role=option]');if(li)setAct(items.indexOf(li));});
list.addEventListener('click',function(e){var li=e.target.closest('[role=option]');if(li)choose(items.indexOf(li),true);});
document.addEventListener('pointerdown',function(e){if(open&&!wrap.contains(e.target))doClose(false);});
wrap.addEventListener('focusout',function(e){if(open&&e.relatedTarget&&!wrap.contains(e.relatedTarget))doClose(false);});
other.addEventListener('input',function(){other.classList.remove('bad');});
// при отправке в поле sphere уходит «Другое: <текст>»
form.addEventListener('submit',function(e){
 if(!isOther()){if(otherOpt)otherOpt.value='Другое';return;}
 var t=other.value.trim();
 if(!t){e.preventDefault();e.stopImmediatePropagation();other.classList.add('bad');other.focus();return;}
 otherOpt.value='Другое: '+t;
},true);
sync();
})();
