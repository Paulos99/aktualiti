# Сохранение UTM-меток на редиректах aktuality.ru

## Причина потери UTM
Бакеты `www.aktuality.ru` и `aktuality.ru` работают на статическом хостинге Yandex Object Storage:
1. `www.aktuality.ru/?utm_...` -> `301 https://aktuality.ru/` (S3 `RedirectAllRequestsTo` срезает query string).
2. `aktuality.ru/blog?utm_...` -> `302 /blog/` и `aktuality.ru/blog/<slug>?utm_...` -> `302 /blog/<slug>/` (встроенный 302-редирект директорий S3 срезает query string).

## Вариант A (быстрый, без смены DNS, для www.aktuality.ru)
Переключить бакет `www.aktuality.ru` с `RedirectAllRequestsTo` на обычный статический сайт (`index.html` и `404.html` = `server/www-redirect/index.html`):
```bash
yc --profile smm storage s3 cp server/www-redirect/index.html s3://www.aktuality.ru/index.html --content-type "text/html; charset=utf-8" --cache-control "no-cache"
yc --profile smm storage s3 cp server/www-redirect/index.html s3://www.aktuality.ru/404.html --content-type "text/html; charset=utf-8" --cache-control "no-cache"
```
Затем в консоли Yandex Cloud -> Object Storage -> `www.aktuality.ru` -> «Веб-сайт» переключить с «Перенаправление» на «Хостинг» (главная `index.html`, ошибка `404.html`).

## Вариант B (полный, серверный 301 для www и /blog без потери UTM)
При подключении Cloudflare Proxy или обратного прокси (YC ALB / nginx) перед бакетом использовать `server/utm-redirect-worker/worker.js` (сохраняет `url.search` при 301 с `www.aktuality.ru` и при добавлении завершающего слэша к `/blog` и `/blog/<slug>`).
