"""SQLite persistence and shared import, export and selection routines."""
import csv
import hashlib
import io
import json
import os
import sqlite3
import tempfile
import watches
import unicodedata
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from signals import (UTC, DEFAULT_SETTINGS, SOURCE_NAMES, RULES, now, score, classify,
                     estimate_competition, collect, examples)

DB = Path(os.getenv("RADAR_DB", Path(__file__).parent / "data" / "radar.sqlite3"))
STAGES = ["待评估", "验证中", "洽谈中", "已成交", "已放弃"]
CATEGORIES = ["公开需求", "招标采购", "开源社区", "行业资讯"]
LEVELS = ["自动", "低", "中", "高", "待核实"]
COLUMNS = ["title", "description", "url", "source", "published", "heat", "category", "budget"]
TRACK = ["favorite", "stage", "note", "follow_date", "competition", "revenue", "cost"]
HEADER = COLUMNS + TRACK + ["score", "competition_estimate", "budget_estimate", "net", "demo"]
LABELS = ["标题", "描述", "链接", "来源", "发布时间", "热度", "分类", "预算", "收藏", "阶段", "备注", "跟进日期", "竞争程度", "收入", "成本"]
MAX_BYTES = 5_000_000
SCHEMA = """
CREATE TABLE IF NOT EXISTS leads(
 id INTEGER PRIMARY KEY, hash TEXT NOT NULL, demo INTEGER NOT NULL, added TEXT NOT NULL,
 title TEXT NOT NULL, description TEXT NOT NULL, url TEXT NOT NULL, source TEXT NOT NULL,
 published TEXT NOT NULL, heat INTEGER NOT NULL, category TEXT NOT NULL,
 favorite INTEGER NOT NULL DEFAULT 0, stage TEXT NOT NULL DEFAULT '待评估',
 note TEXT NOT NULL DEFAULT '', follow_date TEXT NOT NULL DEFAULT '', competition TEXT DEFAULT '自动',
 revenue INTEGER NOT NULL DEFAULT 0, cost INTEGER NOT NULL DEFAULT 0, UNIQUE(demo,hash)
);
CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs(
 id INTEGER PRIMARY KEY, stamp TEXT NOT NULL, source TEXT NOT NULL,
 added INTEGER NOT NULL, duplicate INTEGER NOT NULL, error TEXT NOT NULL
);
"""


@contextmanager
def connect(path=DB):
    db = sqlite3.connect(path, timeout=12)
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA foreign_keys=ON")
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize(path=DB):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as db:
        if db.execute("PRAGMA user_version").fetchone()[0] > 2:
            raise ValueError("当前数据库来自较新版本，请使用对应版本")
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA + watches.SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        fields = {row["name"] for row in db.execute("PRAGMA table_info(leads)")}
        for key, spec in (("budget","INTEGER"), ("edited","INTEGER NOT NULL DEFAULT 0"),
                          ("archived","TEXT NOT NULL DEFAULT ''")):
            if key not in fields:
                db.execute(f"ALTER TABLE leads ADD COLUMN {key} {spec}")
        db.execute("CREATE INDEX IF NOT EXISTS leads_scope ON leads(demo,archived,published)")
        db.execute("PRAGMA user_version=2")
        if db.execute("INSERT OR IGNORE INTO settings VALUES(1,?)", (json.dumps(DEFAULT_SETTINGS),)).rowcount:
            insert(db, list(examples()), demo=True)


def settings(db):
    return json.loads(db.execute("SELECT value FROM settings WHERE id=1").fetchone()[0])


def clean(value, limit):
    value = "" if value is None else str(value).strip()
    if len(value) > limit or "\0" in value or any(0xD800 <= ord(c) <= 0xDFFF for c in value):
        raise ValueError(f"字段过长或包含非法字符，最多 {limit} 字")
    return value


def save_settings(db, data):
    query = clean(data.get("query"), 80)
    kw, sources = data.get("keywords"), data.get("sources")
    if not query or not isinstance(kw, list) or len(kw) > 30:
        raise ValueError("请填写搜索词，最多允许 30 个关注词")
    if not isinstance(sources, list) or not sources or any(str(s) not in SOURCE_NAMES for s in sources):
        raise ValueError("请选择有效的来源")
    cfg = dict(query=query, keywords=list(dict.fromkeys(clean(k, 40) for k in kw if clean(k, 40))),
               sources=list(dict.fromkeys(sources)))
    db.execute("UPDATE settings SET value=? WHERE id=1", (json.dumps(cfg),))
    return cfg


def money(raw):
    try:
        amount = Decimal(str(raw or "0"))
        if not amount.is_finite() or not 0 <= amount <= 999999999 or amount.as_tuple().exponent < -2:
            raise ValueError
        return int(amount * 100)
    except (InvalidOperation, ValueError):
        raise ValueError("金额须为非负数，最多两位小数，最高 999999999 元") from None


def tracking(raw):
    values = {}
    for key in TRACK:
        if key not in raw:
            continue
        val = raw[key]
        if key in ("revenue", "cost"):
            val = money(val)
        elif key == "favorite":
            if str(val).lower() not in ("true", "false", "1", "0", "是", "否", ""):
                raise ValueError("收藏应为 0 或 1")
            val = int(str(val).lower() in ("true", "1", "是"))
        elif key == "stage":
            val = val or STAGES[0]
            if val not in STAGES:
                raise ValueError("未支持的跟进阶段")
        elif key == "competition":
            val = val or "自动"
            if val not in LEVELS:
                raise ValueError("未支持的竞争程度")
        elif key == "follow_date":
            val = date.fromisoformat(str(val)).isoformat() if val else ""
        else:
            val = clean(val, 4000)
        values[key] = val
    return values


def update(db, lead_id, raw):
    values = tracking(raw)
    if not values:
        raise ValueError("没有可保存的内容")
    sql = ",".join(f"{k}=?" for k in values)
    if not db.execute(f"UPDATE leads SET {sql} WHERE id=? AND archived=''", [*values.values(), lead_id]).rowcount:
        raise ValueError("找不到该机会")


def canonical(url, title):
    if not url:
        return "text:" + "".join(unicodedata.normalize("NFKC", title).casefold().split())
    parts = urlsplit(url)
    if (parts.scheme not in ("https", "http") or not parts.hostname or parts.username is not None
            or "\\" in url or any(c.isspace() or ord(c) < 32 for c in url)):
        raise ValueError("链接须为有效的 HTTP 或 HTTPS 地址")
    query = sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                   if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid"))
    return "url:" + parts.netloc.lower() + parts.path.rstrip("/") + "?" + urlencode(query)


def normalized(raw, stamp, demo):
    if not isinstance(raw, dict):
        raise ValueError("每条记录必须为对象")
    data = {k: raw[k] if k in raw else raw[label] for k, label in zip(COLUMNS + TRACK, LABELS)
            if k in raw or label in raw}
    title = clean(data.get("title"), 300)
    if not title:
        raise ValueError("标题不能为空")
    url = clean(data.get("url"), 2048)
    fingerprint = hashlib.sha256(canonical(url, title).encode()).hexdigest()
    try:
        heat = int(str(data.get("heat") or 0))
        if not 0 <= heat <= 1_000_000_000:
            raise ValueError
    except ValueError:
        raise ValueError("热度应为 0 到 10 亿之间的整数") from None
    try:
        published = datetime.fromisoformat(str(data.get("published") or stamp.isoformat()).replace("Z", "+00:00"))
        published = published.astimezone(UTC).replace(microsecond=0)
        if published > stamp + timedelta(minutes=5):
            raise ValueError
    except (ValueError, OverflowError, OSError):
        raise ValueError("请填写有效的 ISO 发布时间，不能晚于当前时间") from None
    row = dict(hash=fingerprint, demo=int(demo), added=stamp.isoformat(), title=title,
               source=clean(data.get("source"), 80) or "手动导入", url=url,
               description=clean(data.get("description"), 4000), heat=heat, budget=watches.amount_cents(data.get("budget")),
               published=published.isoformat(), **tracking(data))
    row["category"] = data.get("category") or classify(row)
    if row["category"] not in CATEGORIES:
        raise ValueError("无效分类，可选 " + "、".join(CATEGORIES))
    return row


def insert(db, rows, demo=False, *, refresh=False):
    stamp = now()
    validated = []
    for index, raw in enumerate(rows, 1):
        try:
            validated.append(normalized(raw, stamp, demo))
        except ValueError as exc:
            raise ValueError(f"第 {index} 条记录有误，{exc}") from exc
    added = 0
    for row in validated:
        sql = f"INSERT OR IGNORE INTO leads ({','.join(row)}) VALUES ({','.join('?' for _ in row)})"
        if db.execute(sql, tuple(row.values())).rowcount:
            added += 1
        elif refresh:
            db.execute("""UPDATE leads SET heat=:heat,
                          description=CASE WHEN edited THEN description ELSE :description END,
                          title=CASE WHEN edited THEN title ELSE :title END
                          WHERE demo=:demo AND hash=:hash AND archived='' """, row)
    return dict(added=added, duplicate=len(rows) - added)


def parse(content, fmt):
    if len(content.encode("utf-8")) > MAX_BYTES:
        raise ValueError("文件过大，最多 5 MB")
    content = content.lstrip("\ufeff").strip()
    if fmt == "json":
        rows = json.loads(content)
    elif fmt == "csv":
        try:
            rows = list(csv.DictReader(io.StringIO(content, newline=""), strict=True))
        except csv.Error as exc:
            raise ValueError("CSV 格式有误") from exc
    else:
        raise ValueError("仅支持 CSV 或 JSON")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 5000:
        raise ValueError("需导入 1 到 5000 条数据，JSON 请使用数组格式")
    if any(isinstance(r, dict) and str(r.get("demo", "")).lower() in ("1", "true") for r in rows):
        raise ValueError("演示数据不可导入正式库，请切换至演示库查看。")
    return rows


def refresh_sources(path=DB, sources=None, getter=collect):
    with connect(path) as db:
        cfg = settings(db)
    results = []
    for key in sources or cfg["sources"]:
        rec = dict(source=SOURCE_NAMES[key], added=0, duplicate=0, error="")
        try:
            rows = getter(key, cfg["query"])
            with connect(path) as db:
                rec.update(insert(db, rows, refresh=True))
        except Exception as exc:
            # One unavailable feed must not roll back the other feeds.
            rec["error"] = (str(exc) or type(exc).__name__)[:240]
        rec["stamp"] = now().isoformat()
        with connect(path) as db:
            db.execute("""INSERT INTO runs(stamp,source,added,duplicate,error)
                          VALUES (:stamp,:source,:added,:duplicate,:error)""", rec)
            db.execute("DELETE FROM runs WHERE id <= (SELECT MAX(id)-300 FROM runs)")
        results.append(rec)
    return results


def query(db, params, paginate=True):
    cfg = settings(db)
    demo = params.get("demo", "auto")
    real = db.execute("SELECT COUNT(*) FROM leads WHERE demo=0").fetchone()[0]
    use_demo = (not real) if demo == "auto" else (demo == "1")
    data = db.execute("SELECT * FROM leads WHERE demo=? ORDER BY published DESC,id DESC", (int(use_demo),))
    stamp = now()
    today = date.today().isoformat()
    words = str(params.get("q", "")).lower().split()
    min_score = int(params.get("min") or 0)
    period = params.get("period")
    view = params.get("view", "all")
    scope = params.get("watch") or ("active" if view == "watch" else "")
    monitor = watches.Monitor(db, use_demo, scope)
    totals = dict(archived=0, count=0, high=0, fav=0, active=0, due=0, revenue=0, cost=0, won=0)
    groups = {}
    stages = {s: 0 for s in STAGES}
    candidates = []
    for row in data:
        item = dict(row)
        item.pop("hash")
        if item["archived"]:
            totals["archived"] += 1
            if view != "trash":
                continue
        item.update(score(item, cfg["keywords"], stamp))
        level, reason = estimate_competition(item)
        if item["competition"] != "自动":
            level, reason = item["competition"], "已按你的调研结果手动标记"
        item.update(competition_estimate=level, reason=reason)
        item["net"] = item["revenue"] - item["cost"]
        active = item["stage"] in STAGES[1:3] or (item["stage"] == STAGES[0] and bool(item["follow_date"]))
        won = item["stage"] == STAGES[3]
        due = active and bool(item["follow_date"]) and item["follow_date"] <= today
        item.update(due=due)
        monitor.annotate(item, stamp)
        if not item["archived"]:
            totals["count"] += 1
            totals["high"] += item["score"] >= 70
            totals["fav"] += item["favorite"]
            totals["active"] += active
            totals["due"] += due
            totals["won"] += won
            stages[item["stage"]] += 1
            group = groups.setdefault(item["source"], dict(count=0, won=0, revenue=0, cost=0))
            group["count"] += 1
            group["won"] += won
            for field in ("revenue", "cost"):
                totals[field] += item[field]
                group[field] += item[field]
        if view == "trash" and not item["archived"]:
            continue
        if not monitor.accepts(item, str(params.get("unread","")) in ("1","True")):
            continue
        if ((view == "fav" and not item["favorite"]) or (view == "active" and not active)
            or (view == "due" and not due) or (view == "high" and item["score"] < 70)
            or (view == "won" and not won) or (view == "paid" and not item["paid"])
            or any(params.get(k) and params[k] != item[k] for k in ("source", "category", "stage", "competition_estimate"))
            or (period == "today" and datetime.fromisoformat(item["published"]).astimezone().date().isoformat() != today)
            or (period in ("7", "30") and datetime.fromisoformat(item["published"]) < stamp - timedelta(days=int(period)))
            or item["score"] < min_score):
            continue
        text = " ".join(item[k] for k in ["title", "description", "source", "note"]).lower()
        if all(w in text for w in words):
            candidates.append(item)

    order = params.get("sort", "score")
    if order == "follow":
        candidates.sort(key=lambda i: i["follow_date"] or "9999")
    elif order in ("score", "published", "heat", "net", "added"):
        candidates.sort(key=lambda i: i[order], reverse=True)
    if not paginate:
        return candidates
    page_size = 30
    pages = max(1, (len(candidates) + page_size - 1) // page_size)
    page = max(1, min(int(params.get("page", 1)), pages))
    return dict(rows=candidates[(page - 1) * page_size:page * page_size], page=page, pages=pages,
                matches=len(candidates), totals=totals, sources=groups, stages=stages, cfg=cfg,
                real=real, demo=use_demo, today=today, categories=CATEGORIES, levels=LEVELS,
                rules=RULES, feeds=SOURCE_NAMES, subscriptions=monitor.rules,
                monitored=monitor.unique, unread=monitor.unread,
                runs=[dict(r) for r in db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 12")])


def csv_safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
        return "'" + value
    return value


def export(items, fmt):
    rows = []
    for item in items:
        row = {key: item[key] for key in HEADER}
        for key in ("revenue", "cost", "net"):
            row[key] = format(Decimal(row[key]) / 100, ".2f")
        for key in ("budget","budget_estimate"):
            if row[key] is not None:
                row[key] = format(Decimal(row[key]) / 100, ".2f")
        rows.append(row)
    if fmt == "json":
        return json.dumps(rows, ensure_ascii=False, indent=2)
    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow(HEADER)
    for row in rows:
        writer.writerow(csv_safe(v) if k != "net" else v for k, v in row.items())
    return output.getvalue()


def correct(db, raw):
    """Update an existing record without losing tracking history, ID or first seen time."""
    lead_id = int(raw.get("id", 0))
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    old = db.execute("SELECT * FROM leads WHERE id=? AND archived=''", (lead_id,)).fetchone()
    if not old:
        raise ValueError("记录不存在或已移至回收站")
    fields = {k: old[k] for k in COLUMNS}
    if fields["budget"] is not None:
        fields["budget"] = format(Decimal(fields["budget"])/100, ".2f")
    fields.update({k:raw[k] for k in COLUMNS if k in raw})
    new = normalized(fields, now(), old["demo"])
    keys = [*COLUMNS, "hash"]
    edited = old["edited"] or any(new[k] != old[k] for k in ("title","description"))
    try:
        db.execute("UPDATE leads SET " + ",".join(k+"=?" for k in keys) + ",edited=? WHERE id=?",
                   [*(new[k] for k in keys), int(edited), lead_id])
    except sqlite3.IntegrityError:
        raise ValueError("修改后与另一条记录重复，请检查链接、标题及回收站") from None
    return {"id":lead_id}


def trash(db, raw):
    key = int(raw.get("id",0))
    op = raw.get("action")
    if op == "archive":
        changed = db.execute("UPDATE leads SET archived=? WHERE id=? AND archived=''", (now().isoformat(),key))
    elif op == "restore":
        changed = db.execute("UPDATE leads SET archived='' WHERE id=? AND archived<>''", (key,))
    elif op == "purge" and raw.get("confirm") == f"删除{key}":
        changed = db.execute("DELETE FROM leads WHERE id=? AND archived<>''", (key,))
    else:
        raise ValueError("请核对操作及永久删除确认文字")
    if not changed.rowcount:
        raise ValueError("当前记录已变化，请刷新后重试")
    return {"ok":True}


def brief(db, demo, watch="", limit=10):
    if not db.in_transaction:
        db.execute("BEGIN")
    if str(demo) not in ("0","1"):
        raise ValueError("请选择数据库")
    items = query(db, {"demo":str(demo),"watch":watch}, paginate=False)
    active = str(demo) == "1"
    rules = watches.get_rules(db, active)
    latest = {}
    if not active:
        for run in db.execute("SELECT source,stamp,error FROM runs ORDER BY id DESC"):
            if datetime.fromisoformat(run["stamp"]).astimezone().date() == date.today():
                latest.setdefault(run["source"],run["error"])
    failed = [name for name,error in latest.items() if error]
    return watches.daily(items, rules, active, watch, int(limit), failed_sources=failed)


def snapshot(db, output):
    """SQLite's online backup API includes WAL pages and yields a consistent database."""
    if db.in_transaction:
        raise ValueError("请在完成编辑后备份")
    with connect(output) as target:
        db.backup(target)
        target.execute("PRAGMA journal_mode=DELETE")
        if target.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("备份校验失败")


def copy_checked(source, output, *, restore=False):
    """Publish a new backup or a migrated working copy without touching existing files."""
    source, output = Path(source).resolve(strict=True), Path(output)
    if output.exists():
        raise ValueError("目标文件已存在，请指定新的路径")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp) / "staged.sqlite3"
        with connect(source) as db:
            names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"leads", "settings", "runs"}.issubset(names):
                raise ValueError("该文件缺少商机雷达数据表")
            if db.execute("PRAGMA user_version").fetchone()[0] > 2:
                raise ValueError("该库来自较新版本，请使用对应版本恢复")
            snapshot(db, staged)
        if restore:
            initialize(staged)
            with connect(staged) as db:
                if db.execute("PRAGMA foreign_key_check").fetchone():
                    raise ValueError("备份含不完整的订阅记录")
                query(db, {"demo":"0"})
                query(db, {"demo":"1"})
        # link() fails atomically if the target appeared during the backup.
        os.link(staged, output)
