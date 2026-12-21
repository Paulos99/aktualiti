(function(){
"use strict";
var SRC_LBL = {text:"текст", voice:"голосовое", call:"звонок"};
var state = {config:null, messages:[], summary:"", voices:[]};
var busy = false;
var rec = null; // запись голосового (PCM16 -> WAV)
var call = null; // живой голосовой звонок (WebSocket + Web Audio PCM16)

function fmtTime(ts){
  if(!ts)return "";
  return AKT.date(ts)+" в "+AKT.time(ts);
}

function encodeWav(samples, sampleRate){
  var buf = new ArrayBuffer(44 + samples.length * 2);
  var v = new DataView(buf);
  function ws(off, s){for(var i=0;i<s.length;i++)v.setUint8(off+i,s.charCodeAt(i));}
  ws(0,"RIFF"); v.setUint32(4,36+samples.length*2,true); ws(8,"WAVE");
  ws(12,"fmt "); v.setUint32(16,16,true); v.setUint16(20,1,true); v.setUint16(22,1,true);
  v.setUint32(24,sampleRate,true); v.setUint32(28,sampleRate*2,true); v.setUint16(32,2,true); v.setUint16(34,16,true);
  ws(36,"data"); v.setUint32(40,samples.length*2,true);
  var off = 44;
  for(var i=0;i<samples.length;i++,off+=2){
    var s = Math.max(-1, Math.min(1, samples[i]));
    v.setInt16(off, s<0 ? s*0x8000 : s*0x7FFF, true);
  }
  return new Uint8Array(buf);
}

function downsample(floatBuf, inRate, outRate){
  if(inRate===outRate)return floatBuf;
  var ratio = inRate / outRate;
  var len = Math.round(floatBuf.length / ratio);
  var out = new Float32Array(len);
  var offOut = 0, offIn = 0;
  while(offOut < len){
    var next = Math.round((offOut + 1) * ratio);
    var acc = 0, cnt = 0;
    for(var i=offIn; i<next && i<floatBuf.length; i++){acc += floatBuf[i]; cnt++;}
    out[offOut] = cnt ? acc / cnt : 0;
    offOut++; offIn = next;
  }
  return out;
}

function u8ToB64(u8){
  var s = "";
  for(var i=0;i<u8.length;i+=8192) s += String.fromCharCode.apply(null, u8.subarray(i, i+8192));
  return btoa(s);
}

function b64ToInt16(b64){
  var bin = atob(b64);
  var len = bin.length;
  var u8 = new Uint8Array(len);
  for(var i=0;i<len;i++) u8[i] = bin.charCodeAt(i);
  return new Int16Array(u8.buffer);
}

function renderMsg(m){
  var role = m.role === "assistant" ? "assistant" : "user";
  var src = SRC_LBL[m.source] || "текст";
  var toolsHtml = "";
  if(m.tools && m.tools.length){
    toolsHtml = '<div class="al-tools">'+m.tools.map(function(t){
      return '<span class="al-tool '+(t.ok===false?"err":"ok")+'">MCP: '+AKT.h(t.name)+'</span>';
    }).join("")+'</div>';
  }
  var audioHtml = m.audio_id ? '<div class="al-audio" data-audio="'+AKT.h(m.audio_id)+'"><button class="btn quiet" type="button" data-play="'+AKT.h(m.audio_id)+'">Прослушать голосовое</button></div>' : "";
  return '<article class="al-msg '+role+'">'+
    '<div class="al-meta"><b>'+AKT.h(m.author || (role==="assistant"?"Алиса":"Команда"))+'</b><span>'+AKT.h(fmtTime(m.ts))+'</span><span class="al-src">'+src+'</span></div>'+
    '<div class="al-txt">'+AKT.h(m.text || "")+'</div>'+audioHtml+toolsHtml+
  '</article>';
}

function renderFeed(feed){
  if(!state.messages.length){
    feed.innerHTML = '<div class="al-empty"><b>Общий чат команды с Алисой</b><p>Напишите вопрос, запишите голосовое или начните живой звонок. Алиса помнит общий контекст и может проверять статьи, брифы и аналитику по MCP.</p></div>';
    return;
  }
  feed.innerHTML = state.messages.map(renderMsg).join("");
  AKT.$$("[data-play]", feed).forEach(function(btn){
    btn.onclick = function(){
      var id = btn.dataset.play;
      btn.disabled = true; btn.textContent = "Загружаем…";
      AKT.api("GET", "/assistant/audio/"+id).then(function(d){
        var bin = atob(d.data), u8 = new Uint8Array(bin.length);
        for(var i=0;i<bin.length;i++) u8[i]=bin.charCodeAt(i);
        var url = URL.createObjectURL(new Blob([u8], {type: d.type || "audio/wav"}));
        var box = btn.parentNode;
        box.innerHTML = '<audio controls autoplay src="'+url+'"></audio>';
      }).catch(function(e){btn.disabled=false; btn.textContent="Прослушать голосовое"; AKT.toast(e.message,true);});
    };
  });
  feed.scrollTop = feed.scrollHeight;
}

function stopVoiceRec(cancel, onReady){
  if(!rec)return;
  var r = rec; rec = null;
  clearInterval(r.timer);
  try{r.proc.disconnect(); r.src.disconnect(); r.stream.getTracks().forEach(function(t){t.stop();}); r.ctx.close();}catch(e){}
  if(cancel || !r.chunks.length){if(onReady)onReady(null); return;}
  var total = 0; r.chunks.forEach(function(c){total += c.length;});
  var merged = new Float32Array(total), off = 0;
  r.chunks.forEach(function(c){merged.set(c, off); off += c.length;});
  var pcm16 = downsample(merged, r.sampleRate, 16000);
  var wav = encodeWav(pcm16, 16000);
  if(onReady)onReady(wav);
}

function stopLiveCall(bar, feed, btnCall){
  if(!call)return;
  var c = call; call = null;
  clearInterval(c.timer);
  try{if(c.ws && c.ws.readyState < 2)c.ws.close();}catch(e){}
  try{c.proc.disconnect(); c.src.disconnect(); c.stream.getTracks().forEach(function(t){t.stop();}); c.ctx.close();}catch(e){}
  bar.hidden = true;
  btnCall.textContent = "Голосовой звонок";
  btnCall.disabled = false;
  if(c.logItems.length){
    AKT.api("POST", "/assistant/realtime-log", {items: c.logItems}).then(function(){
      return AKT.api("GET", "/assistant/state");
    }).then(function(d){
      state = d; renderFeed(feed);
      AKT.toast("Расшифровка звонка сохранена в общий чат");
    }).catch(function(e){AKT.toast(e.message, true);});
  }
}

function startLiveCall(bar, stEl, tmEl, btnMute, btnHang, feed, btnCall){
  btnCall.disabled = true;
  btnCall.textContent = "Подключаем…";
  AKT.api("POST", "/assistant/realtime-ticket", {}).then(function(t){
    if(!t.ws_url) throw new Error("Не указан адрес WebSocket-прокси в настройках «Промпт и правила»");
    var wsUrl = t.ws_url.replace(/^http/i, "ws") + (t.ws_url.indexOf("?")>=0 ? "&" : "?") + "ticket=" + encodeURIComponent(t.ticket);
    return navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true, noiseSuppression:true, autoGainControl:true}}).then(function(stream){
      var ctx = new (window.AudioContext || window.webkitAudioContext)();
      var src = ctx.createMediaStreamSource(stream);
      var proc = ctx.createScriptProcessor(4096, 1, 1);
      var ws = new WebSocket(wsUrl);
      var nextPlay = 0;
      var muted = false;
      var started = Date.now();
      var logItems = [];
      var curBot = "";

      call = {ws:ws, ctx:ctx, src:src, proc:proc, stream:stream, logItems:logItems, timer:null};
      bar.hidden = false;
      stEl.textContent = "Подключаем Алису…";
      btnCall.textContent = "Идёт звонок";
      call.timer = setInterval(function(){
        var sec = Math.floor((Date.now()-started)/1000);
        tmEl.textContent = ("0"+Math.floor(sec/60)).slice(-2)+":"+("0"+(sec%60)).slice(-2);
      }, 1000);

      btnMute.onclick = function(){
        muted = !muted;
        btnMute.textContent = muted ? "Включить микрофон" : "Выключить микрофон";
      };
      btnHang.onclick = function(){ stopLiveCall(bar, feed, btnCall); };

      function playPcm(int16){
        var f32 = new Float32Array(int16.length);
        for(var i=0;i<int16.length;i++) f32[i] = int16[i] / 32768;
        var b = ctx.createBuffer(1, f32.length, 24000);
        b.getChannelData(0).set(f32);
        var s = ctx.createBufferSource();
        s.buffer = b; s.connect(ctx.destination);
        if(nextPlay < ctx.currentTime + 0.05) nextPlay = ctx.currentTime + 0.1;
        s.start(nextPlay);
        nextPlay += b.duration;
      }

      ws.onopen = function(){
        stEl.textContent = "Слушаю…";
        proc.onaudioprocess = function(e){
          if(muted || ws.readyState !== 1) return;
          var ds = downsample(e.inputBuffer.getChannelData(0), ctx.sampleRate, 24000);
          var i16 = new Int16Array(ds.length);
          for(var i=0;i<ds.length;i++){
            var x = Math.max(-1, Math.min(1, ds[i]));
            i16[i] = x < 0 ? x * 0x8000 : x * 0x7FFF;
          }
          ws.send(JSON.stringify({type:"input_audio_buffer.append", audio: u8ToB64(new Uint8Array(i16.buffer))}));
        };
        src.connect(proc); proc.connect(ctx.destination);
      };

      ws.onmessage = function(ev){
        var d; try{d = JSON.parse(ev.data);}catch(e){return;}
        if(d.type === "akt.ready"){ stEl.textContent = "Алиса на связи — говорите"; }
        else if(d.type === "input_audio_buffer.speech_started"){ stEl.textContent = "Слушаю…"; nextPlay = 0; }
        else if(d.type === "response.output_audio.delta" || d.type === "response.audio.delta"){
          stEl.textContent = "Алиса говорит…";
          if(d.delta) playPcm(b64ToInt16(d.delta));
        }
        else if(d.type === "response.output_audio_transcript.delta" || d.type === "response.audio_transcript.delta"){
          curBot += d.delta || "";
        }
        else if(d.type === "response.done"){
          stEl.textContent = "Слушаю…";
          if(curBot.trim()){ logItems.push({role:"assistant", text:curBot.trim(), ts:Math.floor(Date.now()/1000)}); curBot=""; }
        }
        else if(d.type === "conversation.item.input_audio_transcription.completed" && d.transcript){
          logItems.push({role:"user", text:d.transcript.trim(), ts:Math.floor(Date.now()/1000)});
        }
        else if(d.type === "akt.tool"){
          AKT.toast("MCP в звонке: "+d.name);
        }
        else if(d.type === "error"){
          AKT.toast((d.error && d.error.message) || "Ошибка голосового соединения", true);
        }
      };

      ws.onerror = function(){ AKT.toast("Не удалось открыть голосовое соединение", true); stopLiveCall(bar, feed, btnCall); };
      ws.onclose = function(){ if(call) stopLiveCall(bar, feed, btnCall); };
    });
  }).catch(function(e){
    btnCall.disabled = false; btnCall.textContent = "Голосовой звонок";
    AKT.toast(e.message || "Не удалось начать звонок", true);
  });
}

function view(){
  document.title = "Алиса — кабинет Актуалити";
  var pg = AKT.shell("al");
  pg.innerHTML =
    '<div class="ph al-head"><div><h1>Алиса</h1><p>Один общий чат команды с памятью, голосом и доступом к кабинету по MCP</p></div>'+
    '<div class="ph-acts"><button class="btn primary" id="al-call-btn" type="button">Голосовой звонок</button><button class="btn" id="al-cfg-btn" type="button">Промпт и правила</button></div></div>'+
    '<div class="al-wrap">'+
      '<div class="al-call" id="al-call-bar" hidden>'+
        '<div class="al-call-st"><span class="al-dot"></span><span id="al-call-st">Подключаем…</span><span id="al-call-tm">00:00</span></div>'+
        '<div class="al-call-acts"><button class="btn" id="al-mute" type="button">Выключить микрофон</button><button class="btn hang" id="al-hang" type="button">Завершить</button></div>'+
      '</div>'+
      '<div class="al-feed" id="al-feed"><p class="load">Загружаем общий чат…</p></div>'+
      '<div class="al-bar">'+
        '<div class="al-rec" id="al-rec-bar" hidden><span>Идёт запись голосового: <b id="al-rec-tm">00:00</b></span><div class="al-rec-acts"><button class="btn quiet" id="al-rec-cancel" type="button">Отмена</button><button class="btn primary" id="al-rec-send" type="button">Отправить</button></div></div>'+
        '<div class="al-row">'+
          '<textarea id="al-inp" rows="1" placeholder="Напишите Алисе…"></textarea>'+
          '<button class="btn" id="al-voice" type="button">Голосовое</button>'+
          '<button class="btn primary" id="al-send" type="button">Отправить</button>'+
        '</div>'+
      '</div>'+
    '</div>'+
    '<div class="al-drawer-bg" id="al-drawer-bg" hidden>'+
      '<div class="al-drawer">'+
        '<div class="al-drawer-h"><h2>Промпт и правила</h2><button class="btn quiet" id="al-cfg-close" type="button">Закрыть</button></div>'+
        '<div class="al-f"><label for="al-prompt">Системный промпт (роль и контекст)</label><textarea id="al-prompt"></textarea></div>'+
        '<div class="al-f"><label for="al-rules">Правила общения</label><textarea id="al-rules"></textarea></div>'+
        '<div class="al-f"><label for="al-model">Текстовая модель</label><select id="al-model"><option value="aliceai-llm">Alice AI LLM (основная)</option><option value="aliceai-llm-flash">Alice AI LLM Flash (быстрая)</option></select></div>'+
        '<div class="al-f"><label for="al-voice-sel">Голос для живого звонка (Realtime API)</label><select id="al-voice-sel"></select></div>'+
        '<label class="al-chk"><input type="checkbox" id="al-mcp"> Подключить MCP кабинета (статьи, брифы, аналитика)</label>'+
        '<div class="al-f"><label for="al-ws">Адрес WebSocket-прокси для звонка</label><input type="text" id="al-ws" placeholder="wss://…/ws"></div>'+
        '<div class="al-f"><label>Текущая авто-память общего чата</label><div class="al-mem" id="al-mem">Память заполнится автоматически, когда в чате накопится больше 24 сообщений.</div></div>'+
        '<button class="btn primary" id="al-cfg-save" type="button">Сохранить настройки</button>'+
      '</div>'+
    '</div>';

  var feed = AKT.$("#al-feed", pg);
  var inp = AKT.$("#al-inp", pg);
  var btnSend = AKT.$("#al-send", pg);
  var btnVoice = AKT.$("#al-voice", pg);
  var btnCall = AKT.$("#al-call-btn", pg);
  var recBar = AKT.$("#al-rec-bar", pg);
  var recTm = AKT.$("#al-rec-tm", pg);
  var drawerBg = AKT.$("#al-drawer-bg", pg);

  function fillConfig(){
    var c = state.config || {};
    AKT.$("#al-prompt", pg).value = c.system_prompt || "";
    AKT.$("#al-rules", pg).value = c.rules || "";
    AKT.$("#al-model", pg).value = c.model || "aliceai-llm";
    AKT.$("#al-mcp", pg).checked = c.mcp_enabled !== false;
    AKT.$("#al-ws", pg).value = c.ws_url || "";
    var vs = AKT.$("#al-voice-sel", pg);
    var list = (state.voices && state.voices.length) ? state.voices : ["alena","dasha","kirill","marina","filipp"];
    vs.innerHTML = list.map(function(v){return '<option value="'+AKT.h(v)+'">'+AKT.h(v)+'</option>';}).join("");
    vs.value = c.voice || "alena";
    AKT.$("#al-mem", pg).textContent = state.summary || "Память заполнится автоматически, когда в чате накопится больше 24 сообщений.";
  }

  function setBusy(on, label){
    busy = on;
    btnSend.disabled = on;
    btnVoice.disabled = on;
    btnSend.textContent = on ? (label || "Думает…") : "Отправить";
  }

  function sendText(){
    var text = inp.value.trim();
    if(!text || busy)return;
    inp.value = "";
    setBusy(true, "Думает…");
    AKT.api("POST", "/assistant/message", {text:text}).then(function(d){
      state.messages.push(d.user_message, d.assistant_message);
      if(d.summary !== undefined) state.summary = d.summary;
      renderFeed(feed);
    }).catch(function(e){
      inp.value = text;
      AKT.toast(e.message, true);
    }).then(function(){ setBusy(false); });
  }

  btnSend.onclick = sendText;
  inp.onkeydown = function(e){
    if(e.key === "Enter" && !e.shiftKey){ e.preventDefault(); sendText(); }
  };

  btnVoice.onclick = function(){
    if(busy || rec)return;
    if(!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia){
      AKT.toast("Браузер не поддерживает запись с микрофона", true); return;
    }
    navigator.mediaDevices.getUserMedia({audio:true}).then(function(stream){
      var ctx = new (window.AudioContext || window.webkitAudioContext)();
      var src = ctx.createMediaStreamSource(stream);
      var proc = ctx.createScriptProcessor(4096, 1, 1);
      var chunks = [];
      var started = Date.now();
      proc.onaudioprocess = function(e){
        chunks.push(new Float32Array(e.inputBuffer.getChannelData(0)));
        if((Date.now()-started) >= 29000){ AKT.$("#al-rec-send", pg).click(); }
      };
      src.connect(proc); proc.connect(ctx.destination);
      recBar.hidden = false; recTm.textContent = "00:00";
      var timer = setInterval(function(){
        var sec = Math.floor((Date.now()-started)/1000);
        recTm.textContent = ("0"+Math.floor(sec/60)).slice(-2)+":"+("0"+(sec%60)).slice(-2);
      }, 500);
      rec = {stream:stream, ctx:ctx, src:src, proc:proc, chunks:chunks, sampleRate:ctx.sampleRate, timer:timer};
    }).catch(function(e){ AKT.toast("Нет доступа к микрофону: "+e.message, true); });
  };

  AKT.$("#al-rec-cancel", pg).onclick = function(){
    recBar.hidden = true;
    stopVoiceRec(true);
  };
  AKT.$("#al-rec-send", pg).onclick = function(){
    recBar.hidden = true;
    stopVoiceRec(false, function(wav){
      if(!wav)return;
      setBusy(true, "Распознаём…");
      AKT.api("POST", "/assistant/voice", {audio: u8ToB64(wav), mime:"audio/wav", sample_rate:16000}).then(function(d){
        state.messages.push(d.user_message, d.assistant_message);
        if(d.summary !== undefined) state.summary = d.summary;
        renderFeed(feed);
      }).catch(function(e){ AKT.toast(e.message, true); })
      .then(function(){ setBusy(false); });
    });
  };

  btnCall.onclick = function(){
    if(call){ stopLiveCall(AKT.$("#al-call-bar", pg), feed, btnCall); return; }
    startLiveCall(
      AKT.$("#al-call-bar", pg), AKT.$("#al-call-st", pg), AKT.$("#al-call-tm", pg),
      AKT.$("#al-mute", pg), AKT.$("#al-hang", pg), feed, btnCall
    );
  };

  AKT.$("#al-cfg-btn", pg).onclick = function(){ fillConfig(); drawerBg.hidden = false; };
  AKT.$("#al-cfg-close", pg).onclick = function(){ drawerBg.hidden = true; };
  drawerBg.onclick = function(e){ if(e.target === drawerBg) drawerBg.hidden = true; };
  AKT.$("#al-cfg-save", pg).onclick = function(){
    var patch = {
      system_prompt: AKT.$("#al-prompt", pg).value,
      rules: AKT.$("#al-rules", pg).value,
      model: AKT.$("#al-model", pg).value,
      voice: AKT.$("#al-voice-sel", pg).value,
      mcp_enabled: AKT.$("#al-mcp", pg).checked,
      ws_url: AKT.$("#al-ws", pg).value.trim()
    };
    AKT.api("PUT", "/assistant/config", patch).then(function(c){
      state.config = c;
      drawerBg.hidden = true;
      AKT.toast("Настройки Алисы сохранены");
    }).catch(function(e){ AKT.toast(e.message, true); });
  };

  AKT.api("GET", "/assistant/state").then(function(d){
    state = d;
    renderFeed(feed);
  }).catch(function(e){
    feed.innerHTML = '<div class="note">'+AKT.h(e.message)+'</div>';
  });
}

window.AKTAssistant = {view: view};
})();
