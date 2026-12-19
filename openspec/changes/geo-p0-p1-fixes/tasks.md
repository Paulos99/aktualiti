# Задачи: GEO P0–P1

## 1. Реализовано локально в ветке feat/geo-p0-p1
- [x] 1.1 Реквизиты ИП Тонкова А. С. и адрес (г. Иваново, Шереметевский просп., 1, офис 2) в подвале главной, privacy/cookies/consent и блога, плюс адрес в контактах
- [x] 1.2 Видимое упоминание Иваново в контактах, подвале, FAQ и `FAQPage`
- [x] 1.3 Переименовать модуль «Отзывы» в «Модуль отзывов для сайта клиента»
- [x] 1.4 Schema.org: `ProfessionalService`, `legalName`, `PostalAddress`, `areaServed` Иваново
- [x] 1.5 Готовый `/llms.txt` в корне сайта (только подтверждённые факты)
- [x] 1.6 `canonical` и `noindex, follow` в `server/www-redirect/index.html`
- [x] 1.7 Автор блога «Студия Актуалити» (текст, `article:author`, `Article.author` как `Organization`)
- [x] 1.8 Счётчик просмотров статей блога (`render.py`, `blog.css`, `GET /blog/views`, `POST /blog/view`, `sessionStorage`, исключение команды)
- [x] 1.9 Кейс «Эславия» на главной (`#case`, живой скриншот `assets/img/case-eslavia.webp`, задача, решение, ссылка)
- [x] 1.10 Юнит-тесты (`test_blog_views.py` 6/6, `test_metrika.py` 3/3) и проверка Playwright (390px и 1366px)

## 2. Ждёт данных от Павла / Алины и выкладки
- [ ] 2.1 Вилка цен («от … ₽») и сроков («от … дней») на главную, в Schema.org и `llms.txt`
- [ ] 2.2 Первые клиентские отзывы на главную
- [ ] 2.3 Публичные ссылки ВК, Telegram и Яндекс Карт Актуалити в `sameAs`
- [ ] 2.4 Почта `info@aktuality.ru` на сайте, в правовых страницах, JSON-LD и `llms.txt` (после создания Алиной)
- [ ] 2.5 Мета-теги Google Search Console и Bing Webmaster Tools + отправка sitemap
- [ ] 2.6 Бэкап, перерендер 32 статей блога и выкладка на прод после «выкладывай»
