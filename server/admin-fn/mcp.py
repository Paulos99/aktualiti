"""MCP (Model Context Protocol) поверх HTTP: JSON-RPC 2.0, ответы обычным JSON без SSE."""
import json

PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"]
SERVER = {"name": "aktuality-blog", "title": "Блог Актуалити", "version": "1.0.0"}
INSTRUCTIONS = ("Сервер блога aktuality.ru. Перед первой статьёй прочитайте правила: get_guide. "
                "Порядок: get_guide → list_site_pages (для внутренних ссылок) → validate_article → create_draft. "
                "Публикует статью человек в кабинете: после create_draft отправьте ему edit_url.")


class ToolMissing(Exception):
    pass


ARTICLE = {"type": "object", "description": "Статья в формате aktuality-article/1, полная схема в get_article_schema"}
TOOLS = [
    {"name": "get_guide", "title": "Правила статей",
     "description": "Навык skill.md: кто мы, для кого пишем, стиль, SEO, картинки, формат JSON с примером, чек-лист. Прочитайте перед первой статьёй.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "get_article_schema", "title": "JSON Schema статьи",
     "description": "JSON Schema формата aktuality-article/1.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "list_site_pages", "title": "Страницы сайта",
     "description": "Страницы aktuality.ru и опубликованные статьи блога с адресами. Нужны для 2–4 внутренних ссылок в статье.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "list_articles", "title": "Статьи в кабинете",
     "description": "Статьи блога: черновики и опубликованные, с id и ссылкой на редактор.",
     "inputSchema": {"type": "object", "properties": {"status": {"type": "string", "enum": ["all", "draft", "published"], "default": "all"}}},
     "annotations": {"readOnlyHint": True}},
    {"name": "get_article", "title": "Статья в JSON",
     "description": "Одна статья в формате aktuality-article/1 по id из list_articles.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
     "annotations": {"readOnlyHint": True}},
    {"name": "validate_article", "title": "Проверить статью",
     "description": "Проверяет статью без сохранения: ошибки (мешают сохранить) и предупреждения по SEO и объёму, с путём к полю.",
     "inputSchema": {"type": "object", "properties": {"article": ARTICLE}, "required": ["article"]},
     "annotations": {"readOnlyHint": True}},
    {"name": "create_draft", "title": "Создать черновик",
     "description": "Сохраняет статью черновиком в кабинете. Картинки по ссылкам и в base64 сервер скачает к себе. Возвращает edit_url: отправьте его человеку, публикует он.",
     "inputSchema": {"type": "object", "properties": {"article": ARTICLE}, "required": ["article"]}},
    {"name": "update_draft", "title": "Обновить черновик",
     "description": "Заменяет содержимое черновика новой версией статьи. Опубликованные статьи правит человек в кабинете.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}, "article": ARTICLE}, "required": ["id", "article"]}},
    {"name": "upload_image", "title": "Загрузить картинку",
     "description": "Кладёт картинку на aktuality.ru и возвращает её url для cover.url или блока image. Нужен url или data (base64 JPG, PNG, WebP до 8 МБ; в base64 лучше до 1,5 МБ).",
     "inputSchema": {"type": "object", "properties": {
         "url": {"type": "string", "description": "https-ссылка на картинку"},
         "data": {"type": "string", "description": "data:image/jpeg;base64,… или голый base64"},
         "alt": {"type": "string", "description": "что на картинке, коротко"},
         "kind": {"type": "string", "enum": ["cover", "body"], "default": "body"}}, "required": ["alt"]}},
]


def error(mid, code, msg):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": msg}}


def _result(mid, res):
    return {"jsonrpc": "2.0", "id": mid, "result": res}


def _tool_result(value, is_error=False):
    if isinstance(value, str):
        return {"content": [{"type": "text", "text": value}], "isError": is_error}
    return {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False, indent=1)}],
            "structuredContent": value, "isError": is_error}


def _one(msg, call, http_error, article_errors):
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Неверный запрос JSON-RPC")
    mid, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
    if "id" not in msg:
        return None  # уведомление: ответа не ждут
    if method == "initialize":
        want = params.get("protocolVersion")
        return _result(mid, {"protocolVersion": want if want in PROTOCOLS else PROTOCOLS[0],
                             "capabilities": {"tools": {"listChanged": False}},
                             "serverInfo": SERVER, "instructions": INSTRUCTIONS})
    if method == "ping":
        return _result(mid, {})
    if method == "tools/list":
        return _result(mid, {"tools": TOOLS})
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        if not isinstance(args, dict):
            return error(mid, -32602, "arguments должны быть объектом")
        try:
            return _result(mid, _tool_result(call(name, args)))
        except ToolMissing:
            return error(mid, -32602, f"Нет инструмента {name}")
        except article_errors as e:
            return _result(mid, _tool_result({"ok": False, "errors": e.errors, "warnings": e.warnings,
                                              "hint": "Исправьте поля по path и повторите."}, True))
        except http_error as e:
            return _result(mid, _tool_result({"ok": False, "error": e.msg}, True))
    if method.startswith("notifications/"):
        return None
    return error(mid, -32601, f"Метод {method} не поддерживается")


def handle(raw, call, http_error, article_errors):
    """Возвращает (ответ или None, HTTP-статус)."""
    try:
        data = json.loads(raw or "")
    except ValueError:
        return error(None, -32700, "Не получилось разобрать JSON"), 400
    if isinstance(data, list):
        if not data:
            return error(None, -32600, "Пустой пакет"), 400
        out = [r for r in (_one(m, call, http_error, article_errors) for m in data) if r is not None]
        return (out or None), 200
    return _one(data, call, http_error, article_errors), 200
