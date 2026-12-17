import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path

import app
import signals
import store


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.path = Path(self.temp.name) / "data.sqlite3"
        store.initialize(self.path)
        self.db = store.connect(self.path)
        self.conn = self.db.__enter__()

    def tearDown(self):
        self.db.__exit__(None, None, None)
        self.temp.cleanup()

    def state(self, **kw):
        return store.query(self.conn, {"demo": "0", **kw})

    def test_demo_is_separate_and_seeded_once(self):
        store.initialize(self.path)
        demo = self.state(demo="1")
        self.assertEqual(demo["matches"], 13)
        self.assertTrue(all(item["demo"] for item in demo["rows"]))
        self.assertEqual(self.state()["matches"], 0)
        store.insert(self.conn, [{"title": demo["rows"][0]["title"]}])
        self.assertEqual(self.state()["matches"], 1)
        self.assertFalse(store.query(self.conn, {})["demo"])
        with self.assertRaises(ValueError):
            store.parse(store.export(demo["rows"], "json"), "json")

    def test_atomic_import_and_csv(self):
        rows = store.parse("\ufeff标题,描述,热度\r\n标题A,\"文本,内容\",2\n标题B,文本,-1", "csv")
        with self.assertRaisesRegex(ValueError, "第 2 条"):
            store.insert(self.conn, rows)
        self.assertEqual(self.state()["matches"], 0)
        store.insert(self.conn, rows[:1])
        self.assertEqual(self.state()["rows"][0]["description"], "文本,内容")

    def test_url_and_title_dedup(self):
        rows = [
            {"title":"A", "url":"https://EXAMPLE.org/a/?b=1&utm_source=3#main"},
            {"title":"B", "url":"http://example.org/a?b=1"},
            {"title":" 无 标题  Ａ "}, {"title":"无标题a"},
        ]
        self.assertEqual(store.insert(self.conn, rows), {"added":2, "duplicate":2})
        for bad in ["javascript:alert(1)", "https://user@test.org", "https://a b"]:
            with self.assertRaises(ValueError):
                store.insert(self.conn, [{"title":"无效", "url":bad}])

    def test_tracking_and_refresh_preserve_notes(self):
        old = {"title":"需求", "url":"https://example.org/1"}
        store.insert(self.conn, [old])
        i = self.state()["rows"][0]["id"]
        store.update(self.conn, i, dict(stage="验证中", note="回访", favorite=True,
                                       follow_date=date.today().isoformat(), competition="低"))
        store.insert(self.conn, [dict(old, heat=33, title="新标题")], refresh=True)
        self.assertEqual(self.state(view="fav", q="回访", competition_estimate="低")["rows"][0]["heat"],33)
        self.assertEqual(self.state(view="due")["matches"], 1)
        store.update(self.conn, i, dict(stage="已成交", revenue="15.30", cost="14.70"))
        out = self.state()
        self.assertEqual(out["totals"]["won"], 1)
        self.assertEqual(out["totals"]["due"], 0)
        self.assertEqual(out["rows"][0]["net"], 60)
        self.assertEqual(json.loads(store.export(out["rows"], "json"))[0]["net"], "0.60")
        self.assertEqual(out["sources"]["手动导入"]["cost"], 1470)

    def test_invalid_amount_and_fields(self):
        for num in ["1.512", "NaN", "-5", "1e42"]:
            with self.assertRaises(ValueError):
                store.money(num)
        for bad in [{"stage":"错误"}, {"competition":"不知道"}, {"follow_date":"2023-02-29"}]:
            with self.assertRaises(ValueError):
                store.tracking(bad)

    def test_csv_formula_and_json_roundtrip(self):
        store.insert(self.conn, [{"title":"=1+1", "cost":"1.20", "description":"多行\n字符"}])
        out = self.state()["rows"]
        text = store.export(out, "csv").lstrip("\ufeff")
        row = next(csv.DictReader(io.StringIO(text)))
        self.assertEqual(row["title"], "'=1+1")
        self.assertEqual(row["net"], "-1.20")
        restored = store.parse(store.export(out, "json"), "json")[0]
        self.assertEqual(restored["title"], "=1+1")
        self.assertEqual(restored["cost"], "1.20")

    def test_search_filter_sort_pagination(self):
        store.insert(self.conn, [dict(title=f"查询 {i}", heat=i) for i in range(37)])
        self.assertEqual(self.state(period="today", sort="heat")["rows"][0]["heat"], 36)
        self.assertEqual(len(self.state(page=2)["rows"]), 7)
        self.assertEqual(self.state(q="查询 23")["matches"],1)
        self.assertEqual(self.state(category="行业资讯")["matches"],0)

    def test_save_keywords_rescores_existing_data(self):
        store.insert(self.conn, [{"title":"Design Tool"}])
        old = self.state()["rows"][0]["score"]
        cfg = store.settings(self.conn)
        store.save_settings(self.conn, dict(cfg,keywords=["DESIGN"]))
        self.assertEqual(self.state()["rows"][0]["score"],old+10)

    def test_source_failure_does_not_rollback_other_sources(self):
        def feed(source, query):
            if source=="hn":
                raise TimeoutError("offline")
            return [{"title": "新需求", "source":"GitHub Issues"}]
        runs=store.refresh_sources(self.path, ["hn","github"], feed)
        self.assertEqual(runs[0]["error"], "offline")
        self.assertEqual(runs[1]["added"],1)
        self.assertEqual(self.state(category="开源社区")["matches"],1)

    def test_cli_json_import_follow_and_export(self):
        path = self.path.with_suffix(".json")
        path.write_text('[{"title":"访谈记录"}]',encoding="utf8")
        def run(*args):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(app.cli(["--db",str(self.path),*args]),0)
        run("import",str(path))
        i=self.state()["rows"][0]["id"]
        run("track",str(i),"--stage","已成交","--revenue","730.11")
        run("export",str(path),"--format","json","--view","won")
        self.assertEqual(json.loads(path.read_text())[0]["revenue"],"730.11")


class AnalysisTests(unittest.TestCase):
    def test_score_limits_explanation_and_decay(self):
        now = signals.now()
        row = dict(title="每天需要手动对账，预算 500 元", description="", heat=500, published=now.isoformat())
        out = signals.score(row, ["对账"], now)
        self.assertEqual(out["score"], 100)
        self.assertEqual(sum(x[0] for x in out["breakdown"]), 100)
        self.assertEqual(signals.score(row, ["对账"], now+timedelta(days=30))["score"], 85)

    def test_competition(self):
        for clue, label in [("多家供应商","高"),("有竞品","中"),("找不到现成","低"),("未知","待核实")]:
            self.assertEqual(signals.estimate_competition(dict(title=clue,description=""))[0],label)

    def test_hn_and_github(self):
        hn = {"hits":[dict(title="Ask HN",objectID="123",points=1,num_comments=5,
                           story_text="<p>Need &amp; help</p>", created_at="2025-01-01T12:00:00Z")]}
        item=signals.collect("hn","a",lambda _:hn)[0]
        self.assertEqual((item["heat"],item["description"]),(6,"Need & help"))
        self.assertTrue(item["url"].endswith("id=123"))
        gh={"items":[dict(title="feature",html_url="https://github.com/a/b/issues/22",
                          reactions={"+1":4},comments=2,created_at="2025-01-01T00:00:00Z")]}
        self.assertEqual(signals.collect("github","a",lambda _:gh)[0]["heat"],6)

    def test_rss_and_tenders(self):
        rss=b"""<rss><channel><item><title>News</title><link>https://example.com/1</link>
                 <pubDate>Sat, 28 Sep 2024 09:00:00 +0800</pubDate></item></channel></rss>"""
        self.assertEqual(signals.collect("news","",lambda _:rss)[0]["category"],"行业资讯")
        tender=b'<a href="./202512/t20251220_1234.htm"><b>Title</b></a>'
        row=signals.collect("tender","",lambda _:tender)[0]
        self.assertEqual(row["title"],"Title")
        self.assertTrue(row["url"].startswith(signals.TENDER_URL))
        with self.assertRaises(ValueError):
            signals.collect("tender","",lambda _:b"unknown format")
