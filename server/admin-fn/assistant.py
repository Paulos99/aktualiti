"""Встроенный ассистент «Алиса» в кабинете aktuality.ru/admin/.

Один общий чат без создания нового (assistant/chat.json), общие промпт и правила
(assistant/config.json), память (summary + последние реплики), вызов Alice AI LLM
через Yandex AI Studio Responses API с инструментами MCP кабинета, распознавание
голосовых сообщений через SpeechKit STT, выдача HMAC-тикетов и сохранение
расшифровки живых звонков Realtime API.
"""
import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

import mcp
from store import NotFound, get_json, put_json

log = logging.getLogger(__name__)

FOLDER_ID = os.environ.get("YC_FOLDER_ID", "b1gh0pkpilnf4jds48cp")
AI_RESPONSES_URL = os.environ.get(
    "YC_AI_RESPONSES_URL",
    "https://ai.api.cloud.yandex.net/v1/responses",
)
STT_URL = "https://stt.api.cloud.yandex.net/speech/v1/stt:recognize"
DEFAULT_WS_URL = os.environ.get("ALICE_WS_URL", "wss://alice-ws.aktuality.ru/ws")

CHAT_KEY = "assistant/chat.json"
CONFIG_KEY = "assistant/config.json"

MAX_STORED_MESSAGES = 200
WINDOW_MESSAGES = 16
SUMMARIZE_THRESHOLD = 24
MAX_AUDIO_BYTES = 1_500_000  # 1.5 МБ
MAX_TOOL_ROUNDS = 6

DEFAULT_CONFIG = {
    "system_prompt": (
        "Ты — встроенный ассистент «Алиса» в кабинете агентства Актуалити (aktuality.ru). "
        "Помогаешь Павлу, Алине и Диме работать со статьями блога, аналитикой Метрики, "
        "брифами клиентов, автопостингом и текстами на страницах сайта."
    ),
    "rules": (
        "1. Отвечай по-русски, коротко и по делу, без канцелярита и лишних оговорок.\n"
        "2. Опирайся на реальные данные из инструментов кабинета, ничего не выдумывай.\n"
        "3. Необратимые или внешне видимые действия (публикация, удаление, очистка, отзыв токена) "
        "выполняй только после явного «да» человека в чате, передавая agreed_in_chat=true."
    ),
    "model": "aliceai-llm",
    "voice": "alena",
    "mcp_enabled": True,
    "ws_url": "",
}

ALLOWED_VOICES = ("alena", "filipp", "ermil", "jane", "madirus", "omazh", "zahar", "dasha", "julia", "lera", "marina", "alexander", "kirill", "anton")


def _ai_api_key():
    key = (os.environ.get("YC_AI_API_KEY") or "").strip()
    if not key:
        raise RuntimeError("Не задан ключ YC_AI_API_KEY (проверьте Lockbox aktuality-alice-secrets)")
    return key


def _ws_secret():
    return (os.environ.get("ALICE_WS_TICKET_SECRET") or os.environ.get("YC_AI_API_KEY") or "local-dev-secret").encode("utf-8")


def get_config(st, bucket):
    raw = get_json(st, bucket, CONFIG_KEY) or {}
    cfg = dict(DEFAULT_CONFIG)
    for k in DEFAULT_CONFIG:
        if k in raw and raw[k] is not None:
            cfg[k] = raw[k]
    if not cfg.get("ws_url") and DEFAULT_WS_URL:
        cfg["ws_url"] = DEFAULT_WS_URL
    return cfg


def save_config(st, bucket, patch, me):
    cfg = get_config(st, bucket)
    if "system_prompt" in patch:
        cfg["system_prompt"] = str(patch["system_prompt"] or "").strip()[:8000]
    if "rules" in patch:
        cfg["rules"] = str(patch["rules"] or "").strip()[:8000]
    if "model" in patch and str(patch["model"]).strip() in ("aliceai-llm", "aliceai-llm-flash"):
        cfg["model"] = str(patch["model"]).strip()
    if "voice" in patch and str(patch["voice"]).strip() in ALLOWED_VOICES:
        cfg["voice"] = str(patch["voice"]).strip()
    if "mcp_enabled" in patch:
        cfg["mcp_enabled"] = bool(patch["mcp_enabled"])
    if "ws_url" in patch:
        u = str(patch["ws_url"] or "").strip()
        if not u or u.startswith(("https://", "wss://", "http://localhost", "ws://localhost")):
            cfg["ws_url"] = u[:300]
    cfg["updated"] = int(time.time())
    cfg["updated_by"] = me.get("name") or me.get("login")
    put_json(st, bucket, CONFIG_KEY, cfg)
    return cfg


def get_chat(st, bucket):
    raw = get_json(st, bucket, CHAT_KEY)
    if not isinstance(raw, dict):
        return {"messages": [], "summary": "", "summarized_count": 0, "updated": 0}
    return {
        "messages": list(raw.get("messages") or []),
        "summary": str(raw.get("summary") or ""),
        "summarized_count": int(raw.get("summarized_count") or 0),
        "updated": int(raw.get("updated") or 0),
    }


def _save_chat(st, bucket, chat):
    chat["messages"] = chat["messages"][-MAX_STORED_MESSAGES:]
    chat["updated"] = int(time.time())
    put_json(st, bucket, CHAT_KEY, chat)
    return chat


def get_state(st, bucket):
    cfg = get_config(st, bucket)
    chat = get_chat(st, bucket)
    return {
        "config": cfg,
        "summary": chat["summary"],
        "messages": chat["messages"],
        "updated": chat["updated"],
        "voices": list(ALLOWED_VOICES),
    }


def _instructions(cfg, summary):
    parts = [cfg.get("system_prompt") or DEFAULT_CONFIG["system_prompt"]]
    if cfg.get("rules"):
        parts.append("Правила общения:\n" + cfg["rules"])
    if summary:
        parts.append("Краткая память предыдущего общения в этом общем чате:\n" + summary)
    return "\n\n".join(parts)


def _mcp_function_tools():
    out = []
    for t in mcp.TOOLS:
        out.append({
            "type": "function",
            "name": t["name"],
            "description": (t.get("description") or "")[:900],
            "parameters": t.get("inputSchema") or {"type": "object", "properties": {}},
        })
    return out


def _http_json(url, payload, headers, timeout=45):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")[:600]
        log.error("AI Studio HTTP %s: %s", e.code, body)
        raise RuntimeError(f"Ошибка Yandex AI Studio ({e.code}): {body}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"Нет связи с Yandex AI Studio: {e.reason}")


def _extract_response(resp):
    """Извлекает текстовый ответ и список function_call из ответа Responses API."""
    texts = []
    calls = []
    if isinstance(resp.get("output_text"), str) and resp["output_text"].strip():
        texts.append(resp["output_text"].strip())
    for item in resp.get("output") or []:
        itype = item.get("type")
        if itype == "function_call":
            calls.append({
                "call_id": item.get("call_id") or item.get("id") or secrets.token_hex(6),
                "name": item.get("name") or "",
                "arguments": item.get("arguments") or "{}",
            })
        elif itype == "message":
            for part in item.get("content") or []:
                if part.get("type") in ("output_text", "text") and part.get("text"):
                    if part["text"].strip() not in texts:
                        texts.append(part["text"].strip())
    return "\n".join(texts).strip(), calls


def _call_alice(cfg, summary, recent_messages, run_tool=None):
    api_key = _ai_api_key()
    model_name = cfg.get("model") or "aliceai-llm"
    model_uri = f"gpt://{FOLDER_ID}/{model_name}"
    headers = {
        "Authorization": f"Api-Key {api_key}",
        "Content-Type": "application/json",
    }

    inp = []
    for m in recent_messages[-WINDOW_MESSAGES:]:
        role = "assistant" if m.get("role") == "assistant" else "user"
        prefix = f"[{m.get('author')}] " if role == "user" and m.get("author") else ""
        inp.append({"role": role, "content": prefix + str(m.get("text") or "")})

    tools = _mcp_function_tools() if (cfg.get("mcp_enabled", True) and run_tool) else []
    payload = {
        "model": model_uri,
        "instructions": _instructions(cfg, summary),
        "input": inp,
    }
    if tools:
        payload["tools"] = tools

    used_tools = []
    resp = _http_json(AI_RESPONSES_URL, payload, headers, timeout=45)

    for _ in range(MAX_TOOL_ROUNDS):
        text, calls = _extract_response(resp)
        if not calls or not run_tool:
            return text or "(Пустой ответ от модели)", used_tools

        outputs = []
        for c in calls:
            name = c["name"]
            try:
                args = json.loads(c["arguments"]) if isinstance(c["arguments"], str) else (c["arguments"] or {})
            except Exception:
                args = {}
            ok = True
            try:
                res = run_tool(name, args)
                res_str = json.dumps(res, ensure_ascii=False) if not isinstance(res, str) else res
            except Exception as exc:
                ok = False
                res_str = json.dumps({"error": str(exc)}, ensure_ascii=False)
            used_tools.append({"name": name, "ok": ok})
            outputs.append({
                "type": "function_call_output",
                "call_id": c["call_id"],
                "output": res_str[:16000],
            })

        next_payload = {
            "model": model_uri,
            "instructions": _instructions(cfg, summary),
            "previous_response_id": resp.get("id"),
            "input": outputs,
        }
        if tools:
            next_payload["tools"] = tools
        resp = _http_json(AI_RESPONSES_URL, next_payload, headers, timeout=45)

    text, _ = _extract_response(resp)
    return text or "Инструменты выполнены, но модель не вернула финальный текст.", used_tools


def _maybe_summarize(cfg, chat):
    msgs = chat["messages"]
    if len(msgs) <= SUMMARIZE_THRESHOLD:
        return
    cutoff = len(msgs) - WINDOW_MESSAGES
    already = chat.get("summarized_count") or 0
    if cutoff <= already:
        return
    chunk = msgs[already:cutoff]
    if not chunk:
        return
    lines = []
    for m in chunk:
        who = m.get("author") or m.get("role")
        lines.append(f"{who}: {str(m.get('text') or '')[:400]}")
    prompt = (
        "Сожми историю диалога в краткую структурированную память (до 1200 символов) по-русски: "
        "ключевые факты, договорённости, открытые задачи и предпочтения команды. Без воды."
    )
    prev = chat.get("summary") or ""
    body = (f"Предыдущая память:\n{prev}\n\n" if prev else "") + "Новые сообщения:\n" + "\n".join(lines)
    try:
        headers = {"Authorization": f"Api-Key {_ai_api_key()}", "Content-Type": "application/json"}
        resp = _http_json(
            AI_RESPONSES_URL,
            {
                "model": f"gpt://{FOLDER_ID}/aliceai-llm",
                "instructions": prompt,
                "input": body,
            },
            headers,
            timeout=25,
        )
        new_sum, _ = _extract_response(resp)
        if new_sum:
            chat["summary"] = new_sum[:2500]
            chat["summarized_count"] = cutoff
    except Exception as exc:
        log.warning("assistant summary skipped: %s", exc)


def send_message(st, bucket, user, text, run_tool, source="text", audio_id=None):
    text = str(text or "").strip()
    if not text:
        raise ValueError("Пустое сообщение")
    if len(text) > 8000:
        raise ValueError("Сообщение слишком длинное (максимум 8000 символов)")

    cfg = get_config(st, bucket)
    chat = get_chat(st, bucket)
    now = int(time.time())
    user_msg = {
        "id": secrets.token_hex(6),
        "role": "user",
        "author": user.get("name") or user.get("login"),
        "login": user.get("login"),
        "text": text,
        "source": source,
        "ts": now,
    }
    if audio_id:
        user_msg["audio_id"] = audio_id
    chat["messages"].append(user_msg)

    reply_text, used_tools = _call_alice(cfg, chat["summary"], chat["messages"], run_tool=run_tool)

    bot_msg = {
        "id": secrets.token_hex(6),
        "role": "assistant",
        "author": "Алиса",
        "text": reply_text,
        "source": "text",
        "ts": int(time.time()),
    }
    if used_tools:
        bot_msg["tools"] = used_tools
    chat["messages"].append(bot_msg)

    _maybe_summarize(cfg, chat)
    _save_chat(st, bucket, chat)
    return {"user_message": user_msg, "assistant_message": bot_msg, "summary": chat["summary"]}


def transcribe_audio(raw_bytes, mime="audio/ogg", sample_rate=16000):
    if not raw_bytes or len(raw_bytes) > MAX_AUDIO_BYTES:
        raise ValueError("Аудио слишком большое или пустое (до 1,5 МБ / ~30 секунд)")
    mime_l = (mime or "").lower()
    params = {"lang": "ru-RU", "folderId": FOLDER_ID}
    payload = raw_bytes
    if "wav" in mime_l or "pcm" in mime_l or raw_bytes[:4] == b"RIFF":
        # Срезаем 44-байтовый WAV-заголовок, если передали WAV PCM16 mono
        if raw_bytes[:4] == b"RIFF" and len(raw_bytes) > 44:
            payload = raw_bytes[44:]
        params["format"] = "lpcm"
        params["sampleRateHertz"] = str(int(sample_rate or 16000))
    else:
        params["format"] = "oggopus"

    url = STT_URL + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Authorization": f"Api-Key {_ai_api_key()}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            res = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")[:400]
        raise RuntimeError(f"Ошибка распознавания речи ({e.code}): {body}")
    text = (res.get("result") or "").strip()
    if not text:
        raise ValueError("Речь не распознана — попробуйте сказать чуть громче и ближе к микрофону")
    return text


def handle_voice_message(st, bucket, user, audio_b64, mime, sample_rate, run_tool):
    try:
        raw = base64.b64decode(audio_b64 or "", validate=True)
    except Exception:
        raise ValueError("Некорректные данные аудио")
    text = transcribe_audio(raw, mime=mime, sample_rate=sample_rate)
    audio_id = secrets.token_hex(8)
    ext = "wav" if ("wav" in (mime or "").lower() or raw[:4] == b"RIFF") else "ogg"
    ctype = "audio/wav" if ext == "wav" else "audio/ogg"
    st.put(bucket, f"assistant/audio/{audio_id}.{ext}", raw, ctype)
    put_json(st, bucket, f"assistant/audio/{audio_id}.json", {"ext": ext, "ctype": ctype, "ts": int(time.time())})
    out = send_message(st, bucket, user, text, run_tool=run_tool, source="voice", audio_id=audio_id)
    out["transcript"] = text
    return out


def get_audio(st, bucket, audio_id):
    meta = get_json(st, bucket, f"assistant/audio/{audio_id}.json")
    if not meta:
        raise NotFound(audio_id)
    raw = st.get(bucket, f"assistant/audio/{audio_id}.{meta['ext']}")