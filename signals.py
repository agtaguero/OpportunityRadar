"""Public sources and deterministic opportunity scoring, with no external dependencies."""
import html
import json
import math
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode, urljoin, urlsplit
from xml.etree import ElementTree
from urllib.request import Request, urlopen

UTC = timezone.utc
DEFAULT_SETTINGS = {
    "query": "automation",
    "keywords": ["自动化", "报表", "跨境", "排班", "对账", "automation", "workflow", "invoice"],
    "sources": ["hn", "tender", "news"],
}
SOURCE_NAMES = {"hn": "Hacker News", "github": "GitHub Issues"}
PAYMENT = ("预算", "愿付", "付费", "报价", "采购", "公开招标", "求购", "有偿", "付钱", "budget", "willing to pay",
           "would pay", "paying for", "paid solution", "bounty")
NEED = ("希望", "急需", "需要", "寻找", "求推荐", "想找", "能否", "如果有", "求助", "looking for", "i need",
        "we need", "how do you", "is there", "feature request", "please add", "would like")
PAIN = ("手动", "耗时", "花费", "低效", "麻烦", "出错", "遗漏", "重复", "太贵", "痛点", "错漏",
        "manual", "time consuming", "time-consuming", "tedious", "painful", "frustrat", "expensive", "struggle")
RECURRING = ("每天", "每周", "每月", "每日", "每次", "经常", "daily", "weekly", "every day", "every time",
             "every week", "per month", "repeatedly")
RULES = [
    ("付费意愿", 30, "出现预算、采购或愿意付费等用语加 20 分，出现明确货币金额再加 10 分。已填报正数预算直接得 30 分。"),
    ("需求强度", 25, "求助或明确需求加 10 分，描述痛点加 10 分，存在重复场景加 5 分。"),
    ("社区热度", 20, "按 4 × log₂(1 + 热度) 四舍五入，最高 20 分。热度取点赞数与评论数之和。"),
    ("时间新鲜度", 15, "发布不满 3 天得 15 分，3–6 天得 10 分，7–29 天得 5 分，其余 0 分。"),
    ("关注词匹配", 10, "命中至少一个自定义关注词得 10 分，英文忽略大小写。"),
]
MONEY = re.compile(r"(?:[¥$€£]|\b(?:rmb|usd|cny)\s*)\s*\d|\d[\d,.]*\s*(?:万?元|块钱|美元|美金|人民币|usd\b|dollars?\b)", re.I)


def now():
    return datetime.now(UTC).replace(microsecond=0)


def score(item, keywords, at=None):
    """All features and matching evidence are visible in the UI and JSON export."""
    body = unicodedata.normalize("NFKC", item["title"] + " " + item["description"]).casefold()
    age = ((at or now()) - datetime.fromisoformat(item["published"])).days
    heat = item["heat"]
    hits = [[word for word in words if word.casefold() in body]
            for words in (PAYMENT, NEED, PAIN, RECURRING, keywords)]
    pay, need, pain, often, focus = hits
    amount = MONEY.search(body)
    payment = (20 if pay else 0) + (10 if amount else 0)
    if item.get("budget"):
        payment = 30
    urgency = (10 if need else 0) + (10 if pain else 0) + (5 if often else 0)
    details = [
        (payment, "已填报预算" if item.get("budget") else "、".join(pay[:2] + (["含金额"] if amount else [])) or "未发现付费信号"),
        (urgency, "、".join(need[:1] + pain[:1] + often[:1]) or "未命中需求特征"),
        (min(20, round(4 * math.log2(1 + heat))), f"热度 {heat}"),
        (15 if age < 3 else 10 if age < 7 else 5 if age < 30 else 0, f"发布于 {max(0, age)} 天前"),
        (10 if focus else 0, "、".join(focus[:4]) or "未命中关注词"),
    ]
    return {"score": sum(points for points, _ in details), "breakdown": details, "tags": focus,
            "paid": bool(payment),
            "suggestion": ("核实预算、决策人和交付时间，争取一个小额付费试点。" if payment else
                           "询问当前替代方案和投入工时，用一份报价验证付费意愿。" if pain else
                           "访谈 3 位同类用户，确认他们最近一次遇到这个问题的情境。")}


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def clean_html(raw):
    parser = PlainText()
    parser.feed(raw or "")
    parser.close()
    return " ".join(" ".join(parser.parts).split())


def read_bytes(url):
    request = Request(url, headers={"User-Agent": "LocalOpportunityRadar/1.0", "Accept": "*/*"})
    with urlopen(request, timeout=20) as response:
        data = response.read(4_000_001)
    if len(data) > 4_000_000:
        raise ValueError("返回数据过大")
    return data


def read_json(url):
    return json.loads(read_bytes(url))


def fetch(source, query, reader=read_json):
    """Only use fixed public endpoints. Never fetch item URLs or user supplied hosts."""
    if source == "hn":
        url = "https://hn.algolia.com/api/v1/search_by_date?" + urlencode({
            "tags": "story", "query": query, "hitsPerPage": 25,
        })
        items = reader(url)["hits"]
        return [dict(title=html.unescape(x["title"])[:300],
                     url="https://news.ycombinator.com/item?id=" + str(x["objectID"]),
                     description=clean_html(x.get("story_text"))[:4000] or (x.get("url") or "")[:4000],
                     source=SOURCE_NAMES[source], published=x["created_at"],
                     heat=max(0, (x.get("points") or 0) + (x.get("num_comments") or 0)))
                for x in items if x.get("title")]
    if source == "github":
        url = "https://api.github.com/search/issues?" + urlencode({
            "q": query + " is:issue is:open in:title label:enhancement",
            "sort": "created", "order": "desc", "per_page": 25,
        })
        items = reader(url)["items"]
        return [dict(title=x["title"][:300], url=x["html_url"],
                     description=(x.get("body") or "")[:4000],
                     source=SOURCE_NAMES[source], published=x["created_at"],
                     heat=(x.get("comments") or 0) + (x.get("reactions") or {}).get("+1", 0))
                for x in items if x.get("title")]
    raise ValueError("未知数据源")


def examples():
    """Fictional leads. Only visible in the separate demo library."""
    rows = [
        ("跨境电商多平台订单自动对账", "电商社群", "每周花费 6 小时手动核对三个平台的订单和退款，经常出错，找不到现成方案。想找一个自动对账工具，预算 800 元/月。", 19, 3),
        ("连锁咖啡店的智能排班助手", "用户访谈", "8 家门店每周都要手动排班，临时换班很麻烦。现有工具不支持连锁店，希望系统能同步工时和员工偏好，有意付费采购。", 24, 15),
        ("给设计工作室做一款轻量客户反馈工具", "独立开发者社区", "每次都要手动合并客户在不同群聊的修改意见，容易遗漏。已有多家供应商，有团队愿意付费吗？希望直接在画稿上标注。", 27, 30),
        ("自动生成周报和项目进度报表", "企业服务社区", "产品经理每周手动整理四个系统的任务数据，需要一个自动化脚本生成可编辑报表，预算 2000 元。", 7, 105),
        ("小型摄影棚的设备借还管理", "用户访谈", "现在用表格记录，归还时经常出错。需要扫码追踪并提醒，半年预算 600 元。", 6, 150),
        ("批量提取票据信息并对账", "财务社群", "每月上千张票据重复录入耗时，求推荐支持自动化导出的本地工具。", 45, 25),
        ("预约取消后自动通知候补学员", "用户访谈", "每天有临时取消的课程，手动联系候补操作麻烦。希望通过消息自动补位。", 4, 68),
        ("展会获客名片的数字化整理", "企业服务社区", "需要识别名片并导出为表格，预算有限，希望先试用。", 2, 220),
        ("婚礼策划共享筹备清单", "独立开发者社区", "如果有一份可分享给供应商的清单就好了，反复确认太麻烦。", 11, 42),
        ("线下市集摊位地图小程序", "商家交流会", "周末市集希望让访客快速找到喜欢的摊位和优惠活动。", 5, 93),
        ("市档案馆文档数字化平台采购公告", "招标公告", "档案馆公开招标，采购自动化扫描和检索服务，预算 38 万元。需要本地部署与两年维护。", 7, 6),
        ("开源报表项目需要中文发票模板", "开源社区", "希望增加中文模板，现有用户每月需要手动修改格式。", 19, 11),
        ("社区零售门店加快数字化升级", "行业资讯", "调研显示多家供应商计划推出零售自动化产品，关注生鲜门店的损耗管理。", 20, 28),
    ]
    stamp = now()
    for title, source, text, heat, hours in rows:
        yield dict(title=title, source=source, description=text, heat=heat,
                   published=(stamp - timedelta(hours=hours)).isoformat())


def classify(item):
    source = item["source"].lower()
    text = (item["title"] + " " + item["description"]).lower()
    if "招标" in source or any(x in text for x in ("公开招标", "中标公告", "采购公告", "竞争性磋商", "招标公告")):
        return "招标采购"
    if "github" in source or "开源" in source:
        return "开源社区"
    if "资讯" in source or "之家" in source or "新闻" in source:
        return "行业资讯"
    return "公开需求"


def estimate_competition(item):
    """Report only textual clues. Avoid inferring the market from missing data."""
    text = (item["title"] + " " + item["description"]).lower()
    for label, keys in [
        ("高", ["竞品很多", "多家供应商", "红海", "已经有很多", "many alternatives", "crowded market"]),
        ("低", ["找不到现成", "尚无替代", "没有合适", "no alternatives", "no existing solution"]),
        ("中", ["竞品", "替代", "切换", "现有工具", "alternative to", "competitor", "switch from"]),
    ]:
        for key in keys:
            if key in text:
                return label, f"原文包含「{key}」，仅为初步推测"
    return "待核实", "缺少竞争线索，请核查同类产品、报价和供应商数量。"


# Publicly published lists. Read the listing only, never follow individual links.

SOURCE_NAMES.update({"tender": "中国政府采购网", "news": "IT之家"})
TENDER_URL = "https://www.ccgp.gov.cn/cggg/zygg/gkzb/"
RSS_URL = "https://www.ithome.com/rss/"


class Notices(HTMLParser):
    def __init__(self):
        super().__init__()
        self.href = None
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = urljoin(TENDER_URL, dict(attrs).get("href", ""))
            found = re.search(r"/t(\d{8})_\d+\.htm", href)
            if found and urlsplit(href).hostname == "www.ccgp.gov.cn":
                self.href, self.date, self.title = href, found[1], []

    def handle_data(self, data):
        if self.href:
            self.title.append(data)

    def handle_endtag(self, tag):
        if self.href and tag == "a":
            title = " ".join("".join(self.title).split())[:300]
            if title:
                stamp = datetime.strptime(self.date, "%Y%m%d").replace(tzinfo=timezone(timedelta(hours=8)))
                self.rows.append(dict(title=title, published=stamp.isoformat(), url=self.href,
                                      source=SOURCE_NAMES["tender"], category="招标采购",
                                      description="中央单位公告，请阅读原文核实资质和投标截止时间。"))
            self.href = None


def collect(source, query, reader=None):
    if source in ("hn", "github"):
        return fetch(source, query, reader or read_json)
    if source not in ("tender", "news"):
        raise ValueError("未支持该来源")
    url = TENDER_URL if source == "tender" else RSS_URL
    raw = (reader or read_bytes)(url)
    if source == "tender":
        parser = Notices()
        parser.feed(raw.decode("utf-8-sig"))
        rows = parser.rows
    else:
        if b"<!DOCTYPE" in raw.upper():
            raise ValueError("不接受带外部声明的 XML")
        root = ElementTree.fromstring(raw)
        rows = [dict(title=x.findtext("title").strip()[:300], url=x.findtext("link").strip(),
                     description=clean_html(x.findtext("description"))[:450],
                     published=parsedate_to_datetime(x.findtext("pubDate")).isoformat(),
                     source=SOURCE_NAMES[source], category="行业资讯")
                for x in root.findall(".//item")[:25] if x.findtext("title") and x.findtext("link")]
    if not rows:
        raise ValueError("页面结构变化或暂无公告，可稍后重试或使用文件导入")
    return rows[:25]
