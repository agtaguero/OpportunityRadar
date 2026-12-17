#!/usr/bin/env python3
"""Local server and CLI entry point for 商机雷达."""
import argparse
import json
import os
import sqlite3
import sys
import threading
import shutil
import tempfile
import watches
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import store
from signals import SOURCE_NAMES

WEB = Path(__file__).resolve().parent / "web"
ASSETS = {"/workspace.js":("workspace.js","text/javascript"), "/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"), "/logo.svg": ("logo.svg", "image/svg+xml"),
          "/template.csv": ("../examples/template.csv", "text/csv")}
refresh_lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    server_version = "Radar/1"
    sys_version = ""

    def log_message(self, fmt, *args):
        # Search strings and local notes should not appear in access logs.
        pass

    def headers_for(self, length, mime, code=200, name=None):
        self.send_response(code)
        for key, value in [
            ("Content-Type", mime + ("; charset=utf-8" if mime.startswith("text/") else "")),
            ("Content-Length", str(length)),
            ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
            ("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"),
            ("Cache-Control", "no-store"),
        ]:
            self.send_header(key, value)
        if name:
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.end_headers()

    def send_bytes(self, raw, mime, code=200, name=None):
        self.headers_for(len(raw), mime, code, name)
        self.wfile.write(raw)

    def send_json(self, data, code=200):
        self.send_bytes(json.dumps(data, ensure_ascii=False).encode(), "application/json", code)

    def handle_request(self, write):
        host = self.headers.get("Host")
        allowed = {f"{h}:{self.server.server_port}" for h in ("localhost", "127.0.0.1")}
        if self.server.server_port == 80:
            allowed.update({"localhost", "127.0.0.1"})
        if host not in allowed or self.headers.get("Origin", "http://" + host) != "http://" + host:
            return self.send_json({"error": "仅允许本机同源访问"}, 403)
        db_path = self.server.db_path
        try:
            target = urlsplit(self.path)
            url = target.path
            if write:
                if self.headers.get_content_type() != "application/json" or self.headers.get("X-Radar") != "1":
                    return self.send_json({"error": "请使用本机页面操作"}, 403)
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 12_000_000:
                    raise ValueError("请求过大或为空")
                obj = json.loads(self.rfile.read(length))
                if not isinstance(obj, dict):
                    raise ValueError("数据格式错误")
                if url == "/api/refresh":
                    if not refresh_lock.acquire(blocking=False):
                        return self.send_json({"error": "已有采集任务正在运行"}, 409)
                    try:
                        runs = store.refresh_sources(db_path)
                    finally:
                        refresh_lock.release()
                    return self.send_json({"runs": runs})
                with store.connect(db_path) as db:
                    if url == "/api/backup":
                        with tempfile.TemporaryDirectory(dir=Path(db_path).parent) as folder:
                            target = Path(folder) / "snapshot.sqlite3"
                            store.snapshot(db, target)
                            with target.open("rb") as file:
                                self.headers_for(target.stat().st_size, "application/vnd.sqlite3",
                                                 name=f"radar-backup-{date.today()}.sqlite3")
                                shutil.copyfileobj(file, self.wfile)
                        return
                    if url == "/api/subscription":
                        result = watches.change(db, obj, store.CATEGORIES)
                    elif url == "/api/read":
                        result = watches.mark_read(db, obj.get("demo"), obj.get("items"))
                    elif url == "/api/correct":
                        result = store.correct(db, obj)
                    elif url == "/api/trash":
                        result = store.trash(db, obj)
                    elif url == "/api/track":
                        if obj.get("edit") == "1":
                            store.correct(db, obj)
                        store.update(db, int(obj.get("id", 0)), obj)
                        result = {"ok": True}
                    elif url == "/api/settings":
                        result = store.save_settings(db, obj)
                    elif url == "/api/import":
                        rows = store.parse(str(obj.get("content", "")), obj.get("format"))
                        result = store.insert(db, rows)
                    else:
                        return self.send_json({"error": "接口不存在"}, 404)
                return self.send_json(result)
            if url in ASSETS:
                path, mime = ASSETS[url]
                return self.send_bytes((WEB / path).read_bytes(), mime, name="template.csv" if url == "/template.csv" else None)
            params = dict(parse_qsl(target.query, max_num_fields=24))
            with store.connect(db_path) as db:
                if url == "/api/radar":
                    return self.send_json(store.query(db, params))
                if url == "/api/daily":
                    report = store.brief(db, params.get("demo","0"), params.get("watch",""),
                                         params.get("limit",10))
                    return self.send_json({"markdown":report, "date":date.today().isoformat()})
                if url == "/api/export":
                    fmt = "json" if params.get("format") == "json" else "csv"
                    content = store.export(store.query(db, params, paginate=False), fmt)
                    return self.send_bytes(content.encode(), "text/csv" if fmt == "csv" else "application/json",
                                           name=f"radar-{date.today()}.{fmt}")
            self.send_json({"error": "页面不存在"}, 404)
        except (ValueError, TypeError, OverflowError, RecursionError) as exc:
            self.send_json({"error": str(exc)[:280]}, 400)
        except sqlite3.Error:
            self.send_json({"error": "本地数据库不可用，请稍后重试"}, 503)

    def do_GET(self):
        self.handle_request(False)

    def do_POST(self):
        self.handle_request(True)


def server(path=store.DB, port=3001):
    http = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    http.db_path = path
    return http


def cli(argv=None):
    parser = argparse.ArgumentParser(description="商机雷达 · 单机版")
    parser.add_argument("--db", type=Path, default=store.DB, help="SQLite 数据库路径")
    cmd = parser.add_subparsers(dest="cmd")
    run = cmd.add_parser("serve", help="启动 Web 服务")
    run.add_argument("--port", type=int, default=int(os.getenv("PORT", "3001")))
    refresh = cmd.add_parser("refresh", help="采集公开来源，可由 cron 调用")
    refresh.add_argument("--source", choices=SOURCE_NAMES, action="append", help="可多选，默认沿用网页配置")
    ingest = cmd.add_parser("import", help="导入 CSV 或 JSON")
    ingest.add_argument("file", type=Path)
    track = cmd.add_parser("track", help="更新跟进信息，金额单位为元")
    track.add_argument("id", type=int)
    for field in store.TRACK:
        track.add_argument("--" + field.replace("_", "-"), dest=field)
    backup = cmd.add_parser("backup", help="为全部数据创建一致的 SQLite 快照")
    backup.add_argument("output", type=Path)
    restore = cmd.add_parser("restore", help="校验并恢复到一个新文件，不覆盖原库")
    restore.add_argument("source", type=Path)
    restore.add_argument("output", type=Path)
    watches_cmd = cmd.add_parser("watches", help="列出订阅编号、匹配和未读数")
    watches_cmd.add_argument("--demo",action="store_true")
    daily = cmd.add_parser("daily", help="生成今日中文 Markdown 日报")
    daily.add_argument("--demo",action="store_true")
    daily.add_argument("--watch",default="",help="订阅编号或 active，默认全库")
    daily.add_argument("--limit",default=10,type=int,help="每节展示条数，1 至 50")
    daily.add_argument("--output",type=Path,help="输出文件，默认显示在终端")
    for name, help_text in [("list", "查看今日排行榜"), ("export", "导出正式库，默认 CSV")]:
        action = cmd.add_parser(name, help=help_text)
        action.add_argument("--demo", action="store_true", help="读取演示库")
        action.add_argument("--watch", default="", help="按启用的订阅筛选，填编号或 active")
        action.add_argument("--unread", action="store_true", help="只看未读的订阅匹配")
        action.add_argument("--min", default=0, type=int)
        action.add_argument("--q", default="", help="搜索正文、来源或备注")
        action.add_argument("--period", choices=["today", "7", "30"])
        action.add_argument("--category", choices=store.CATEGORIES)
        action.add_argument("--view", choices=["all", "active", "fav", "won", "due", "high", "paid"])
        action.add_argument("--sort", choices=["score", "published", "added", "heat", "net", "follow"], default="score")
        if name == "list":
            action.add_argument("--limit", default=20, type=int)
        else:
            action.add_argument("--format", choices=["csv", "json"], default="csv")
            action.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    if args.cmd == "restore":
        store.copy_checked(args.source, args.output, restore=True)
        print(f"已恢复，使用 ./run.sh --db '{args.output}' serve 启动")
        return 0
    if args.cmd == "backup":
        store.copy_checked(args.db, args.output)
        print(f"已备份到 {args.output}")
        return 0
    if args.cmd in ("daily","export") and args.output:
        protected = [Path(str(args.db.resolve())+suffix) for suffix in ("","-wal","-shm","-journal")]
        if any(args.output.resolve() == f or (f.exists() and args.output.exists() and args.output.samefile(f))
               for f in protected):
            raise ValueError("导出文件不能覆盖数据库")
    store.initialize(args.db)
    if args.cmd in (None, "serve"):
        with server(args.db, getattr(args, "port", run.get_default("port"))) as http:
            print(f"商机雷达  http://127.0.0.1:{http.server_port}/", flush=True)
            try:
                http.serve_forever()
            except KeyboardInterrupt:
                pass
    elif args.cmd == "refresh":
        runs = store.refresh_sources(args.db, args.source)
        print(json.dumps(runs, ensure_ascii=False, indent=2))
        return int(any(r["error"] for r in runs))
    else:
        with store.connect(args.db) as db:
            if args.cmd == "daily":
                content = store.brief(db, str(int(args.demo)), args.watch, args.limit)
                if args.output:
                    args.output.write_text(content, encoding="utf-8")
                    print(f"已写入 {args.output}")
                else:
                    print(content, end="")
            elif args.cmd == "watches":
                state = store.query(db, {"demo":str(int(args.demo))})
                if not state["subscriptions"]:
                    print("还没有订阅，请在网页的监控订阅页创建")
                for rule in state["subscriptions"]:
                    print(f"#{rule['id']}  {rule['name']}  {'启用' if rule['enabled'] else '暂停'}"
                          f"  匹配 {rule['count']}  未读 {rule['unread']}")
            elif args.cmd == "import":
                if args.file.stat().st_size > store.MAX_BYTES:
                    raise ValueError("文件过大")
                result = store.insert(db, store.parse(args.file.read_text(encoding="utf-8-sig"), args.file.suffix[1:].lower()))
                print(f"新增 {result['added']}，重复 {result['duplicate']}")
            elif args.cmd == "track":
                store.update(db, args.id, {k: vars(args)[k] for k in store.TRACK if vars(args)[k] is not None})
                print("已保存")
            else:
                items = store.query(db, dict(vars(args), demo=str(int(args.demo))), paginate=False)
                if args.cmd == "list":
                    print(date.today(), "演示库" if args.demo else "正式库", f"共 {len(items)} 条")
                    for rank, item in enumerate(items[:max(0, args.limit)], 1):
                        print(f"{rank:>3}  {item['score']:>3} 分  #{item['id']}  {item['stage']}  {item['title']}  {item['url']}")
                else:
                    args.output.write_text(store.export(items, args.format), encoding="utf-8")
                    print(f"导出 {len(items)} 条到 {args.output}")
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(cli())
    except (ValueError, OSError, sqlite3.Error) as err:
        sys.exit(f"操作失败，{err}")
