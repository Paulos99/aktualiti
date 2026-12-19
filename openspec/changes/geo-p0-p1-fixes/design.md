# Дизайн: GEO P0–P1

## Затронутые модули (Graphify)
- `index.html` — JSON-LD `ProfessionalService` + `PostalAddress`, модуль отзывов, блок кейса «Эславия» (`#case`), FAQ с Иваново, адрес в контактах, реквизиты в подвале
- `assets/style.css` — стили блока `.case` и подвала `.f-req`
- `assets/img/case-eslavia.webp` — живой скриншот `eslavia.ru` (1440×900, 55 КБ)
- `privacy/index.html`, `cookies/index.html`, `consent/index.html` — реквизиты и адрес в подвале (папки `terms/` в репозитории нет)
- `llms.txt` — фактологическая справка в корне сайта
- `server/www-redirect/index.html` — `canonical` и `noindex, follow`
- `server/admin-fn/render.py`, `assets/blog.css` — автор «Студия Актуалити» (`Organization`), подвал с реквизитами, счётчик просмотров (глаз + число)
- `server/admin-fn/index.py` — эндпоинты `GET /blog/views` и `POST /blog/view` с хранением в `blog-views.json`
- `server/admin-fn/test_blog_views.py` — 6 юнит-тестов рендера и API счётчика
- Графу не видно: почта `info@aktuality.ru` (Алина), ссылки `sameAs`, GSC/Bing, перерендер 32 статей и выкладка на прод.

## Решения
- Все правки сделаны в отдельном git worktree `/workspace/aktualiti/site-geo` на ветке `feat/geo-p0-p1` от `main`, чтобы не мешать незакоммиченным файлам в `/workspace/aktualiti/site`.
- 3-строчный заголовок H1 «Всегда / актуальный сайт. / Без программиста.» не тронут.
- `sameAs` не заполнен: в файлах проекта нет проверенных публичных URL ВК, Telegram-канала и карточки Яндекс Карт именно «Актуалити» (в чате была только приватная ссылка-приглашение `t.me/+...`, а в сырых логах — карточка «СММ Сферы»). Выдумывать ссылки нельзя — ждём точные URL от Павла/Алины.
