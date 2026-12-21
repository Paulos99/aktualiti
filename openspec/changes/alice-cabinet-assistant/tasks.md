## 1. Спека и план
- [x] 1.1 Оформить OpenSpec-изменение `alice-cabinet-assistant` (`proposal.md`, `spec.md`, `design.md`, `tasks.md`)
- [x] 1.2 Добавить раздел «Встроенный ассистент на Алисе в кабинете» в общую спеку `specs/aktualiti-spec.html`

## 2. Облако Яндекса: IAM и Lockbox
- [x] 2.1 Выдать сервисному аккаунту `aktuality-admin` роли AI Studio, SpeechKit, Lockbox и Container Registry
- [x] 2.2 Создать API-ключ AI Studio и секрет Lockbox `aktuality-alice-secrets` (без вывода секретов в файлы и чат)

## 3. Бэкенд кабинета (`assistant.py`)
- [x] 3.1 Реализовать `server/admin-fn/assistant.py`: общий чат, память/саммари, настройки промпта, вызовы `aliceai-llm` + MCP, SpeechKit STT, тикеты и лог Realtime
- [x] 3.2 Подключить маршруты `/assistant/*` в `server/admin-fn/index.py` за авторизацией кабинета

## 4. WebSocket-прокси на Yandex Serverless Container
- [x] 4.1 Написать контейнер `server/alice-ws/` (Python `websockets`, `/health`, `/ws`, проброс Realtime API + MCP)
- [x] 4.2 Собрать и загрузить образ в Yandex Container Registry и развернуть Serverless Container `aktuality-alice-ws`

## 5. Интерфейс вкладки «Алиса» в кабинете
- [x] 5.1 Добавить вкладку «Алиса» (`#/assistant`) и стили в `admin/index.html`, `admin/admin.js`, `admin/admin.css`
- [x] 5.2 Реализовать `admin/assistant.js`: единый общий чат, голосовые сообщения, живой звонок (Web Audio PCM16), панель «Промпт и правила»

## 6. Проверка и сборка артефактов (до выкладки на прод)
- [x] 6.1 Прогнать живые smoke-тесты: `aliceai-llm` + MCP, SpeechKit STT, `aktuality-alice-ws` (`/health` + WebSocket)
- [x] 6.2 Снять 390px скриншот вкладки «Алиса» (`previews/alice-tab-390.png`) и пересобрать SDD-доску
