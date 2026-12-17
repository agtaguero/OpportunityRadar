# 商机雷达开发指南

## 在本机复现

使用带 SQLite 的 Python 3.10 或更高版本。在仓库根目录打开终端，以下命令在独立数据库中预览演示记录与日报，不触发外部采集。

```bash
export RADAR_DB="$(mktemp -d)/radar.sqlite3"
./run.sh list --demo --limit 3
./run.sh daily --demo --limit 3
./run.sh serve --port 3101
```

打开 [本地服务](http://127.0.0.1:3101)，检查演示库和正式库的切换。请勿将真实客户资料、收入、日报或快照作为测试样本提交。

## 修改与验证

| 修改范围 | 代码与验证重点 |
| --- | --- |
| 新来源或评分 | 在 `signals.py` 检查 `collect`、`score` 和来源定义。用固定样本覆盖格式异常、空列表和单个来源故障 |
| 导入与持久化 | `store.py` 负责建库、去重和收支汇总。验证导入失败时整批回滚，采集刷新保留人工修正和跟进记录 |
| 订阅与日报 | `watches.py` 处理预算、匹配、已读与日报。核对多规则去重、首次入库日期、本机日期边界和隐私字段 |
| 网页与命令行 | `app.py` 提供 HTTP 和 CLI 入口，`web/` 包含本地页面。对照列表、导出和日报各自的筛选范围 |

```bash
python3 -B -m unittest discover -s tests -v
```

可选浏览器回归使用单独的虚拟环境和本机 Chromium。脚本自建临时数据库与随机回环端口。仅在需要更新文档截图时设置 `RADAR_SCREENSHOTS=1`。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install playwright
CHROMIUM=/usr/bin/chromium .venv/bin/python -B tests/browser_smoke.py
```

## 合并与发布

从 `main` 建立短期功能或修复分支，提交拉取请求。[CI](../.github/workflows/ci.yml) 检查 Shell 和 JavaScript 语法，在 Python 3.12 上运行离线测试，再用 `git archive` 构建并校验源码 ZIP。实时来源可用性和浏览器回归需单独验证。

发布前同步根目录 `VERSION`、[更新日志](../CHANGELOG.md)及[路线图](ROADMAP.md)。涉及表结构变化时先在旧库副本上验证[备份与恢复](../README.md#资料纠错回收站和备份)。以 `v` 加版本号作为标签，核对 [Releases](https://github.com/agtaguero/OpportunityRadar/releases) 的源码包和 `SHA256SUMS`，保留已发布的历史标签。
