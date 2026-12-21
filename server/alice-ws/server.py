"""WebSocket-прокси для живого голоса Yandex Realtime API (aktuality-alice-ws).

Работает в Yandex Serverless Container (РФ).
- GET /health -> 200 OK
- WS /ws?ticket=<base64.hmac> -> проверяет HMAC-тикет, открывает WebSocket к
  Yandex AI Studio Realtime API (speech-realtime-250923), пробрасывает PCM16 аудио
  и перехватывает function_call для вызова MCP-сервера кабинета.
"""
import asyncio
import base64
import hashlib
import hmac
import http
import json
import logging
import os
import time
import urllib.parse
import urllib.request

import websockets
from websockets.datastructures import Headers
from websockets.http11 import Response

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("alice-ws")

PORT = int(os.environ.get("PORT", "8080"))
FOLDER_ID = os.environ.get("YC_FOLDER_ID", "b1gh0pkpilnf4jds48cp")
RT_MODEL = os.environ.get("YC_REALTIME_MODEL", "speech-realtime-max-tts-live/latest")
RT_URL = f"wss://rest-assistant.api.cloud.yandex.net/v1/realtime/openai?model=gpt://{FOLDER_ID}/{RT_MODEL}"
MCP_URL = os.environ.get("MCP_URL", "https://d5d1betb4qraln5a5q1e.g3ab4gln.apigw.yandexcloud.net/mcp")
MCP_BEARER = (os.environ.get("MCP_AGENT_TOKEN") or "").strip()

AI_API_KEY = (os.environ.get("YC_AI_API_KEY") or "").strip()
TICKET_SECRET = (os.environ.get("ALICE_WS_TICKET_SECRET") or AI_API_KEY or "dev-secret").encode("utf-8")


def verify_ticket(ticket: str):
    if not ticket or "." not in ticket:
        return None
    raw, sig = ticket.rsplit(".", 1)
    expected = hmac.new(TICKET_SECRET, raw.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        pad = "=" * (-len(raw) % 4)
        data = json.loads(base64.urlsafe_b64decode(raw + pad).decode("utf-8"))
    except Exception:
        return None
    if int(data.get("exp") or 0) < int(time.time()):
        return None
    return data


def _mcp_rpc_sync(method: str, params: dict):
    if not MCP_BEARER:
        return {"error": "MCP_AGENT_TOKEN не настроен в контейнере"}
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        MCP_URL,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {MCP_BEARER}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


async def fetch_mcp_tools():
    if not MCP_BEARER:
        return []
    try:
        res = await asyncio.to_thread(_mcp_rpc_sync, "tools/list", {})
        tools = []
        for t in (res.get("result") or {}).get("tools") or []:
            tools.append({
                "type": "function",
                "name": t["name"],
                "description": (t.get("description") or "")[:600],
                "parameters": t.get("inputSchema") or {"type": "object", "properties": {}},
            })
        return tools[:20]
    except Exception as exc:
        log.warning("fetch_mcp_tools failed: %s", exc)
        return []


async def call_mcp_tool(name: str, args: dict):
    try:
        res = await asyncio.to_thread(_mcp_rpc_sync, "tools/call", {"name": name, "arguments": args})
        if "error" in res:
            return False, json.dumps(res["error"], ensure_ascii=False)
        content = (res.get("result") or {}).get("content") or []
        texts = [c.get("text", "") for c in content if isinstance(c, dict)]
        return True, ("\n".join(texts) or json.dumps(res.get("result"), ensure_ascii=False))[:8000]
    except Exception as exc:
        return False, json.dumps({"error": str(exc)}, ensure_ascii=False)


def process_request(connection, request):
    path = request.path.split("?", 1)[0]
    if path == "/health":
        return Response(
            http.HTTPStatus.OK,
            "OK",
            Headers([("Content-Type", "application/json"), ("Access-Control-Allow-Origin", "*")]),
            b'{"ok":true,"service":"aktuality-alice-ws"}\n',
        )
    if path != "/ws":
        return Response(http.HTTPStatus.NOT_FOUND, "Not Found", Headers(), b"Not Found\n")
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(request.path).query)
    ticket = (qs.get("ticket") or [""])[0]
    if not verify_ticket(ticket):
        return Response(http.HTTPStatus.UNAUTHORIZED, "Unauthorized", Headers(), b"Invalid or expired ticket\n")
    return None


async def handle_ws(browser_ws):
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(browser_ws.request.path).query)
    info = verify_ticket((qs.get("ticket") or [""])[0])
    if not info:
        await browser_ws.close(4001, "Invalid ticket")
        return

    if not AI_API_KEY:
        await browser_ws.send(json.dumps({"type": "error", "error": {"message": "YC_AI_API_KEY не настроен"}}))
        await browser_ws.close(1011, "Missing API key")
        return

    tools = await fetch_mcp_tools() if info.get("mcp_enabled", True) else []
    voice_instructions = (
        (info.get("instructions") or "Ты — голосовой ассистент Алиса в кабинете Актуалити.")
        + "\n\nСейчас идёт живой голосовой разговор. Говори естественно, коротко и по-русски, "
          "без списков со звёздочками, без markdown и без JSON вслух."
    )
    if info.get("recent"):
        voice_instructions += "\n\nПоследние сообщения общего чата:\n" + info["recent"]

    try:
        async with websockets.connect(
            RT_URL,
            additional_headers={"Authorization": f"Api-Key {AI_API_KEY}"},
            max_size=8 * 1024 * 1024,
        ) as yc_ws:
            session_cfg = {
                "type": "session.update",
                "session": {
                    "modalities": ["audio", "text"],
                    "voice": info.get("voice") or "alena",
                    "instructions": voice_instructions[:6000],
                    "input_audio_format": "pcm16",
                    "output_audio_format": "pcm16",
                    "turn_detection": {"type": "server_vad"},
                },
            }
            if tools:
                session_cfg["session"]["tools"] = tools
            await yc_ws.send(json.dumps(session_cfg, ensure_ascii=False))
            await browser_ws.send(json.dumps({"type": "akt.ready", "voice": info.get("voice") or "alena", "tools": len(tools)}))

            async def browser_to_yc():
                async for msg in browser_ws:
                    await yc_ws.send(msg)

            async def yc_to_browser():
                async for msg in yc_ws:
                    if isinstance(msg, str):
                        try:
                            ev = json.loads(msg)
                        except Exception:
                            ev = None
                        if ev and ev.get("type") == "response.output_item.done":
                            item = ev.get("item") or {}
                            if item.get("type") == "function_call":
                                name = item.get("name") or ""
                                call_id = item.get("call_id") or ""
                                try:
                                    args = json.loads(item.get("arguments") or "{}")
                                except Exception:
                                    args = {}
                                ok, out_str = await call_mcp_tool(name, args)
                                await browser_ws.send(json.dumps({"type": "akt.tool", "name": name, "ok": ok}, ensure_ascii=False))
                                await yc_ws.send(json.dumps({
                                    "type": "conversation.item.create",
                                    "item": {"type": "function_call_output", "call_id": call_id, "output": out_str},
                                }, ensure_ascii=False))
                                await yc_ws.send(json.dumps({"type": "response.create"}))
                                continue
                    await browser_ws.send(msg)

            t1 = asyncio.create_task(browser_to_yc())
            t2 = asyncio.create_task(yc_to_browser())
            done, pending = await asyncio.wait({t1, t2}, return_when=asyncio.FIRST_COMPLETED)
            for p in pending:
                p.cancel()
    except Exception as exc:
        log.error("WS session error: %s", exc)
        try:
            await browser_ws.send(json.dumps({"type": "error", "error": {"message": str(exc)}}))
        except Exception:
            pass
        await browser_ws.close(1011, "Upstream error")


async def main():
    log.info("Starting aktuality-alice-ws on 0.0.0.0:%d -> %s", PORT, RT_URL)
    async with websockets.serve(
        handle_ws,
        "0.0.0.0",
        PORT,
        process_request=process_request,
        max_size=8 * 1024 * 1024,
        ping_interval=20,
        ping_timeout=20,
    ):
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
