#!/usr/bin/env python3
"""Local server and CLI entry point for 商机雷达."""
import argparse
import json
import os
import sqlite3
import sys
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import store
from signals import SOURCE_NAMES

WEB = Path(__file__).resolve().parent / "web"
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"), "/logo.svg": ("logo.svg", "image/svg+xml"),
          "/template.csv": ("../examples/template.csv", "text/csv")}
refresh_lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    server_version = "Radar/1"
    sys_version = ""

    def log_message(self, fmt, *args):
        # Search strings and local notes should not appear in access logs.
        pass

    def send_bytes(self, raw, mime, code=200, name=None):
        self.send_response(code)
        for key, value in [
            ("Content-Type", mime + "; charset=utf-8"), ("Content-Length", str(len(raw))),
            ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
            ("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"),
            ("Cache-Control", "no-store"),
        ]:
            self.send_header(key, value)
        if name:
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.end_headers()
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
                    if url == "/api/track":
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
    for name, help_text in [("list", "查看今日排行榜"), ("export", "导出正式库，默认 CSV")]:
        action = cmd.add_parser(name, help=help_text)
        action.add_argument("--demo", action="store_true", help="读取演示库")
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
            if args.cmd == "import":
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
