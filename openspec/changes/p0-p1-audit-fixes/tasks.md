# Задачи: исправление P0 и P1 багов

## 1. Блок P0 (аналитика, UTM, мобильная конверсия)
- [x] 1.1 Подготовить фикс UTM-редиректов (`server/www-redirect/index.html` и `server/utm-redirect-worker/worker.js`) с инструкцией выкладки
- [x] 1.2 Исправить мобильную cookie-плашку `#cookie-note` и отступ CTA в `assets/legal.css` и `assets/hero-v3.css`
- [x] 1.3 Добавить счётчик Яндекс Метрики `115071024` (с изоляцией команды) в генераторы и HTML КП `/workspace/kp-niche`
- [x] 1.4 Подключить `legal.css` и `legal.js` в шаблоны блога (`server/admin-fn/render.py`) и исправить корневой путь `/cookies/` в `assets/legal.js`

## 2. Блок P1 (дочитывания, форма, первый экран и демо)
- [x] 2.1 Исправить `READ_JS` в `render.py`, формулу `read_rate`, взвешенные средние и `includes_today` в `metrika.py` и `admin/admin.js`
- [x] 2.2 Обновить форму заявки (`index.html`, `assets/app.js`) и сервер (`server/cf-worker/worker.js`): необязательное имя, сфера без предвыбора, телефон или Telegram `@username`
- [x] 2.3 Исправить первый экран 1366×936, контраст меню «Польза», мобильную шапку 390px и вкладку демо «Цены и услуги»

## 3. Проверка и документация
- [x] 3.1 Прогнать юнит-тесты `metrika.py` и `cf-worker/worker.js`
- [x] 3.2 Поднять локальный сервер, прогнать Playwright (360/390/430/1366px), сохранить скриншоты «стало» в `/workspace/aktualiti/p0-fixes/`
- [x] 3.3 Обновить общую HTML-спеку `/workspace/aktualiti/specs/aktualiti-spec.html`, пересобрать доску SDD (`docs/sdd/board.html` и `board-390.png`)
