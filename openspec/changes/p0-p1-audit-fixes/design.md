# План исправлений P0 и P1

## Подход
1. **UTM-редиректы:** Yandex Object Storage (S3 static website) аппаратно срезает query string на `RedirectAllRequestsTo` и 302-редиректах директорий. Готовим два варианта: статический редиректор `server/www-redirect/index.html` (для бакета `www.aktuality.ru`, сохраняет `pathname + search + hash`) и Cloudflare Worker `server/utm-redirect-worker/worker.js` (для серверного 301/302 с сохранением query string при переводе DNS на прокси).
2. **Cookie-плашка и мобильный первый экран:** уменьшаем высоту `.ck` на `max-width:600px` в `assets/legal.css` и увеличиваем нижний отступ `.copy .cta` на мобильных в `assets/hero-v3.css`, чтобы кнопки гарантированно оставались выше плашки на 360/390/430px.
3. **Метрика на КП:** добавляем единый сниппет счётчика `115071024` (с фильтром `akt_s`/`akt_own`) в `/workspace/kp-niche/build2.py`, `build.py` и собранные HTML `food/index.html`, `services/index.html`, `index.html`.
4. **Блог и `legal.js`:** переводим ссылку на политику cookie в `assets/legal.js` на корневой путь `/cookies/`, подключаем `legal.css` и `legal.js` в `server/admin-fn/render.py`, исправляем `READ_JS`.
5. **Аналитика (`metrika.py` и `admin.js`):** взвешенное среднее по визитам для `duration/bounce/depth`, объединение дублей `sources`, запрос `ym:s:visits,ym:s:users` для `blog_read` и расчёт `read_rate` по `read_users / users`, флаг `includes_today`.
6. **Форма и `worker.js`:** снимаем `required` с `#f-name`, добавляем плейсхолдер `<option value="">Выберите сферу</option>`, универсальное поле «Телефон или Telegram» в `index.html`, `assets/app.js` и `server/cf-worker/worker.js` с экспортом `validate`.
7. **Первый экран и демо:** ограничиваем `--aw` через `min(..., 48vw)` в `assets/hero-v3.css`, добавляем полупрозрачную подложку под `.top:not(.scrolled) .nav`, исправляем перекрытие `.top .blog-link` в `assets/style.css`, уплотняем `.dm-top` на мобильных в `assets/demo.css`.

## Затронутые модули (Graphify)
Граф Graphify, сборка с коммита `3d0c5a79`.
- `index.html`
- `assets/style.css`
- `assets/hero-v3.css`
- `assets/legal.css`
- `assets/legal.js`
- `assets/app.js`
- `assets/demo.css`
- `admin/admin.js`
- `server/admin-fn/render.py` (импортирует `server/admin-fn/index.py`, зависит от `content.py`)
- `server/admin-fn/metrika.py` (импортирует `server/admin-fn/index.py`)
- `server/cf-worker/worker.js`

Итого затронуто: 12 модулей (`index.html`, `assets/style.css`, `assets/hero-v3.css`, `assets/legal.css`, `assets/legal.js`, `assets/app.js`, `assets/demo.css`, `admin/admin.js`, `server/admin-fn/render.py`, `server/admin-fn/metrika.py`, `server/admin-fn/index.py`, `server/cf-worker/worker.js`)

## Вне графа Graphify
- Репозиторий КП `/workspace/kp-niche` (`build2.py`, `build.py`, `site/food/index.html`, `site/services/index.html`, `site/index.html`).
- Новые артефакты редиректа `server/www-redirect/index.html` и `server/utm-redirect-worker/worker.js`.
- Локальные юнит-тесты (`server/admin-fn/test_metrika.py`, `server/cf-worker/test_worker.mjs`) и визуальная проверка в Playwright.
