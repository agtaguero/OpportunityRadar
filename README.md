# 商机雷达

在 Linux 本机汇总公开需求、招标公告、开源项目反馈与行业动态。每天打开榜单，可以核实原文、记录跟进、对比不同来源实际带来的收入和投入。无需注册、密钥或在线模型。

![桌面版演示库](docs/desktop.png)

[查看窄屏布局](docs/mobile.png)

## 直接运行

需要 Python 3.10 或更高版本、标准库 sqlite3，以及支持原生 dialog 的现代浏览器。应用无第三方运行依赖，网页资源在本地。

```bash
cd radar
python3 -c "import sqlite3, sys; print(sys.version, sqlite3.sqlite_version)"
chmod +x run.sh
./run.sh
```

打开 [http://127.0.0.1:3001](http://127.0.0.1:3001)，用 Ctrl+C 停止。若端口被占用，可用 `./run.sh serve --port 3101`。仅监听本机回环地址。首次启动自动创建 `data/radar.sqlite3`。用 `RADAR_DB=/绝对路径/radar.sqlite3` 可以指定数据库，`PYTHON` 可以指定 Python 解释器。

## 第一次使用

1. **先试演示库。** 正式库为空时默认展示 13 条虚构样例。点击标题查看评分与竞争线索，在底部选择“验证中”、填写下次跟进日期和备注，保存后在“跟进清单”查看。点击星标收藏。
2. **建立正式库。** 点“导入”手工录入或上传文件。也可先在“数据来源”中选定来源，在“评分规则”中填写关注词，再点“立即采集”。采集和导入只写入正式库。标题旁的切换按钮可随时查看演示库。两库共用评分和采集配置，记录与金额独立。
3. **查看每日机会。** 榜单根据当前时间、热度与关键词重新计算，全库按总分降序，同分优先展示发布时间较新的机会。要只看当天发布的机会，在“筛选”中选择“今天发布”。筛选还支持来源、类别、阶段、最低分和竞争程度。搜索支持多个空格分隔的词，须全部命中。
4. **复盘结果。** 对每条机会记录累计实收和成本，单位为人民币元。数据库用整数分保存。跟进中包含“验证中”“洽谈中”和已安排日期的“待评估”。到期包含今天。成交率为已成交数除以该库全部记录数。净收益为所有实收减去所有已填成本，含未成交投入。按当前记录汇总，未单独核算税费、工时或现金流。
5. **导出和备份。** 导出覆盖当前筛选结果的所有页，包含备注和金额。CSV 适合表格软件，可能触发公式的文本会加前导单引号。JSON 适合保留原文。完整备份请先停掉 Web 服务和采集任务，再复制整个 data 目录。恢复时可把 `RADAR_DB` 指向备份数据库的工作副本。

## 公开来源与限制

| 来源 | 采集范围 | 初始设置 |
| --- | --- | --- |
| [Hacker News](https://hn.algolia.com/api) | 按社区搜索词获取最新投稿，链接到讨论页 | 启用 |
| [中国政府采购网](https://www.ccgp.gov.cn/cggg/zygg/gkzb/) | 中央预算单位公开招标列表，读取标题、链接及链接中的日期 | 启用 |
| [IT之家](https://www.ithome.com/rss/) | RSS 标题、链接、发布时间和摘要 | 启用 |
| [GitHub Issues](https://docs.github.com/en/rest/search/search#search-issues-and-pull-requests) | 标题匹配、开放中且标记 enhancement 的 Issue | 可选 |

社区搜索词默认为 `automation`，采集时会发给所选社区。关注词、导入数据、跟进和金额保存在本地。两个中文来源按最新列表采集，关键词仅影响本地排序。每个来源一次最多 25 条，无历史全量回补。未提供热度的页面按 0 计算。只在主动采集或调用 refresh 命令时联网，浏览器定时读取本地库。

网络、接口限流或来源改版可能导致某个来源失败。结果和最近采集记录逐项显示，其他成功的来源仍会保存。实际验证时 Hacker News、中国政府采购网和 IT之家各读到 25 条，GitHub 请求超时，重试返回 HTTP 502，已用固定样本测试其解析流程。

社区发帖和新闻可能仅反映话题兴趣。采购资格、截止日期和付费意向均需回到原文验证。自用或对外提供软件时请遵守各站条款，确认采集频率、内容存储和商业再分发权限。此版本适合单用户本地运行，数据库未加密，未配置多租户、登录和公网访问控制。

## 分析规则

五项相加满分 100，70 分起标为高分。详情展示每项得分与匹配依据，代码在 `signals.py`。金额正则与中英文关键词使用文本匹配，否定语气、上下文和同义词可能导致误判。

| 指标 | 计分 |
| --- | --- |
| 付费意愿 | 预算、采购等线索 20 分，含明确货币金额再加 10 分 |
| 需求强度 | 求助或明确需求 10 分，痛点 10 分，经常发生 5 分 |
| 社区热度 | 4 × log₂(1 + 热度)，取整，上限 20 分 |
| 时效 | 不满 3 天 15 分，3–6 天 10 分，7–29 天 5 分，其余 0 分 |
| 关注词 | 至少命中一个得 10 分，最多配置 30 个 |

竞争程度独立显示。若原文提到“多家供应商”等线索，标记为高。提到“找不到现成”等线索，标记为低。仅提及“竞品”等线索，标记为中。无直接线索时显示待核实。可在详情中人工校正。该规则没有查询全市场，也没有估算成交概率。

## 导入格式

使用 UTF-8 CSV 或 JSON 对象数组，每次 1 到 5000 条，最多 5 MB。[下载中文 CSV 空模板](examples/template.csv)。只有标题必填，空发布时间使用导入时间，无时区日期按本机时间处理。

```json
[
  {
    "title": "示例标题，请替换为真实线索",
    "description": "在这里填写痛点和需求",
    "source": "访谈",
    "url": "https://example.org/post/1",
    "category": "公开需求",
    "heat": 2,
    "published": "2025-03-08T09:00:00+08:00"
  }
]
```

| 英文字段 | 中文字段或可选值 |
| --- | --- |
| title, description, source, url | 标题、描述、来源、链接 |
| category | 分类支持公开需求、招标采购、开源社区、行业资讯，留空自动分类 |
| heat, published | 热度为非负整数，发布时间为 ISO 8601 |
| favorite, stage | 收藏填 0 或 1，阶段支持待评估、验证中、洽谈中、已成交、已放弃 |
| note, follow_date | 备注、跟进日期，日期使用 YYYY-MM-DD |
| competition | 竞争程度可填自动、低、中、高、待核实 |
| revenue, cost | 收入、成本为非负金额，最多两位小数 |

链接仅接受 HTTP/HTTPS。去重会忽略协议、片段、尾部斜杠和常见统计参数。无链接时按规范化标题去重。文件导入跳过重复项，自动采集遇到相同链接只更新标题、摘要和热度。校验失败则整批取消。演示数据带有 demo 标记，无法直接混入正式库。

## 命令行与定时采集

```bash
./run.sh --help
./run.sh list --demo
./run.sh refresh
./run.sh refresh --source hn --source tender
./run.sh import /path/to/leads.csv
./run.sh list --min 50 --period 7 --limit 15
./run.sh list --view due
# 把下方 14 换成列表里的记录编号
./run.sh track 14 --stage 验证中 --favorite 1 --note "核实试点报价"
./run.sh export ./ranked.csv
./run.sh export ./leads.json --format json --view fav
```

默认读取正式库，list 和 export 可加 `--demo`。导出会覆盖同名目标文件。refresh 选项包括 hn、github、tender、news，未指定时采用网页配置。任一来源失败，refresh 返回状态 1。

用 `crontab -e` 添加下列任务并替换绝对路径，每天本机 08:00 采集，08:05 导出近 7 天排行榜。不需要保持网页服务运行。

```cron
0 8 * * * cd /opt/radar && ./run.sh refresh >> refresh.log 2>&1
5 8 * * * cd /opt/radar && ./run.sh export daily.csv --period 7
```

## 验证与维护

```bash
python3 -B -m unittest discover -s tests -v
```

14 个离线测试覆盖解析、评分、去重、事务、金额、跟进、筛选、来源故障和 CLI。可选浏览器回归测试需安装 Python Playwright 并提供 Chromium，在项目根执行 `CHROMIUM=/usr/bin/chromium python3 -B tests/browser_smoke.py`，测试使用临时数据库和随机回环端口。

`app.py` 提供 HTTP 与 CLI 入口，`store.py` 负责 SQLite、导入导出和汇总，`signals.py` 负责来源、分类和评分，`web/` 为本地前端。当前查询会在内存中逐条评分，适合个人规模的数据集。
