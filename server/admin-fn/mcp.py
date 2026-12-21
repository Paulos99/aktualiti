"""MCP (Model Context Protocol) поверх HTTP: JSON-RPC 2.0, ответы обычным JSON без SSE."""
import json

PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"]
SERVER = {"name": "aktuality-cabinet", "title": "Кабинет Актуалити", "version": "2.0.0"}
INSTRUCTIONS = (
    "MCP-сервер кабинета aktuality.ru: полный доступ к статьям блога, автопостингу, аналитике Яндекс Метрики, "
    "брифам, пользователям, статусу агента и безопасному редактированию текстов и цен на страницах сайта. "
    "В начале каждой задачи заново вызовите get_guide и работайте по актуальной версии правил из кабинета. "
    "Главное правило безопасности: любые внешне видимые, необратимые или чувствительные действия — "
    "публикация статьи (publish_article), правка уже опубликованной статьи (update_draft), снятие с публикации "
    "(unpublish_article), удаление статьи (delete_article), публикация или согласование автопоста "
    "(publish_autopost, approve_autopost), удаление автопоста (delete_autopost), публикация или удаление черновика "
    "правок страницы (publish_page_draft, delete_page_draft), очистка ответов или удаление брифа "
    "(clear_brief_answers, delete_brief), выдача ссылки смены пароля (create_user_setup_link) и отзыв токена агента "
    "(revoke_agent_token) — выполняйте ТОЛЬКО после явного «да» человека в чате, передавая agreed_in_chat=true. "
    "Без явного согласия человека в чате не передавайте agreed_in_chat=true. "
    "Правки текстов и цен на страницах сайта делайте через read_site_page -> create_page_draft -> показать diff человеку -> publish_page_draft(agreed_in_chat=true)."
)


class ToolMissing(Exception):
    pass


ARTICLE = {"type": "object", "description": "Статья в формате aktuality-article/1, полная схема в get_article_schema"}
AGREED = {"type": "boolean", "description": "true — только если человек в чате прямо ответил «да» на это действие"}

TOOLS = [
    # --- Справка и схема ---
    {"name": "get_guide", "title": "Правила работы с кабинетом и статьями",
     "description": "Навык skill.md из кабинета: правила статей, SEO, картинок, автопостинга, правки страниц и согласия в чате. Вызывайте в начале каждой задачи.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "get_article_schema", "title": "JSON Schema статьи",
     "description": "JSON Schema формата aktuality-article/1.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},

    # --- Страницы сайта (чтение и безопасная правка текстов/цен через черновик) ---
    {"name": "list_site_pages", "title": "Страницы сайта",
     "description": "Страницы aktuality.ru и опубликованные статьи блога с адресами. Нужны для внутренних ссылок и выбора страницы для чтения/правки.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "read_site_page", "title": "Прочитать тексты и цены страницы сайта",
     "description": "Читает редактируемые текстовые блоки, title и meta description статической HTML-страницы сайта (например index.html, privacy/index.html) без скриптов и стилей. Можно отфильтровать только блоки с ценами (only_prices=true), по разделу (section) или подстроке (query).",
     "inputSchema": {"type": "object", "properties": {
         "page": {"type": "string", "default": "index.html", "description": "путь или URL страницы, например index.html, /, privacy/"},
         "only_prices": {"type": "boolean", "default": False, "description": "true — вернуть только блоки с упоминанием цен/сумм"},
         "section": {"type": "string", "description": "фильтр по id секции, например #cabinet, #doubts, #faq, head"},
         "query": {"type": "string", "description": "поиск подстроки в тексте блоков"},
         "limit": {"type": "integer", "default": 200, "description": "максимум блоков в ответе (1–400)"}
     }}, "annotations": {"readOnlyHint": True}},
    {"name": "create_page_draft", "title": "Создать черновик правок страницы сайта",
     "description": "Создаёт черновик правок текстов или цен статической страницы без изменения живого сайта. HTML-теги и разметка не меняются, новый текст экранируется. Покажите diff (было -> стало) человеку в чате и публикуйте через publish_page_draft только после «да».",
     "inputSchema": {"type": "object", "properties": {
         "page": {"type": "string", "default": "index.html", "description": "путь страницы, например index.html"},
         "edits": {"type": "array", "description": "список правок: {id, text} или {id, find, replace} или {find, replace}",
                   "items": {"type": "object", "properties": {
                       "id": {"type": "string", "description": "id блока из read_site_page, например t17 или meta:description"},
                       "text": {"type": "string", "description": "новый текст блока целиком"},
                       "find": {"type": "string", "description": "фрагмент текста для замены"},
                       "replace": {"type": "string", "description": "на что заменить фрагмент"}
                   }}},
         "note": {"type": "string", "description": "короткая заметка, зачем правка"}
     }, "required": ["edits"]}},
    {"name": "list_page_drafts", "title": "Черновики правок страниц",
     "description": "Список черновиков правок статических страниц сайта.",
     "inputSchema": {"type": "object", "properties": {
         "page": {"type": "string", "description": "фильтр по странице, например index.html"},
         "status": {"type": "string", "enum": ["all", "draft", "published"], "default": "all"}
     }}, "annotations": {"readOnlyHint": True}},
    {"name": "get_page_draft", "title": "Подробности черновика правок страницы",
     "description": "Возвращает черновик правок страницы и все его изменения (было -> стало) по id.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
     "annotations": {"readOnlyHint": True}},
    {"name": "publish_page_draft", "title": "Опубликовать правки страницы на сайт",
     "description": "Применяет черновик правок к странице на сайте и сохраняет резервную копию предыдущей версии. Вызывайте ТОЛЬКО после показа diff человеку в чате и его «да» (agreed_in_chat=true).",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}, "agreed_in_chat": AGREED},
                     "required": ["id", "agreed_in_chat"]}},
    {"name": "delete_page_draft", "title": "Удалить черновик правок страницы",
     "description": "Удаляет черновик правок страницы. Требует явного согласия человека в чате (agreed_in_chat=true).",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}, "agreed_in_chat": AGREED},
                     "required": ["id", "agreed_in_chat"]}},

    # --- Статьи блога ---
    {"name": "list_articles", "title": "Статьи в кабинете",
     "description": "Статьи блога: черновики и опубликованные, с id и ссылкой на редактор.",
     "inputSchema": {"type": "object", "properties": {"status": {"type": "string", "enum": ["all", "draft", "published"], "default": "all"}}},
     "annotations": {"readOnlyHint": True}},
    {"name": "get_article", "title": "Статья в JSON",
     "description": "Одна статья в формате aktuality-article/1 по id из list_articles.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
     "annotations": {"readOnlyHint": True}},
    {"name": "validate_article", "title": "Проверить статью",
     "description": "Проверяет формат статьи без сохранения: обязательные поля, типы блоков, картинки. Ошибки с путём к полю.",
     "inputSchema": {"type": "object", "properties": {"article": ARTICLE}, "required": ["article"]},
     "annotations": {"readOnlyHint": True}},
    {"name": "preview_article", "title": "Предпросмотр статьи",
     "description": "Собирает HTML предпросмотра и краткую сводку (заголовок, slug, время чтения) для существующей статьи по id или для JSON статьи без сохранения.",
     "inputSchema": {"type": "object", "properties": {
         "id": {"type": "string", "description": "id статьи из list_articles"},
         "article": ARTICLE
     }}, "annotations": {"readOnlyHint": True}},
    {"name": "create_draft", "title": "Сохранить черновик статьи",
     "description": "Сохраняет новую статью черновиком в кабинете, скачивает и сжимает картинки. Ничего не публикует.",
     "inputSchema": {"type": "object", "properties": {"article": ARTICLE}, "required": ["article"]}},
    {"name": "import_article_json", "title": "Импорт статьи из JSON",
     "description": "Импортирует статью формата aktuality-article/1 как в разделе «Создать из JSON» кабинета. При dry_run=true только проверяет и возвращает сводку с HTML предпросмотра без сохранения.",
     "inputSchema": {"type": "object", "properties": {
         "article": ARTICLE,
         "dry_run": {"type": "boolean", "default": False, "description": "true — только проверить и вернуть предпросмотр без создания черновика"}
     }, "required": ["article"]}},
    {"name": "update_draft", "title": "Обновить статью",
     "description": "Заменяет содержимое черновика новой версией статьи. Если статья уже опубликована на сайте, обновление сразу меняет живую страницу — для этого нужно согласие человека в чате (agreed_in_chat=true).",
     "inputSchema": {"type": "object", "properties": {
         "id": {"type": "string"},
         "article": ARTICLE,
         "agreed_in_chat": AGREED
     }, "required": ["id", "article"]}},
    {"name": "set_post_variants", "title": "Версии статьи для площадок и коммерческий блок",
     "description": "Сохраняет адаптированные версии статьи для vc.ru, Дзена (с флагом in_rss для /blog/dzen.xml), ВК и Telegram в поле distributions и при необходимости обновляет коммерческий блок commercial (оффер, цены/сроки, отзывы, встроенная форма). Для опубликованной статьи пересобирает страницу и RSS Дзена.",
     "inputSchema": {"type": "object", "properties": {
         "id": {"type": "string", "description": "id статьи из list_articles"},
         "distributions": {"type": "object", "description": "Версии для площадок: {vc: {title, body, published_url, published_at}, dzen: {title, body, in_rss, published_url, published_at}, vk: {text, published_url, published_at}, tg: {text, published_url, published_at}}"},
         "commercial": {"type": "object", "description": "Опционально: коммерческий блок {enabled, offer_title, offer_text, price_range, timeline, reviews, cta_title, cta_button}"},
         "agreed_in_chat": AGREED
     }, "required": ["id"]}},
    {"name": "publish_article", "title": "Опубликовать статью после согласия в чате",
     "description": "Публикует статью из кабинета туда, куда сказал человек: where=site (на сайт), where=social (в Telegram и ВК), where=all (и туда, и туда). Вызывайте только после ответа и согласия человека в чате (agreed_in_chat=true).",
     "inputSchema": {"type": "object", "properties": {
         "id": {"type": "string", "description": "id статьи из list_articles или create_draft"},
         "where": {"type": "string", "enum": ["site", "social", "all"], "description": "site — на сайт, social — в Telegram и ВК, all — и туда, и туда"},
         "agreed_in_chat": AGREED,
         "resend": {"type": "boolean", "description": "true — только если человек прямо попросил ещё раз выложить в Telegram статью, которая там уже была"}
     }, "required": ["id", "where", "agreed_in_chat"]}},
    {"name": "unpublish_article", "title": "Снять статью с публикации",
     "description": "Снимает опубликованную статью с сайта, переводит её в черновик и обновляет индекс блога и sitemap. Требует согласия человека в чате (agreed_in_chat=true).",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}, "agreed_in_chat": AGREED},
                     "required": ["id", "agreed_in_chat"]}},
    {"name": "delete_article", "title": "Удалить статью",
     "description": "Удаляет статью из кабинета (если опубликована — сначала снимает с сайта) и чистит неиспользуемые картинки. Требует согласия человека в чате (agreed_in_chat=true).",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}, "agreed_in_chat": AGREED},
                     "required": ["id", "agreed_in_chat"]}},
    {"name": "upload_image", "title": "Загрузить картинку",
     "description": "Кладёт картинку на aktuality.ru и возвращает её url для cover.url или блока image. Нужен url или data (base64 JPG, PNG, WebP до 8 МБ; в base64 лучше до 1,5 МБ).",
     "inputSchema": {"type": "object", "properties": {
         "url": {"type": "string", "description": "https-ссылка на картинку"},
         "data": {"type": "string", "description": "data:image/jpeg;base64,… или голый base64"},
         "alt": {"type": "string", "description": "что на картинке, коротко"},
         "kind": {"type": "string", "enum": ["cover", "body"], "default": "body"}
     }, "required": ["alt"]}},

    # --- Автопостинг в Telegram и ВК ---
    {"name": "get_social_status", "title": "Статус площадок автопостинга",
     "description": "Возвращает состояние подключения Telegram и ВК, режим dry_run и наличие очереди без секретов и токенов.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "list_autopost", "title": "Материалы автопостинга",
     "description": "Материалы вкладки «Автопостинг» (посты, карусели, видео) со статусом согласования: черновик, согласован, опубликован.",
     "inputSchema": {"type": "object", "properties": {"status": {"type": "string", "enum": ["all", "draft", "approved", "queued", "partial", "published"], "default": "all"}}},
     "annotations": {"readOnlyHint": True}},
    {"name": "get_autopost", "title": "Материал автопостинга и его согласование",
     "description": "Один материал вкладки «Автопостинг» по id: текст, файлы, статус согласования, кто согласовал, куда уже отправлен.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
     "annotations": {"readOnlyHint": True}},
    {"name": "create_autopost", "title": "Положить пост или карусель в автопостинг",
     "description": "Кладёт пост или карусель черновиком во вкладку «Автопостинг». Ничего не публикует. Покажите материал человеку в чате и спросите согласие на публикацию; после «да» вызовите publish_autopost с agreed_in_chat=true.",
     "inputSchema": {"type": "object", "properties": {
         "kind": {"type": "string", "enum": ["post", "carousel"], "description": "post: одна картинка или без картинки; carousel: от 2 до 10 картинок"},
         "title": {"type": "string", "description": "название для списка в кабинете, в публикацию не идёт"},
         "text": {"type": "string", "description": "текст поста. С картинкой для Telegram до 1024 знаков, без картинки до 4096"},
         "media": {"type": "array", "items": {"type": "object", "properties": {"url": {"type": "string"}, "data": {"type": "string"}}}}
     }, "required": ["kind", "text"]}},
    {"name": "update_autopost", "title": "Поправить материал автопостинга",
     "description": "Редактирует черновик или согласованный материал автопостинга (заголовок, текст, тип, картинки). Если материал был согласован, после правки он возвращается в черновик.",
     "inputSchema": {"type": "object", "properties": {
         "id": {"type": "string"},
         "kind": {"type": "string", "enum": ["post", "carousel"]},
         "title": {"type": "string"},
         "text": {"type": "string"},
         "media": {"type": "array", "description": "если передать — заменит список картинок (url или data); без поля текущие файлы сохранятся",
                   "items": {"type": "object", "properties": {"url": {"type": "string"}, "data": {"type": "string"}}}}
     }, "required": ["id"]}},
    {"name": "approve_autopost", "title": "Согласовать материал автопостинга",
     "description": "Отмечает черновик автопостинга как согласованный без немедленной отправки. Требует согласия человека в чате (agreed_in_chat=true).",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}, "agreed_in_chat": AGREED},
                     "required": ["id", "agreed_in_chat"]}},
    {"name": "unapprove_autopost", "title": "Снять согласование материала автопостинга",
     "description": "Возвращает согласованный материал автопостинга обратно в черновики.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
    {"name": "publish_autopost", "title": "Опубликовать материал после согласия в чате",
     "description": "Отправляет материал вкладки «Автопостинг» (пост, карусель или видео) в Telegram/ВК. Сначала покажите материал человеку в чате и спросите согласие. После «да» вызовите с agreed_in_chat=true. Материал, уже согласованный кнопкой в кабинете, отправляется и без этого признака.",
     "inputSchema": {"type": "object", "properties": {
         "id": {"type": "string"},
         "agreed_in_chat": AGREED,
         "nets": {"type": "array", "items": {"type": "string", "enum": ["tg", "vk"]}, "description": "куда отправить; без этого поля во все включённые площадки"}
     }, "required": ["id"]}},
    {"name": "delete_autopost", "title": "Удалить материал автопостинга",
     "description": "Удаляет материал вкладки «Автопостинг» и его прикреплённые медиафайлы. Требует согласия человека в чате (agreed_in_chat=true).",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}, "agreed_in_chat": AGREED},
                     "required": ["id", "agreed_in_chat"]}},

    # --- Аналитика (Яндекс Метрика) ---
    {"name": "get_site_analytics", "title": "Аналитика сайта (Яндекс Метрика)",
     "description": "Сводка посещаемости сайта aktuality.ru из Яндекс Метрики за 7, 30 или 90 дней: визиты, посетители, просмотры, отказы, длительность, цели, динамика по дням, источники, устройства и популярные страницы.",
     "inputSchema": {"type": "object", "properties": {
         "days": {"type": "integer", "enum": [7, 30, 90], "default": 30, "description": "период в днях: 7, 30 или 90"}
     }}, "annotations": {"readOnlyHint": True}},
    {"name": "get_articles_analytics", "title": "Аналитика статей блога (Яндекс Метрика)",
     "description": "Статистика по опубликованным статьям блога из Яндекс Метрики за 7, 30 или 90 дней: просмотры, пользователи, входы, дочитывания, отказы, глубина и источники.",
     "inputSchema": {"type": "object", "properties": {
         "days": {"type": "integer", "enum": [7, 30, 90], "default": 30, "description": "период в днях: 7, 30 или 90"}
     }}, "annotations": {"readOnlyHint": True}},
    {"name": "get_funnel", "title": "Воронка сайта (Яндекс Метрика)",
     "description": "Воронка сайта aktuality.ru за 7, 30 или 90 дней: визиты -> прокрутка 50% -> прокрутка 75% -> открыли демо -> начали форму -> отправили заявку, с конверсией от визитов и между шагами.",
     "inputSchema": {"type": "object", "properties": {
         "days": {"type": "integer", "enum": [7, 30, 90], "default": 30, "description": "период в днях: 7, 30 или 90"}
     }}, "annotations": {"readOnlyHint": True}},
    {"name": "get_events", "title": "Все цели и события (Яндекс Метрика)",
     "description": "Все 12 JS-целей и событий счётчика aktuality.ru (заявки, контакты, КП, демо, дочитывания блога, прокрутка 25/50/75/100%, старт и ошибки формы) за 7, 30 или 90 дней: визиты, достижения и конверсия.",
     "inputSchema": {"type": "object", "properties": {
         "days": {"type": "integer", "enum": [7, 30, 90], "default": 30, "description": "период в днях: 7, 30 или 90"}
     }}, "annotations": {"readOnlyHint": True}},
    {"name": "get_breakdown", "title": "Срезы трафика и событий (Яндекс Метрика)",
     "description": "Срезы по источникам трафика (sources), UTM-кампаниям (utm), страницам входа (landing_pages) и устройствам (devices) за 7, 30 или 90 дней: визиты, отказы, демо, старт формы, заявки и конверсия.",
     "inputSchema": {"type": "object", "properties": {
         "days": {"type": "integer", "enum": [7, 30, 90], "default": 30, "description": "период в днях: 7, 30 или 90"},
         "slice": {"type": "string", "enum": ["all", "sources", "utm", "landing_pages", "devices"], "default": "all",
                   "description": "нужный срез или all для всех четырёх"}
     }}, "annotations": {"readOnlyHint": True}},
    {"name": "get_form_errors", "title": "Ошибки формы и конверсия заявки",
     "description": "Статистика формы заявки за 7, 30 или 90 дней: начали заполнять (lead_start), отправили (form_submit), ошибки отправки (lead_error), конверсия lead_start -> form_submit и доля ошибок.",
     "inputSchema": {"type": "object", "properties": {
         "days": {"type": "integer", "enum": [7, 30, 90], "default": 30, "description": "период в днях: 7, 30 или 90"}
     }}, "annotations": {"readOnlyHint": True}},
    {"name": "get_metrika_goals", "title": "Список целей счётчика Яндекс Метрики",
     "description": "Живой список всех целей счётчика 115071024 из Management API Яндекс Метрики вместе со статистикой визитов, достижений и конверсии за 7, 30 или 90 дней.",
     "inputSchema": {"type": "object", "properties": {
         "days": {"type": "integer", "enum": [7, 30, 90], "default": 30, "description": "период в днях: 7, 30 или 90"}
     }}, "annotations": {"readOnlyHint": True}},

    # --- Брифы ---
    {"name": "list_briefs", "title": "Список брифов",
     "description": "Все брифы кабинета со статусом ответов, датой обновления и адресом страницы.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "get_brief", "title": "Карточка брифа и ответы клиента",
     "description": "Подробная информация о брифе по slug: ответы клиента, список прикреплённых файлов и (для брифов конструктора) его структура config.",
     "inputSchema": {"type": "object", "properties": {"slug": {"type": "string", "description": "slug брифа из list_briefs"}},
                     "required": ["slug"]}, "annotations": {"readOnlyHint": True}},
    {"name": "create_brief", "title": "Создать бриф в конструкторе",
     "description": "Создаёт новый клиентский бриф в конструкторе и публикует его страницу /brief/<slug>/. Нужны company и sections (минимум 1 раздел, среди вопросов должен быть contact_name).",
     "inputSchema": {"type": "object", "properties": {
         "config": {"type": "object", "description": "конфигурация брифа: company, project, title, intro, sections, builder"}
     }, "required": ["config"]}},
    {"name": "update_brief", "title": "Обновить бриф конструктора",
     "description": "Обновляет структуру и тексты пользовательского брифа (custom=true) по slug.",
     "inputSchema": {"type": "object", "properties": {
         "slug": {"type": "string"},
         "config": {"type": "object", "description": "новая конфигурация брифа"}
     }, "required": ["slug", "config"]}},
    {"name": "mark_brief_seen", "title": "Отметить бриф просмотренным",
     "description": "Помечает новые ответы клиента в брифе как просмотренные.",
     "inputSchema": {"type": "object", "properties": {"slug": {"type": "string"}}, "required": ["slug"]}},
    {"name": "clear_brief_answers", "title": "Очистить ответы брифа",
     "description": "Удаляет ответы клиента и прикреплённые файлы в брифе (сам бриф остаётся). Требует согласия человека в чате (agreed_in_chat=true).",
     "inputSchema": {"type": "object", "properties": {"slug": {"type": "string"}, "agreed_in_chat": AGREED},
                     "required": ["slug", "agreed_in_chat"]}},
    {"name": "delete_brief", "title": "Удалить бриф конструктора",
     "description": "Удаляет пользовательский бриф, его страницу и все ответы клиента. Ручные брифы не удаляются. Требует согласия человека в чате (agreed_in_chat=true).",
     "inputSchema": {"type": "object", "properties": {"slug": {"type": "string"}, "agreed_in_chat": AGREED},
                     "required": ["slug", "agreed_in_chat"]}},

    # --- Пользователи и доступ агента ---
    {"name": "list_users", "title": "Пользователи кабинета",
     "description": "Список остальных пользователей кабинета (логин и имя, без паролей и токенов).",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "create_user_setup_link", "title": "Выдать одноразовую ссылку смены пароля",
     "description": "Создаёт одноразовую ссылку смены пароля для другого пользователя кабинета (себе выдать нельзя). Требует явного согласия человека в чате (agreed_in_chat=true).",
     "inputSchema": {"type": "object", "properties": {
         "login": {"type": "string", "description": "логин пользователя из list_users"},
         "agreed_in_chat": AGREED
     }, "required": ["login", "agreed_in_chat"]}},
    {"name": "get_agent_status", "title": "Статус доступа агента",
     "description": "Показывает состояние токена агента текущего пользователя (активен ли, дата создания, последнее использование, последние 4 знака hint, адрес MCP). Сам токен не возвращается.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "revoke_agent_token", "title": "Отозвать токен агента",
     "description": "Отзывает текущий персональный токен агента (после этого запросы с ним перестанут проходить). Требует явного согласия человека в чате (agreed_in_chat=true).",
     "inputSchema": {"type": "object", "properties": {"agreed_in_chat": AGREED}, "required": ["agreed_in_chat"]}},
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
