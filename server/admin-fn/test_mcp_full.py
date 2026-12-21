"""Локальные тесты всех инструментов MCP кабинета Актуалити (без боевой сети и Telegram)."""
import json
import os
import shutil
import sys
import tempfile

os.environ["LOCAL"] = "1"
os.environ["SOCIAL_DRY_RUN"] = "1"
os.environ.pop("METRIKA_TOKEN", None)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import auth
import briefs
import index
import mcp
import metrika
from store import LocalStore, NotFound


def rpc(st, token, method, params=None, mid=1):
    body = json.dumps({"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}}, ensure_ascii=False)
    res = index.mcp_endpoint(st, "POST", {"authorization": f"Bearer {token}"}, {"body": body})
    data = json.loads(res["body"]) if res["body"] else None
    return res["statusCode"], data


def call_tool(st, token, name, args=None):
    code, data = rpc(st, token, "tools/call", {"name": name, "arguments": args or {}})
    assert code == 200, f"{name}: HTTP {code} {data}"
    assert "result" in data, f"{name}: JSON-RPC error {data}"
    r = data["result"]
    return r.get("isError", False), r.get("structuredContent"), r["content"][0]["text"]


def sample_article(title="Тестовая статья для MCP"):
    return {
        "format": "aktuality-article/1",
        "title": title,
        "slug": "test-mcp-article",
        "seo": {"title": "Тестовая статья — Актуалити", "description": "Короткое описание тестовой статьи для проверки MCP."},
        "lead": "Это короткий лид тестовой статьи для проверки всех инструментов MCP.",
        "body": [
            {"type": "p", "text": "Первый абзац статьи с **жирным** текстом."},
            {"type": "h2", "text": "Раздел первый"},
            {"type": "ul", "items": ["Пункт один", "Пункт два"]},
        ],
    }


def run_all():
    tmp = tempfile.mkdtemp(prefix="akt-mcp-test-")
    try:
        st = LocalStore(tmp)
        # Подготовим пользователей и токен агента
        auth.save_user(st, {"login": "pavel", "name": "Павел", "password": auth.hash_password("secret123")})
        auth.save_user(st, {"login": "alina", "name": "Алина", "password": auth.hash_password("secret456")})
        token = auth.create_agent_token(st, "pavel")

        # Положим реальный index.html и skill.md в локальный SITE_BUCKET
        site_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        with open(os.path.join(site_root, "index.html"), "rb") as f:
            st.put(index.SITE_BUCKET, "index.html", f.read(), "text/html; charset=utf-8")
        with open(os.path.join(site_root, "admin", "skill.md"), "rb") as f:
            st.put(index.SITE_BUCKET, "admin/skill.md", f.read(), "text/markdown; charset=utf-8")

        # 1. initialize & tools/list
        code, init = rpc(st, token, "initialize", {"protocolVersion": "2025-06-18"})
        assert code == 200 and init["result"]["serverInfo"]["name"] == "aktuality-cabinet"
        code, tl = rpc(st, token, "tools/list")
        assert code == 200
        names = [t["name"] for t in tl["result"]["tools"]]
        assert len(names) == len(set(names)), "Дубликаты в TOOLS"
        print(f"[OK] initialize & tools/list ({len(names)} инструментов)")

        # 2. Страницы сайта: read_site_page, create_page_draft, list/get/publish/delete
        err, pg, _ = call_tool(st, token, "read_site_page", {"page": "/", "only_prices": True})
        assert not err and pg["page"] == "index.html" and pg["matched_blocks"] > 0
        err, sec_pg, _ = call_tool(st, token, "read_site_page", {"page": "index.html", "section": "#cabinet"})
        assert not err and sec_pg["matched_blocks"] > 0

        # Запрещённые разделы
        err, _, txt = call_tool(st, token, "read_site_page", {"page": "admin/index.html"})
        assert err and "своими инструментами" in txt

        # Черновик правок + экранирование XSS
        err, dr, _ = call_tool(st, token, "create_page_draft", {
            "page": "index.html",
            "edits": [
                {"id": "meta:description", "text": 'Обновлённое описание "от 45 000 ₽" <script>alert(1)</script>'},
                {"find": "Всегда", "replace": "Всегда-всегда"},
            ],
            "note": "Тест правки цены и заголовка",
        })
        assert not err and dr["status"] == "draft" and len(dr["changes"]) == 2
        did = dr["id"]
        # Живой сайт не изменился
        live_before = st.get(index.SITE_BUCKET, "index.html").decode("utf-8")
        assert "Всегда-всегда" not in live_before

        err, lst, _ = call_tool(st, token, "list_page_drafts", {"page": "index.html", "status": "draft"})
        assert not err and any(x["id"] == did for x in lst["drafts"])
        err, got, _ = call_tool(st, token, "get_page_draft", {"id": did})
        assert not err and got["id"] == did and len(got["changes"]) == 2

        # Публикация без согласия -> отказ
        err, _, txt = call_tool(st, token, "publish_page_draft", {"id": did})
        assert err and "согласие" in txt.lower()

        # Второй черновик до публикации (проверим защиту от конфликта sha256)
        err, dr2, _ = call_tool(st, token, "create_page_draft", {
            "page": "index.html", "edits": [{"find": "Частые вопросы", "replace": "Вопросы и ответы"}]
        })
        assert not err
        did2 = dr2["id"]

        # Публикация первого черновика с agreed_in_chat=True
        err, pub, _ = call_tool(st, token, "publish_page_draft", {"id": did, "agreed_in_chat": True})
        assert not err and pub["status"] == "published" and pub.get("backup_key")
        live_after = st.get(index.SITE_BUCKET, "index.html").decode("utf-8")
        assert "Всегда-всегда" in live_after
        assert "<script>alert(1)</script>" not in live_after
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in live_after
        assert st.get(index.DATA, pub["backup_key"]).decode("utf-8") == live_before

        # Второй черновик теперь устарел (base_sha256 изменился) -> 409
        err, _, txt = call_tool(st, token, "publish_page_draft", {"id": did2, "agreed_in_chat": True})
        assert err and "изменилась" in txt.lower()

        # Удаление черновика: без согласия -> отказ, с согласием -> ok
        err, _, _ = call_tool(st, token, "delete_page_draft", {"id": did2})
        assert err
        err, res, _ = call_tool(st, token, "delete_page_draft", {"id": did2, "agreed_in_chat": True})
        assert not err and res["ok"] is True
        print("[OK] Страницы сайта (read/create_draft/list/get/publish+backup+sha256/delete)")

        # 3. Статьи: preview, import_article_json, publish, update published, unpublish, delete
        art_doc = sample_article()
        err, prev, _ = call_tool(st, token, "preview_article", {"article": art_doc})
        assert not err and prev["ok"] and "<html" in prev["html"].lower() and prev["summary"]["slug"] == "test-mcp-article"

        err, imp_dry, _ = call_tool(st, token, "import_article_json", {"article": art_doc, "dry_run": True})
        assert not err and imp_dry["ok"] and imp_dry["dry_run"] is True and "<html" in imp_dry["html"].lower()
        err, arts_now, _ = call_tool(st, token, "list_articles")
        assert not err and len(arts_now["articles"]) == 0

        err, imp_real, _ = call_tool(st, token, "import_article_json", {"article": art_doc, "dry_run": False})
        assert not err and imp_real["ok"] and imp_real["id"]
        aid = imp_real["id"]

        err, prev_id, _ = call_tool(st, token, "preview_article", {"id": aid})
        assert not err and prev_id["summary"]["id"] == aid

        # Публикация статьи: без согласия -> отказ, с согласием -> ok (where=site, без Telegram!)
        err, _, _ = call_tool(st, token, "publish_article", {"id": aid, "where": "site"})
        assert err
        err, pub_a, _ = call_tool(st, token, "publish_article", {"id": aid, "where": "site", "agreed_in_chat": True})
        assert not err and pub_a["ok"] and pub_a["status"] == "опубликована"
        assert st.get(index.SITE_BUCKET, "blog/test-mcp-article/index.html")

        # Обновление опубликованной статьи: без согласия -> отказ, с согласием -> ok
        art_doc2 = sample_article("Обновлённая статья MCP")
        err, _, _ = call_tool(st, token, "update_draft", {"id": aid, "article": art_doc2})
        assert err
        err, upd_a, _ = call_tool(st, token, "update_draft", {"id": aid, "article": art_doc2, "agreed_in_chat": True})
        assert not err and upd_a["ok"] and upd_a["status"] == "опубликована"
        assert "Обновлённая статья MCP" in st.get(index.SITE_BUCKET, "blog/test-mcp-article/index.html").decode("utf-8")

        # Снятие с публикации: без согласия -> отказ, с согласием -> ok
        err, _, _ = call_tool(st, token, "unpublish_article", {"id": aid})
        assert err
        err, unp, _ = call_tool(st, token, "unpublish_article", {"id": aid, "agreed_in_chat": True})
        assert not err and unp["status"] == "черновик"
        try:
            st.get(index.SITE_BUCKET, "blog/test-mcp-article/index.html")
            raise AssertionError("HTML статьи должен был быть удалён")
        except NotFound:
            pass

        # Удаление статьи: без согласия -> отказ, с согласием -> ok
        err, _, _ = call_tool(st, token, "delete_article", {"id": aid})
        assert err
        err, dela, _ = call_tool(st, token, "delete_article", {"id": aid, "agreed_in_chat": True})
        assert not err and dela["deleted"] is True
        print("[OK] Статьи (preview/import_json/publish/update_published/unpublish/delete)")

        # 4. Автопостинг (SOCIAL_DRY_RUN=1, без сети)
        err, soc_st, soc_txt = call_tool(st, token, "get_social_status")
        assert not err and soc_st["dry_run"] is True and token not in soc_txt

        err, ap, _ = call_tool(st, token, "create_autopost", {"kind": "post", "title": "Тест", "text": "Черновик поста"})
        assert not err and ap["status"] == "draft"
        pid = ap["id"]

        err, ap2, _ = call_tool(st, token, "update_autopost", {"id": pid, "text": "Обновлённый текст поста"})
        assert not err and ap2["text"] == "Обновлённый текст поста"

        err, _, _ = call_tool(st, token, "approve_autopost", {"id": pid})
        assert err
        err, ap3, _ = call_tool(st, token, "approve_autopost", {"id": pid, "agreed_in_chat": True})
        assert not err and ap3["status"] == "approved" and ap3.get("approved_in_chat") is True

        err, ap4, _ = call_tool(st, token, "unapprove_autopost", {"id": pid})
        assert not err and ap4["status"] == "draft"

        err, _, _ = call_tool(st, token, "delete_autopost", {"id": pid})
        assert err
        err, ap5, _ = call_tool(st, token, "delete_autopost", {"id": pid, "agreed_in_chat": True})
        assert not err and ap5["deleted"] is True
        print("[OK] Автопостинг (status/update/approve/unapprove/delete)")

        # 5. Аналитика (сначала без токена -> 503, потом с заглушкой metrika._get)
        err, _, txt = call_tool(st, token, "get_site_analytics", {"days": 7})
        assert err and "Метрики" in txt

        orig_get = metrika._get
        def fake_metrika(path, params):
            if path == "data/bytime":
                return {"time_intervals": [["2026-12-17", "2026-12-17"]], "data": [{"metrics": [[12], [9]]}]}
            if "ym:pv:URLPath" in params.get("dimensions", ""):
                return {"data": [{"dimensions": [{"name": "/blog/test-slug/"}], "metrics": [50, 40]}]}
            if "ym:s:startURLPath" in params.get("dimensions", ""):
                if "lastTrafficSource" in params.get("dimensions", ""):
                    return {"data": [{"dimensions": [{"name": "/blog/test-slug/"}, {"name": "Поиск"}], "metrics": [10]}]}
                return {"data": [{"dimensions": [{"name": "/blog/test-slug/"}], "metrics": [15, 120, 20.5, 2.1]}]}
            if "paramsLevel1" in params.get("dimensions", ""):
                return {"data": [{"dimensions": [{"name": "blog_read"}, {"name": "test-slug"}], "metrics": [8]}]}
            if params.get("dimensions"):
                return {"data": [{"dimensions": [{"name": "Прямые заходы"}], "metrics": [12]}]}
            return {"totals": [12, 9, 34, 15.0, 95.0, 2, 1, 3]}

        metrika._get = fake_metrika
        try:
            err, sa, _ = call_tool(st, token, "get_site_analytics", {"days": 30})
            assert not err and sa["current"]["visits"] == 12 and sa["period"]["days"] == 30
            err, aa, _ = call_tool(st, token, "get_articles_analytics", {"days": 90})
            assert not err and aa["period"]["days"] == 90 and "test-slug" in aa["stats"]
        finally:
            metrika._get = orig_get
        print("[OK] Аналитика (get_site_analytics/get_articles_analytics, 7/30/90)")

        # 6. Брифы
        brief_cfg = {
            "company": "ООО Ромашка",
            "project": "Лендинг",
            "title": "Бриф для Ромашки",
            "intro": "Ответьте на несколько вопросов.",
            "sections": [
                {"id": "sec1", "title": "Проект и связь", "fields": [
                    {"id": "contact_name", "label": "Ваше имя", "type": "text", "required": True},
                    {"id": "goal", "label": "Цель сайта", "type": "textarea"},
                ]}
            ],
        }
        err, cb, _ = call_tool(st, token, "create_brief", {"config": brief_cfg})
        assert not err and cb["ok"] and cb["brief"]["slug"]
        bslug = cb["brief"]["slug"]

        err, lb, _ = call_tool(st, token, "list_briefs")
        assert not err and any(x["slug"] == bslug for x in lb["briefs"])

        err, gb, _ = call_tool(st, token, "get_brief", {"slug": bslug})
        assert not err and gb["config"]["company"] == "ООО Ромашка"

        brief_cfg["title"] = "Обновлённый бриф Ромашки"
        err, ub, _ = call_tool(st, token, "update_brief", {"slug": bslug, "config": brief_cfg})
        assert not err and ub["ok"]

        # Имитируем ответ клиента и отмечаем просмотренным
        b_rec = briefs.find(st, index.DATA, bslug)
        briefs.submit(st, index.DATA, b_rec, {"answers": {"contact_name": "Иван", "goal": "Продажи"}})
        err, ms, _ = call_tool(st, token, "mark_brief_seen", {"slug": bslug})
        assert not err and ms["seen"] is True

        # Очистка ответов: без согласия -> отказ, с согласием -> ok
        err, _, _ = call_tool(st, token, "clear_brief_answers", {"slug": bslug})
        assert err
        err, cl, _ = call_tool(st, token, "clear_brief_answers", {"slug": bslug, "agreed_in_chat": True})
        assert not err and cl["cleared"] is True

        # Удаление брифа: без согласия -> отказ, с согласием -> ok
        err, _, _ = call_tool(st, token, "delete_brief", {"slug": bslug})
        assert err
        err, db, _ = call_tool(st, token, "delete_brief", {"slug": bslug, "agreed_in_chat": True})
        assert not err and db["deleted"] is True
        print("[OK] Брифы (create/list/get/update/mark_seen/clear_answers/delete)")

        # 7. Пользователи и доступ агента
        err, us, us_txt = call_tool(st, token, "list_users")
        assert not err and [u["login"] for u in us["users"]] == ["alina"]
        assert "password" not in us_txt and "hash" not in us_txt

        # Себе выдать ссылку нельзя
        err, _, _ = call_tool(st, token, "create_user_setup_link", {"login": "pavel", "agreed_in_chat": True})
        assert err
        # Без согласия нельзя
        err, _, _ = call_tool(st, token, "create_user_setup_link", {"login": "alina"})
        assert err
        # С согласием -> выдаётся одноразовая ссылка
        err, sl, _ = call_tool(st, token, "create_user_setup_link", {"login": "alina", "agreed_in_chat": True})
        assert not err and sl["url"].startswith("https://aktuality.ru/admin/#/setup/")

        # Статус агента не раскрывает токен и хеш
        err, ag, ag_txt = call_tool(st, token, "get_agent_status")
        assert not err and ag["active"] is True and ag["hint"] == token[-4:]
        assert token not in ag_txt and "hash" not in ag_txt

        # Отзыв токена: без согласия -> отказ, с согласием -> ok, потом HTTP 401
        err, _, _ = call_tool(st, token, "revoke_agent_token")
        assert err
        err, rv, _ = call_tool(st, token, "revoke_agent_token", {"agreed_in_chat": True})
        assert not err and rv["active"] is False
        code401, _ = rpc(st, token, "tools/list")
        assert code401 == 401, f"Ожидался 401 после отзыва токена, получено {code401}"
        print("[OK] Пользователи и доступ агента (list_users/setup_link/agent_status/revoke->401)")

        print("\nALL MCP TESTS PASSED!")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    run_all()
