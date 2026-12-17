"""End-to-end data flows for the v2 monitoring workspace."""
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path

import app
import store
import watches
from signals import DEFAULT_SETTINGS, now


def watch(db, **kwargs):
    fields = dict(demo=0, name="订阅", keywords=["自动化"])
    fields.update(kwargs)
    return watches.change(db, fields, store.CATEGORIES)


class BudgetTests(unittest.TestCase):
    def amount(self, text, budget=None):
        return watches.budget_for(dict(title=text,description="",budget=budget))[0]

    def test_explicit_amount_normalization(self):
        self.assertEqual(self.amount("采购预算：12.5 万元"), 12_500_000)
        self.assertEqual(self.amount("预算 ￥１，９９９．９０"), 199_990)
        self.assertEqual(self.amount("最高限价：人民币2亿元"),20_000_000_000)
        self.assertEqual(self.amount("Budget CNY 750"), 75_000)
        self.assertEqual(self.amount("预算 500 元/月"),50_000)

    def test_ambiguous_or_foreign_amounts_are_not_budgets(self):
        for text in ("预算 300 美元", "Budget $800", "预算 1000-2000 元", "预算10万至30万",
                     "成本为 500 元", "预算 10 万元，最高限价 12 万元", "预算2025年", "预算 2 万港元"):
            with self.subTest(text=text):
                self.assertIsNone(self.amount(text))
        self.assertEqual(self.amount("预算 3000 元",150),150)

    def test_invalid_manual_budget_rejected(self):
        for bad in ("0.005", "-1", "NaN", "1e20", "0美元"):
            with self.assertRaises(ValueError):
                watches.amount_cents(bad)


class WatchFlows(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.path = Path(self.tmp.name)/"working.sqlite3"
        store.initialize(self.path)
        self.cx = store.connect(self.path)
        self.db = self.cx.__enter__()

    def tearDown(self):
        self.cx.__exit__(None,None,None)
        self.tmp.cleanup()

    def get(self, **kwargs):
        return store.query(self.db, {"demo":"0", **kwargs})

    def test_rule_conditions_are_combined_and_exclusion_wins(self):
        rows = [
            dict(title="自动化 CRM",source="访谈",description="采购预算 2.5 万元"),
            dict(title="自动化 CRM 课程",source="访谈",budget="75000"),
            dict(title="自动化 CRM B",source="社群",budget="50000"),
            dict(title="自动化",source="访谈",budget="60000"),
            dict(title="自动化 CRM C",source="访谈",budget="120"),
            dict(title="自动化 CRM D",source="访谈"),
        ]
        store.insert(self.db,rows)
        rule=watch(self.db,keywords=["自动化","ｃｒｍ"],mode="all",sources=["访谈"],exclude=["课程"],
                   min_budget="25000",min_score=40,category="公开需求",paid=True)
        state=self.get(watch=str(rule["id"]))
        self.assertEqual(state["matches"],1)
        self.assertEqual(state["rows"][0]["title"],"自动化 CRM")
        self.assertEqual(state["rows"][0]["budget_estimate"],2_500_000)
        self.assertEqual(state["totals"]["count"],6)

    def test_age_stage_and_unread_decoupled_from_pagination(self):
        old=(now()-timedelta(days=10)).isoformat()
        store.insert(self.db,[dict(title=f"自动化 {i}",published=old if i==1 else "",stage="已成交" if i==2 else "")
                              for i in range(40)])
        rid=watch(self.db,days=7)["id"]
        first=self.get(watch="active")
        self.assertEqual(first["matches"],38)
        self.assertEqual(first["unread"],38)
        watches.mark_read(self.db,0,[dict(id=x["id"],rules=[rid]) for x in first["rows"]])
        self.assertEqual(self.get(view="watch",unread="1")["matches"],8)
        self.assertEqual(self.get(watch="active")["matches"],38)
        self.db.commit()
        with store.connect(self.path) as other:
            self.assertEqual(store.query(other,{"demo":"0"})["unread"],8)

    def test_multi_match_dedup_and_independent_read_status(self):
        store.insert(self.db,[{"title":"自动化报价"}])
        a=watch(self.db)["id"]
        b=watch(self.db,name="第二条",keywords=["报价"])["id"]
        state=self.get(watch="active")
        self.assertEqual((state["matches"],state["monitored"],state["unread"]),(1,1,1))
        x=state["rows"][0]
        self.assertEqual(x["matched"],[a,b])
        watches.mark_read(self.db,"0",[{"id":x["id"],"rules":[a]}])
        self.assertEqual(self.get(watch=str(a),unread="1")["matches"],0)
        self.assertEqual(self.get(watch=str(b),unread="1")["matches"],1)
        watch(self.db,id=b,action="toggle")
        self.assertEqual(self.get(view="watch",unread="1")["matches"],0)
        watch(self.db,id=a,name="重命名")
        self.assertEqual(self.get(watch=str(a),unread="1")["matches"],0)
        watch(self.db,id=a,keywords=["报价"])
        self.assertEqual(self.get(watch=str(a),unread="1")["matches"],1)
        watch(self.db,id=a,action="remove")
        self.assertEqual(self.get()["matches"],1)
        self.assertEqual(self.get(watch="active")["matches"],0)

    def test_rules_are_isolated_and_invalid_conditions_rejected(self):
        rid=watch(self.db,demo=1)["id"]
        self.assertFalse(self.get()["subscriptions"])
        with self.assertRaises(ValueError):
            watch(self.db,id=rid,action="remove")
        with self.assertRaises(ValueError):
            self.get(watch=str(rid))
        for config in [{"min_score":101},{"keywords":[]},{"mode":"bad"},{"exclude":["自动化"]},{"name":""}]:
            with self.assertRaises(ValueError):
                watch(self.db,**config)

    def test_markdown_daily_omits_private_fields_and_uses_first_seen_day(self):
        store.insert(self.db,[dict(title="自动化 [测试](x)",source="中文来源",description="<img src=x>",
                                      url="https://example.org/a(b)", note="私人备注", revenue="73.91",
                                      cost="12345.67", budget="123.45",follow_date=date.today().isoformat()),
                              dict(title="自动化旧线索"),dict(title="其他场景")])
        yesterday=(now()-timedelta(days=1)).isoformat()
        self.db.execute("UPDATE leads SET added=? WHERE title='自动化旧线索'",(yesterday,))
        watch(self.db)
        watch(self.db,name="测试",keywords=["测试"])
        content=store.brief(self.db,"0","active")
        for word in ("**1** 条","到期跟进","订阅、测试","¥123.45","&lt;img","a%28b%29"):
            self.assertIn(word,content)
        for word in ("私人备注","73.91","12345.67","<img","其他场景","旧线索"):
            self.assertNotIn(word,content)
        self.assertEqual(content.count("### 1."),1)
        self.assertIn("虚构样例",store.brief(self.db,"1"))

    def test_archive_restore_and_explicit_purge(self):
        row={"title":"自动化投标","revenue":"700.25","note":"回访"}
        store.insert(self.db,[row])
        rid=watch(self.db)["id"]
        x=self.get()["rows"][0]
        watches.mark_read(self.db,0,[dict(id=x["id"],rules=[rid])])
        store.trash(self.db,dict(action="archive",id=x["id"]))
        self.assertEqual(self.get()["totals"]["revenue"],0)
        self.assertEqual(self.get()["monitored"],0)
        self.assertEqual(store.insert(self.db,[row],refresh=True)["duplicate"],1)
        self.assertEqual(self.get(view="trash")["rows"][0]["note"],"回访")
        with self.assertRaises(ValueError):
            store.update(self.db,x["id"],dict(note="误改"))
        store.trash(self.db,dict(action="restore",id=x["id"]))
        self.assertEqual(self.get()["totals"]["revenue"],70025)
        self.assertEqual(self.get()["unread"],0)
        store.trash(self.db,dict(action="archive",id=x["id"]))
        with self.assertRaises(ValueError):
            store.trash(self.db,dict(action="purge",id=x["id"]))
        store.trash(self.db,dict(action="purge",id=x["id"],confirm=f"删除{x['id']}"))
        self.assertEqual(self.get(view="trash")["matches"],0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM watch_reads").fetchone()[0],0)

    def test_correction_preserves_tracking_and_resists_refresh(self):
        old=dict(title="旧标题",note="已寄样",budget="901.11",url="https://example.org/x")
        store.insert(self.db,[old,dict(title="无链接记录")])
        x=self.get(q="旧标题")["rows"][0]
        with self.assertRaisesRegex(ValueError,"重复"):
            store.correct(self.db,dict(id=x["id"],title="无链接记录",url=""))
        store.correct(self.db,dict(id=x["id"],title="新标题"))
        store.insert(self.db,[dict(old,heat=38)],refresh=True)
        y=self.get(q="新标题")["rows"][0]
        self.assertEqual((y["heat"],y["note"],y["budget"],y["added"]),(38,"已寄样",90111,x["added"]))
        self.assertEqual(json.loads(store.export([y],"json"))[0]["budget"],"901.11")
        self.assertEqual(y["breakdown"][0][0],30)

    def test_backup_restore_is_complete_and_wont_overwrite(self):
        rid=watch(self.db)["id"]
        store.insert(self.db,[dict(title="自动化",cost="999.91")])
        self.db.commit()
        backup=self.path.with_name("backup.sqlite3")
        restored=self.path.with_name("restored.sqlite3")
        store.copy_checked(self.path,backup)
        store.copy_checked(backup,restored,restore=True)
        with self.assertRaisesRegex(ValueError,"已存在"):
            store.copy_checked(backup,restored,restore=True)
        with store.connect(restored) as conn:
            state=store.query(conn,dict(demo="0",watch=str(rid)))
            self.assertEqual(state["rows"][0]["cost"],99991)
            self.assertEqual(state["unread"],1)
        invalid=self.path.with_name("unknown.db")
        with sqlite3.connect(invalid) as other:
            other.execute("CREATE TABLE unknown(a INTEGER)")
        with self.assertRaises(ValueError):
            store.copy_checked(invalid,self.path.with_name("bad.db"),restore=True)
        self.assertFalse(self.path.with_name("bad.db").exists())

    def test_original_schema_migrates_without_reseeding(self):
        legacy=self.path.with_name("legacy.db")
        with store.connect(legacy) as db:
            db.executescript(store.SCHEMA)
            db.execute("INSERT INTO settings VALUES(1,?)",(json.dumps(DEFAULT_SETTINGS),))
            db.execute("""INSERT INTO leads(hash,demo,added,title,description,url,source,published,heat,category,note)
                          VALUES('a',0,?,'老记录','','','访谈',?,3,'公开需求','历史备注')""",
                       (now().isoformat(),now().isoformat()))
        store.initialize(legacy)
        store.initialize(legacy)
        with store.connect(legacy) as db:
            row=store.query(db,{"demo":"0"})["rows"][0]
            self.assertEqual((row["note"],row["budget"],row["archived"]),("历史备注",None,""))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM leads").fetchone()[0],1)

    def test_failed_source_warning_does_not_leak_private_error(self):
        for key, err in [("A", "private"), ("B", "bad"), ("B", "")]:
            self.db.execute("INSERT INTO runs(stamp,source,error,added,duplicate) VALUES (?,?,?,0,0)",
                            (now().isoformat(),key,err))
        text=store.brief(self.db,"0")
        self.assertIn("失败的来源：A。",text)
        self.assertNotIn("private",text)
        self.assertNotIn("采集失败",store.brief(self.db,"1"))

    def test_cli_daily_and_filter(self):
        store.insert(self.db,[dict(title="自动化"),dict(title="其他")])
        rid=watch(self.db)["id"]
        self.db.commit()
        out=self.path.with_name("daily.md")
        stdout=io.StringIO()
        with redirect_stdout(stdout):
            app.cli(["--db",str(self.path),"daily","--watch",str(rid),"--output",str(out)])
            app.cli(["--db",str(self.path),"watches"])
            app.cli(["--db",str(self.path),"list","--watch","active","--unread"])
        self.assertIn("未读 1",stdout.getvalue())
        self.assertIn("自动化",out.read_text())
        self.assertNotIn("其他",out.read_text())
