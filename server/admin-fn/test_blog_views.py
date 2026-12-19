"""Юнит-тесты счётчика просмотров блога и шаблонов render.py (автор «Студия Актуалити»)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))

import index as fn  # noqa: E402
import render  # noqa: E402


SAMPLE_ART = {
    "id": "abc123def456",
    "slug": "kak-obnovlyat-ceny-na-saite",
    "title": "Как обновлять цены на сайте без программиста",
    "lead": "Короткий разбор для владельцев малого бизнеса.",
    "author": {"login": "pavel", "name": "Павел"},
    "published_at": 1766100000,
    "updated": 1766100000,
    "reading_min": 4,
    "blocks": [{"type": "p", "html": "Текст статьи для проверки."}],
    "tags": ["сайты", "кабинет"],
}


class RenderAuthorAndViewsTests(unittest.TestCase):
    def test_article_author_is_studio_aktuality_everywhere(self):
        html = render.render_article(SAMPLE_ART, more=[])
        self.assertIn("<span>Студия Актуалити</span>", html)
        self.assertNotIn("<span>Павел</span>", html)
        self.assertIn('<meta property="article:author" content="Студия Актуалити">', html)
        self.assertIn('"@type": "Organization", "name": "Студия Актуалити"', html)
        self.assertNotIn('"@type": "Person"', html)

    def test_article_contains_views_counter_and_requisites(self):
        html = render.render_article(SAMPLE_ART, more=[])
        self.assertIn('class="a-views" data-views-slug="kak-obnovlyat-ceny-na-saite"', html)
        self.assertIn("/blog/view", html)
        self.assertIn("sessionStorage", html)
        self.assertIn("akt_own", html)
        self.assertIn("370228988944", html)
        self.assertIn("Шереметевский просп., 1, офис", html)

    def test_blog_index_contains_views_slots(self):
        html = render.render_index([SAMPLE_ART])
        self.assertIn('class="c-views" data-views-slug="kak-obnovlyat-ceny-na-saite"', html)
        self.assertIn("/blog/views?slugs=", html)


class BlogViewsEndpointTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["STORE"] = "local"
        os.environ["STORE_ROOT"] = self.tmp.name
        os.environ["LOCAL"] = "1"

    def tearDown(self):
        self.tmp.cleanup()

    def _call(self, method, path, body=None, query=None, origin="https://aktuality.ru", x_akt="1"):
        headers = {"Origin": origin}
        if x_akt is not None:
            headers["X-Akt"] = x_akt
        ev = {
            "httpMethod": method,
            "path": path,
            "headers": headers,
            "queryStringParameters": query or {},
            "body": json.dumps(body) if body is not None else "",
        }
        r = fn.handler(ev, None)
        return r["statusCode"], json.loads(r["body"]) if r["body"] else {}, r["headers"]

    def test_increment_and_read_single_and_batch(self):
        st, d, hdr = self._call("GET", "/blog/views", query={"slug": "test-post"})
        self.assertEqual(st, 200)
        self.assertEqual(d, {"slug": "test-post", "views": 0})
        self.assertEqual(hdr.get("Access-Control-Allow-Origin"), "https://aktuality.ru")

        st, d, _ = self._call("POST", "/blog/view", body={"slug": "test-post"})
        self.assertEqual(st, 200)
        self.assertEqual(d, {"slug": "test-post", "views": 1})

        st, d, _ = self._call("POST", "/blog/view", body={"slug": "test-post"})
        self.assertEqual(st, 200)
        self.assertEqual(d, {"slug": "test-post", "views": 2})

        st, d, _ = self._call("GET", "/blog/views", query={"slugs": "test-post,other-post"})
        self.assertEqual(st, 200)
        self.assertEqual(d["views"], {"test-post": 2, "other-post": 0})

    def test_invalid_slug_rejected(self):
        st, _, _ = self._call("POST", "/blog/view", body={"slug": "../etc/passwd"})
        self.assertEqual(st, 400)
        st, _, _ = self._call("GET", "/blog/views", query={"slug": ""})
        self.assertEqual(st, 400)

    def test_post_requires_origin_and_header(self):
        st, _, _ = self._call("POST", "/blog/view", body={"slug": "test-post"}, origin="https://evil.example")
        self.assertEqual(st, 403)
        st, _, _ = self._call("POST", "/blog/view", body={"slug": "test-post"}, x_akt=None)
        self.assertEqual(st, 403)


if __name__ == "__main__":
    unittest.main()
