# Проектирование: встроенный ассистент на Алисе в кабинете

## Архитектура

1. **Хранение в S3 (`aktuality-admin-data`):**
   - `assistant/config.json` — системный промпт, правила общения, модель (`aliceai-llm`), голос Realtime (`alena`), флаг `mcp_enabled`.
   - `assistant/chat.json` — единый общий чат (`messages[]`, `summary`, `updated`). Никаких эндпоинтов создания/сброса чата.
   - `assistant/audio/<id>.<ext>` — записанные голосовые сообщения пользователей.
2. **Бэкенд кабинета (`server/admin-fn/assistant.py` + маршруты в `index.py`):**
   - `GET /assistant/state` — история чата, `summary` и `config`.
   - `PUT /assistant/config` — сохранение системного промпта, правил общения и настроек.
   - `POST /assistant/message` — запрос в Yandex AI Studio Responses API (`gpt://b1gh0pkpilnf4jds48cp/aliceai-llm`) с подключением MCP-инструментов кабинета, обновлением `chat.json` и автосводкой старых реплик.
   - `POST /assistant/voice` — приём base64-аудио (`ogg`/`webm`), распознавание SpeechKit STT, сохранение клипа в S3 и прогон через `aliceai-llm` + MCP.
   - `POST /assistant/realtime-ticket` — выдача HMAC-тикета (TTL 60 с) для подключения к `aktuality-alice-ws`.
   - `POST /assistant/realtime-log` — дозапись реплик и вызовов инструментов живого звонка в общий `chat.json`.
   - `GET /assistant/audio/<id>` — отдача сохранённого голосового сообщения авторизованному пользователю.
3. **WebSocket-прокси (`server/alice-ws/`, Yandex Serverless Container `aktuality-alice-ws`):**
   - `GET /health` -> `200 OK`.
   - `WS /ws?ticket=...` -> проверка HMAC-тикета, подключение к `wss://rest-assistant.api.cloud.yandex.net/v1/realtime/openai?model=gpt://b1gh0pkpilnf4jds48cp/speech-realtime-250923` с `Authorization: Api-Key` из Lockbox `aktuality-alice-secrets`, передача `session.update` (инструкции + краткий контекст + определения инструментов кабинета), двусторонний поток PCM16, перехват `function_call` с исполнением через наш MCP-эндпоинт.
4. **Фронтенд (`admin/assistant.js`, `admin/index.html`, `admin/admin.js`, `admin/admin.css`):**
   - Вкладка «Алиса» (`#/assistant`) в едином спокойном стиле кабинета (390px и десктоп).
   - Лента одного общего чата, поле ввода текста, запись голосовых (`MediaRecorder`), живой звонок (Web Audio PCM16 + `echoCancellation: true`), выдвижная панель «Промпт и правила» + просмотр текущей памяти.

## Затронутые модули (Graphify)

Граф Graphify (сборка с коммита `3d0c5a79`):
- `admin/index.html` — подключение `assistant.js`
- `admin/admin.js` — вкладка «Алиса» и роут `#/assistant`
- `admin/admin.css` — стили чата, голосовых и звонка
- `server/admin-fn/index.py` — регистрация маршрутов `/assistant/*` (зависит от `auth.py`, `mcp.py`, `store.py`, нового `assistant.py`)

Итого затронуто: 4 модуля (`admin/index.html`, `admin/admin.js`, `admin/admin.css`, `server/admin-fn/index.py`)

Новые файлы (появятся в графе после пересборки): `admin/assistant.js`, `server/admin-fn/assistant.py`, `server/alice-ws/server.py`, `server/alice-ws/Dockerfile`.
Вне графа: роли IAM сервисного аккаунта `aktuality-admin`, секрет Lockbox `aktuality-alice-secrets`, Serverless Container `aktuality-alice-ws`, общая спека `/workspace/aktualiti/specs/aktualiti-spec.html`.
