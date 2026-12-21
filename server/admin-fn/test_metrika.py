import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, "/workspace/aktualiti/site/server/admin-fn")
import metrika
import render


class TestMetrikaAndRender(unittest.TestCase):
    def test_periods_includes_today(self):
        (c1, c2), (p1, p2), info = metrika._periods(7)
        self.assertTrue(info["includes_today"])
        self.assertEqual(c2, info["today"])

    def test_articles_weighted_avg_and_read_rate(self):
        def fake_get(path, params):
            dim = params.get("dimensions", "")
            if dim == "ym:pv:URLPath":
                return {"data": [
                    {"dimensions": [{"name": "/blog/post-1/"}], "metrics": [120, 80]},
                    {"dimensions": [{"name": "/blog/post-1"}], "metrics": [30, 20]},
                ]}
            if dim == "ym:s:startURLPath":
                # 90 visits with dur=100, bounce=10, depth=3.0; 10 visits with dur=20, bounce=90, depth=1.0
                # Weighted avg: dur=92, bounce=18.0, depth=2.8
                return {"data": [
                    {"dimensions": [{"name": "/blog/post-1/"}], "metrics": [90, 100.0, 10.0, 3.0]},
                    {"dimensions": [{"name": "/blog/post-1"}], "metrics": [10, 20.0, 90.0, 1.0]},
                ]}
            if dim == "ym:s:paramsLevel1,ym:s:paramsLevel2":
                return {"data": [
                    {"dimensions": [{"name": "blog_read"}, {"name": "post-1"}], "metrics": [50, 45]},
                ]}
            if dim == "ym:s:startURLPath,ym:s:lastTrafficSource":
                return {"data": [
                    {"dimensions": [{"name": "/blog/post-1/"}, {"name": "Search engine traffic"}], "metrics": [60]},
                    {"dimensions": [{"name": "/blog/post-1"}, {"name": "Search engine traffic"}], "metrics": [10]},
                    {"dimensions": [{"name": "/blog/post-1/"}, {"name": "Direct traffic"}], "metrics": [30]},
                ]}
            return {"data": []}

        with patch.object(metrika, "_get", side_effect=fake_get):
            res = metrika.articles(7)

        self.assertTrue(res["period"]["includes_today"])
        a = res["articles"]["post-1"]
        self.assertEqual(a["views"], 150)
        self.assertEqual(a["users"], 100)
        self.assertEqual(a["entries"], 100)
        self.assertEqual(a["duration"], 92)
        self.assertEqual(a["bounce"], 18.0)
        self.assertEqual(a["depth"], 2.8)
        self.assertEqual(a["reads"], 50)
        self.assertEqual(a["read_users"], 45)
        self.assertEqual(a["read_rate"], 45.0)
        # Merged sources: Search engine traffic = 70, Direct traffic = 30
        self.assertEqual(a["sources"], [
            {"name": "Search engine traffic", "value": 70},
            {"name": "Direct traffic", "value": 30},
        ])

    def test_render_includes_legal_and_blog_read_goal(self):
        art = {
            "slug": "test-post",
            "title": "Тестовая статья",
            "lead": "Лид",
            "author": {"name": "Павел"},
            "published_at": 1766000000,
            "blocks": [{"type": "p", "html": "Текст"}],
        }
        html_art = render.render_article(art)
        html_idx = render.render_index([art])
        self.assertIn('/assets/legal.css?v=3', html_art)
        self.assertIn('/assets/legal.js?v=5', html_art)
        self.assertIn('/assets/legal.css?v=3', html_idx)
        self.assertIn('/assets/legal.js?v=5', html_idx)
        # Fallback timer must call reachGoal('blog_read') twice total (IO + setTimeout)
        self.assertEqual(html_art.count("reachGoal','blog_read'"), 2)


class TestSourcesEvents(unittest.TestCase):
    G = [("demo_open", "111"), ("demo_change", ""), ("leads", "733482734")]

    def test_rows_no_label_no_data_and_conversion(self):
        def fake(path, params):
            self.assertNotIn("goalvisits", params["metrics"])  # пустой ID не уходит в запрос
            return {"data": [
                {"dimensions": [{"name": "spring"}], "metrics": [10, 50.0, 4, 1]},
                {"dimensions": [{"name": None}], "metrics": [5, 80.0, 0, 0]},
            ]}
        with patch.object(metrika, "_get", side_effect=fake):
            d = metrika.sources_events(7, self.G)
        s = d["slices"][0]
        self.assertEqual(s["status"], "ok")
        r0, r1 = s["rows"]
        self.assertEqual(r0["demo_open"], 4)
        self.assertIsNone(r0["demo_change"])  # цель не создана → нет данных
        self.assertEqual(r0["leads"], 1)
        self.assertEqual(r0["conversion"], 10.0)
        self.assertEqual(r1["name"], "без метки")
        self.assertTrue(r1["empty"])
        self.assertEqual(r1["leads"], 0)  # честный 0
        self.assertEqual(r1["conversion"], 0.0)
        self.assertEqual([g["ready"] for g in d["goals"]], [True, False, True])

    def test_zero_visits_gives_dash(self):
        with patch.object(metrika, "_get", return_value={"data": [{"dimensions": [{"name": "x"}], "metrics": [0, 0, 0, 0]}]}):
            d = metrika.sources_events(7, self.G)
        self.assertIsNone(d["slices"][0]["rows"][0]["conversion"])

    def test_empty_and_error(self):
        calls = {"n": 0}
        def fake(path, params):
            calls["n"] += 1
            if calls["n"] == 2:
                raise RuntimeError("Метрика ответила 500")
            return {"data": []}
        with patch.object(metrika, "_get", side_effect=fake):
            d = metrika.sources_events(7, self.G)
        st = [s["status"] for s in d["slices"]]
        self.assertEqual(st, ["empty", "error", "empty", "empty", "empty", "empty"])
        self.assertIn("500", d["slices"][1]["error"])

    def test_no_token_propagates(self):
        with patch.object(metrika, "_get", side_effect=metrika.NoToken()):
            with self.assertRaises(metrika.NoToken):
                metrika.sources_events(7, self.G)



class TestExpandedAnalytics(unittest.TestCase):
    def setUp(self):
        metrika._cache.clear()

    def test_events_funnel_and_form_errors(self):
        def fake(path, params):
            m = params.get("metrics", "")
            if "goal733482734reaches" in m:
                # 6 base + 12 reaches
                return {"totals": [100, 80, 240, 25.0, 95.0, 2.4, 5, 12, 2, 7, 4, 30, 14, 18, 70, 50, 32, 15]}
            if "goal733482734visits" in m:
                # visits + 12 goal visits
                return {"totals": [100, 5, 10, 2, 7, 4, 28, 12, 16, 68, 48, 30, 14]}
            return {"data": [], "totals": []}

        with patch.object(metrika, "_get", side_effect=fake):
            ev = metrika.events(7)
            fn = metrika.funnel(7)
            fe = metrika.form_errors(7)
            bd = metrika.breakdown(7, "devices")

        self.assertEqual(len(ev["events"]), 12)
        self.assertEqual(len(ev["scroll"]), 4)
        self.assertEqual(ev["scroll"][1]["rate"], 48.0)
        self.assertEqual(fn["steps"][0]["visits"], 100)
        self.assertEqual(fn["steps"][-1]["visits"], 5)
        self.assertEqual(fn["summary"]["lead_conversion"], 5.0)
        self.assertEqual(fn["summary"]["form_completion"], 50.0)
        self.assertEqual(fe["lead_error"]["reaches"], 2)
        self.assertEqual(fe["start_to_submit_rate"], 50.0)
        self.assertEqual(len(bd["slices"]), 1)
        self.assertEqual(bd["slices"][0]["key"], "device")

    def test_metrika_goals_management_and_fallback(self):
        def fake_stat(path, params):
            m = params.get("metrics", "")
            if "reaches" in m:
                return {"totals": [50, 40, 100, 20.0, 60.0, 2.0] + [1] * 12}
            return {"totals": [50] + [1] * 12}

        with patch.object(metrika, "_get", side_effect=fake_stat):
            with patch.object(metrika, "_mgmt_get", return_value={"goals": [{"id": 733482734, "name": "Заявка", "type": "action", "conditions": [{"url": "form_submit"}]}]}):
                res = metrika.metrika_goals(30)
            self.assertEqual(res["source"], "management_api")
            self.assertEqual(res["count"], 1)
            self.assertEqual(res["goals"][0]["tracked_key"], "form_submit")

            with patch.object(metrika, "_mgmt_get", side_effect=RuntimeError("403")):
                fb = metrika.metrika_goals(30)
            self.assertEqual(fb["source"], "static_fallback")
            self.assertEqual(fb["count"], 12)


if __name__ == "__main__":
    unittest.main()
