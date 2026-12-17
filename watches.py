"""Local subscription matching, CNY budget extraction, and Chinese Markdown briefs."""
import html
import json
import re
import sqlite3
import unicodedata
from collections import Counter
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import quote

SCHEMA = """
CREATE TABLE IF NOT EXISTS subscriptions(
    id INTEGER PRIMARY KEY AUTOINCREMENT, demo INTEGER NOT NULL, name TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1, config TEXT NOT NULL, UNIQUE(demo,name)
);
CREATE TABLE IF NOT EXISTS watch_reads(
    rule_id INTEGER NOT NULL REFERENCES subscriptions(id) ON DELETE CASCADE,
    lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    PRIMARY KEY(rule_id,lead_id)
);
"""
# A plain price or a foreign-currency amount is not a budget.
_BUDGET = re.compile(
    r"(?:预算(?:总额|金额|上限)?|最高限价|愿意?支付|愿付|采购金额|budget)"
    r"[约为是共计在人民币不超过\s:=(]*"
    r"(?P<cny>cny|rmb|¥|人民币)?\s*"
    r"(?P<amount>(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?)"
    r"\s*(?P<unit>万|亿)?\s*(?P<currency>元|块钱|人民币|cny|rmb)?",
    re.I,
)
_AMBIGUOUS = re.compile(r"^(?:[-~—至到美元欧镑日港澳韩$€£¥]|usd|eur|hkd|gbp|jpy|[0-9]|[,.]\d)", re.I)


def amount_cents(value):
    if value is None or value == "":
        return None
    try:
        num = Decimal(str(value))
        if not num.is_finite() or num < 0 or num > 999_999_999_999 or num.as_tuple().exponent < -2:
            raise ValueError
        return int(num * 100)
    except (InvalidOperation, ValueError):
        raise ValueError("预算须为非负人民币金额，最多 12 位整数、2 位小数") from None


def budget_for(item):
    """Keep inferred evidence separate from explicit user input."""
    if item.get("budget") is not None:
        return item["budget"], "手动填报"
    text = unicodedata.normalize("NFKC", item["title"] + "\n" + item["description"])
    values = {}
    for m in _BUDGET.finditer(text):
        evidence = m[0].strip()
        if not (m["currency"] or m["cny"] or "人民币" in evidence or m["unit"]):
            continue
        if _AMBIGUOUS.search(text[m.end():].lstrip()):
            continue
        try:
            raw = Decimal(m["amount"].replace(",", ""))
            factor = {None: 1, "万": 10_000, "亿": 100_000_000}[m["unit"]]
            cents = amount_cents(raw * factor)
        except ValueError:
            continue
        values[cents] = evidence[:64]
    if len(values) == 1:
        return next(iter(values.items()))
    return None, "原文有多个金额，请核实后手动填报" if values else "未发现明确人民币预算"


def _label(value, limit):
    if (not isinstance(value, str) or len(value.strip()) > limit or
            any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in value)):
        raise ValueError(f"规则文字须为单行，最多 {limit} 个字符")
    return value.strip()


def _list(values, length=40):
    if not isinstance(values, list) or len(values) > 30:
        raise ValueError("每项最多 30 个词或来源")
    return list(dict.fromkeys(w for w in (_label(v, length) for v in values) if w))


def normalized_watch(data, categories):
    name = _label(data.get("name", ""), 36)
    if not name:
        raise ValueError("请填写规则名称")
    keywords, excludes = _list(data.get("keywords", [])), _list(data.get("exclude", []))
    sources = _list(data.get("sources", []), 80)
    category = data.get("category", "")
    mode = data.get("mode", "any")
    minimum = int(str(data.get("min_score") or 0))
    days = int(str(data.get("days") or 0))
    if category not in ["", *categories] or mode not in ("any", "all"):
        raise ValueError("无效的分类或匹配方式")
    if not 0 <= minimum <= 100 or days not in (0, 1, 3, 7, 30, 90):
        raise ValueError("请检查最低评分和发布时限")
    if set(map(fold,keywords)) & set(map(fold,excludes)):
        raise ValueError("同一个词不能同时要求出现和排除")
    flags = {k:data.get(k, default) for k, default in (("paid", False), ("open_only", True))}
    if not all(isinstance(v, bool) for v in flags.values()):
        raise ValueError("请检查付费与跟进选项")
    cfg = dict(keywords=keywords, exclude=excludes, sources=sources, category=category,
               mode=mode, min_score=minimum, min_budget=amount_cents(data.get("min_budget")),
               days=days, **flags)
    if not any([keywords, excludes, sources, category, minimum, cfg["min_budget"] is not None,
                days, cfg["paid"]]):
        raise ValueError("至少设置一个关键词、来源、分类、时限、评分或预算条件")
    return name, cfg


def get_rules(db, demo):
    rows = db.execute("SELECT * FROM subscriptions WHERE demo=? ORDER BY id", (int(demo),))
    return [dict(id=row["id"], name=row["name"], enabled=bool(row["enabled"]),
                 count=0, unread=0, **json.loads(row["config"])) for row in rows]


def change(db, data, categories):
    demo = int(data["demo"]) if data.get("demo") in (0, 1, "0", "1") else -1
    if demo == -1:
        raise ValueError("请选择数据库")
    kind, key = data.get("action", "save"), int(data.get("id") or 0)
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    if key:
        old = db.execute("SELECT * FROM subscriptions WHERE id=? AND demo=?", (key, demo)).fetchone()
        if not old:
            raise ValueError("规则已不存在")
        if kind == "remove":
            db.execute("DELETE FROM subscriptions WHERE id=?", (key,))
            return {"removed": key}
        if kind == "toggle":
            db.execute("UPDATE subscriptions SET enabled=1-enabled WHERE id=?", (key,))
            return {"id":key, "enabled":not bool(old["enabled"])}
    if kind != "save":
        raise ValueError("未知的规则操作")
    name, config = normalized_watch(data, categories)
    content = json.dumps(config, ensure_ascii=False, sort_keys=True)
    try:
        if key:
            db.execute("UPDATE subscriptions SET name=?,config=? WHERE id=?", (name,content,key))
            if old["config"] != content:
                db.execute("DELETE FROM watch_reads WHERE rule_id=?", (key,))
        else:
            if db.execute("SELECT count(*) FROM subscriptions WHERE demo=?", (demo,)).fetchone()[0] >= 50:
                raise ValueError("每个库支持最多 50 条规则")
            key = db.execute("INSERT INTO subscriptions(demo,name,config) VALUES(?,?,?)",
                             (demo,name,content)).lastrowid
    except sqlite3.IntegrityError:
        raise ValueError("此名称已使用，请换一个规则名称") from None
    return {"id":key}


def fold(text):
    return unicodedata.normalize("NFKC", text).casefold()


def matches(item, body, age, rule):
    if not rule["enabled"] or item["score"] < rule["min_score"]:
        return False
    if rule["category"] and rule["category"] != item["category"]:
        return False
    if rule["sources"] and item["source"] not in rule["sources"]:
        return False
    if rule["days"] and age >= rule["days"]:
        return False
    if rule["open_only"] and item["stage"] in ("已成交", "已放弃"):
        return False
    if rule["paid"] and not item["paid"]:
        return False
    if rule["min_budget"] is not None:
        value = item["budget_estimate"]
        if value is None or value < rule["min_budget"]:
            return False
    if any(fold(term) in body for term in rule["exclude"]):
        return False
    check = all if rule["mode"] == "all" else any
    return not rule["keywords"] or check(fold(term) in body for term in rule["keywords"])


class Monitor:
    """Evaluate all configured subscriptions once per query (counts include other pages)."""
    def __init__(self, db, demo, selected):
        self.rules = get_rules(db, demo)
        self.selected = str(selected or "")
        if self.selected not in ("", "active") and not any(str(r["id"]) == self.selected for r in self.rules):
            raise ValueError("该订阅不存在，请切回全部订阅")
        self.reads = set(map(tuple, db.execute(
            """SELECT rule_id,lead_id FROM watch_reads JOIN subscriptions ON rule_id=id
               WHERE demo=?""", (int(demo),))))
        self.unique = 0
        self.unread = 0

    def annotate(self, item, stamp):
        item["budget_estimate"], item["budget_hint"] = budget_for(item)
        item["matched"] = []
        item["unread"] = []
        if self.rules and not item["archived"]:
            body = fold(item["title"] + "\n" + item["description"])
            age = (stamp - datetime.fromisoformat(item["published"])).days
            for rule in self.rules:
                if matches(item, body, age, rule):
                    rid = rule["id"]
                    item["matched"].append(rid)
                    rule["count"] += 1
                    if (rid, item["id"]) not in self.reads:
                        item["unread"].append(rid)
                        rule["unread"] += 1
        self.unique += bool(item["matched"])
        self.unread += bool(item["unread"])

    def accepts(self, item, unread):
        if not self.selected and not unread:
            return True
        group = item["unread" if unread else "matched"]
        if self.selected in ("", "active"):
            return bool(group)
        return int(self.selected) in group


def mark_read(db, demo, mapping):
    if not isinstance(mapping, list) or len(mapping) > 30:
        raise ValueError("每次只能标记当前页")
    pairs = set()
    for item in mapping:
        if not isinstance(item, dict) or not isinstance(item.get("rules"), list) or len(item["rules"]) > 50:
            raise ValueError("标记格式不正确")
        for rule in item["rules"]:
            pairs.add((int(rule), int(item.get("id",0)), int(demo)))
    before = db.total_changes
    db.executemany("""INSERT OR IGNORE INTO watch_reads(rule_id,lead_id)
        SELECT s.id,l.id FROM subscriptions s JOIN leads l ON s.demo=l.demo
        WHERE s.id=? AND l.id=? AND s.demo=? AND s.enabled=1 AND l.archived=''""", pairs)
    return {"marked":db.total_changes-before}


def _md(value):
    line = " ".join(str(value).split())
    line = html.escape(line, quote=False)
    return re.sub(r"([\\`*_{}\[\]()|#~!])", r"\\\1", line)


def _money(cents):
    return f"¥{Decimal(cents)/100:,.2f}"


def daily(items, rules, demo, scope="", limit=10, day=None, failed_sources=()):
    """Build a concise public-facing summary from current records, omitting private notes."""
    day = day or date.today()
    if not 1 <= limit <= 50:
        raise ValueError("日报展示条数需为 1 至 50")
    names = {str(r["id"]):r["name"] for r in rules if r["enabled"]}
    if scope and scope != "active" and str(scope) not in names:
        raise ValueError("请选择已启用的规则")
    area = "全部启用的订阅" if scope == "active" else names.get(str(scope), "全库")
    incoming = [x for x in items if datetime.fromisoformat(x["added"]).astimezone().date() == day]
    due = sorted((x for x in items if x["due"]), key=lambda x:x["follow_date"])
    high = sum(x["score"] >= 70 for x in incoming)
    paid = sum(x["paid"] for x in incoming)
    sources = Counter(x["source"] for x in incoming)
    by_source = "、".join(f"{_md(k)} {n} 条" for k,n in sources.most_common(8))
    out = [f"# 商机日报 · {day.isoformat()}", "",
           f"范围：{'演示库（虚构样例）' if demo else '正式库'} · {_md(area)}",
           "", f"今日新入库 **{len(incoming)}** 条，其中高分 {high} 条，含付费信号 {paid} 条。当前有 **{len(due)}** 条到期跟进。"]
    if failed_sources:
        out += ["", "> 今日最近一次采集失败的来源：" + "、".join(_md(s) for s in failed_sources)
                + "。这些来源可能有遗漏，请检查采集记录。"]
    if by_source:
        out += ["", "主要来源：" + by_source + "。"]
    out += ["", f"## 今日优先核实（展示 {min(limit,len(incoming))} / {len(incoming)}）", ""]
    if not incoming:
        out += ["今天尚无新增记录。请核对采集结果和订阅条件。", ""]
    for rank, item in enumerate(incoming[:limit], 1):
        url = quote(item["url"], safe=":/?&=+,%#@_-~.")
        title = _md(item["title"])
        if url:
            title = f"[{title}]({url})"
        out += [f"### {rank}. {title}", "",
                f"- {item['score']} 分 · {_md(item['source'])} · {item['category']} · 竞争{item['competition_estimate']}"]
        if item["budget_estimate"] is not None:
            via = "填报" if item["budget"] is not None else "文本推测"
            out.append(f"- 预算（{via}）：{_money(item['budget_estimate'])}")
        if item["description"]:
            short = " ".join(item["description"].split())
            out.append("- 线索：" + _md(short[:160]) + ("…" if len(short)>160 else ""))
        if scope == "active" and item["matched"]:
            out.append("- 命中订阅：" + "、".join(_md(names[str(k)]) for k in item["matched"]))
        action = ("核对公告原文中的投标截止时间、资格和交付条款。" if item["category"] == "招标采购"
                  else item["suggestion"])
        out += [f"- 建议：{action}", ""]
    out += [f"## 待跟进（展示 {min(limit,len(due))} / {len(due)}）", ""]
    for item in due[:limit]:
        out.append(f"- {item['follow_date']} · {_md(item['title'])} · {item['stage']}")
    if not due:
        out.append("当前没有到期任务。")
    out += ["", "---", "", "按本机入库日统计，重复线索只计一次。评分及竞争程度仅供初筛，预算与需求请回到原文核实。", ""]
    return "\n".join(out)
