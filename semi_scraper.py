import os
import re
import json
import calendar
import hashlib
import argparse
from pathlib import Path
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import feedparser

# ==============================================================================
# 0. 基础配置与 12 个分子赛道定义 (CN 70% + JP/NL/US/KT 精准直连探针 30%)
# ==============================================================================
ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "data"
INTEL_PATH = DATA_DIR / "semi_intel.json"
RETENTION_DAYS = 90
MAX_CLUSTERS = 650

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

SECTORS = [
    {"code": "LITH",   "domain": "A", "name": "光刻与涂胶显影",   "pool": "MIX",  "desc": "浸没式DUV/EUV/ArFi Track/光源物镜"},
    {"code": "ETCH",   "domain": "A", "name": "刻蚀与清洗",       "pool": "IN",   "desc": "ICP/CCP/HARC超高深宽比/单片清洗/电镀"},
    {"code": "DEP",    "domain": "A", "name": "薄膜沉积与键合",   "pool": "IN",   "desc": "PECVD/ALD/LPCVD/PVD/外延/混合键合"},
    {"code": "MET",    "domain": "A", "name": "量检测与测试",     "pool": "IN",   "desc": "明场缺陷检测/套刻/电子束/SoC与存储测试机"},
    {"code": "CMP",    "domain": "A", "name": "CMP抛光与热处理",  "pool": "IN",   "desc": "CMP/减薄/去胶/炉管/氧化扩散/离子注入"},
    {"code": "MFC",    "domain": "B", "name": "流体气体与真空",   "pool": "OUT",  "desc": "MFC质量流量计/超高洁净阀/分子泵/压电陶瓷"},
    {"code": "RF_ESC", "domain": "B", "name": "射频电源与吸盘",   "pool": "MIX",  "desc": "RF射频电源/匹配器/ESC静电吸盘/陶瓷加热器"},
    {"code": "OPT",    "domain": "B", "name": "精密腔体与光学",   "pool": "MIX",  "desc": "氟化钙光学件/硅环石英/特种钢/精密腔体"},
    {"code": "MAT",    "domain": "C", "name": "硅片光刻胶与特气", "pool": "IN",   "desc": "12寸硅片/ArF光刻胶/CMP液垫/特气/靶材"},
    {"code": "FAB",    "domain": "D", "name": "甲方扩产与存储价", "pool": "LEAD", "desc": "SMIC/华虹/长存/长鑫/DRAM-NAND/TSMC WFE"},
    {"code": "AI_FAB", "domain": "D", "name": "AI赋能设备新赛道", "pool": "LEAD", "desc": "数字孪生/Run-to-Run闭环/PdM/AI定义晶圆厂"},
    {"code": "REG",    "domain": "D", "name": "出口管制与反制",   "pool": "GATE", "desc": "S.6088/MATCH/BIS/日荷150天对齐/关税与反制"},
]
SECTOR_CODES = [s["code"] for s in SECTORS]

# 巨潮资讯 S1 一手公告监控标的 (涵盖 159558 核心权重 + 池外卡脖子零件龙头)
CNINFO_WATCHLIST = [
    ("002371", "北方华创", "ETCH",   "IN"),
    ("688012", "中微公司", "ETCH",   "IN"),
    ("688072", "拓荆科技", "DEP",    "IN"),
    ("300604", "长川科技", "MET",    "IN"),
    ("688082", "盛美上海", "ETCH",   "IN"),
    ("688120", "华海清科", "CMP",    "IN"),
    ("688037", "芯源微",   "LITH",   "IN"),
    ("688361", "中科飞测", "MET",    "IN"),
    ("300567", "精测电子", "MET",    "IN"),
    ("688200", "华峰测控", "MET",    "IN"),
    ("688409", "富创精密", "OPT",    "IN"),
    ("301611", "珂玛科技", "RF_ESC", "IN"),
    ("300820", "英杰电气", "RF_ESC", "OUT"),
    ("300260", "新莱应材", "MFC",    "OUT"),
    ("688605", "先锋精科", "OPT",    "OUT"),
    ("688652", "京仪装备", "CMP",    "IN"),
    ("688126", "沪硅产业", "MAT",    "IN"),
    ("688019", "安集科技", "MAT",    "IN"),
    ("300054", "鼎龙股份", "MAT",    "IN"),
    ("300666", "江丰电子", "MAT",    "IN"),
]

# 公告标题保留/剔除词 (只留硬核经营事件，严滤法务配套与名单附件)
ANN_KEEP_WORDS = [
    "扩产", "投资", "收购", "并购", "合同", "订单", "中标", "业绩", "预告", "快报",
    "年报", "季报", "半年报", "验证", "量产", "发布", "定增", "募投", "激励", "回购",
    "增持", "减持", "停牌", "复牌", "重组", "突破", "立项", "产业化", "供应", "框架协议"
]
ANN_DROP_WORDS = [
    "法律意见", "核查意见", "章程", "独立董事", "监事会", "股东大会", "质押", "担保",
    "理财", "现金管理", "专项报告", "持续督导", "提示性", "更正", "延期回复", "辞职", "补选",
    "自查报告", "对象名单", "持股情况", "前十大股东", "说明", "审核规则", "监管指引",
    "合规性", "不存在", "承诺函", "备查文件", "委托书", "摊薄即期回报", "评估报告",
    "自律监管", "持续监管办法", "内幕信息知情人", "管理办法", "实施考核", "草案摘要"
]

# Google News RSS 双轨查询表: (region, lang, default_sector, query)
GNEWS_QUERIES = [
    # ---- 🇨🇳 CN 本土核心 (70%) ----
    ("CN", "zh", "LITH",   "(国产光刻机 OR 浸没式DUV OR 爱晟纳 OR 宇量昇 OR 芯源微 OR 涂胶显影 OR 新凯来) when:14d"),
    ("CN", "zh", "ETCH",   "(北方华创 OR 中微公司 OR 盛美上海) (刻蚀 OR 清洗 OR 订单 OR 合同负债 OR 扩产 OR 财报) when:14d"),
    ("CN", "zh", "DEP",    "(拓荆科技 OR 混合键合 OR 原子层沉积 OR ALD OR PECVD OR 无锡尚积 OR 诺合键维) when:14d"),
    ("CN", "zh", "MET",    "(中科飞测 OR 精测电子 OR 长川科技 OR 华峰测控 OR 明场缺陷检测 OR 套刻) when:14d"),
    ("CN", "zh", "CMP",    "(华海清科 OR 屹唐股份 OR 凯世通 OR 离子注入 OR 京仪装备 OR CMP抛光) when:14d"),
    ("CN", "zh", "MFC",    "(质量流量计 OR MFC OR 高凯技术 OR 华丞电子 OR 邦瓷电子 OR 新莱应材 OR 半导体阀门 OR 分子泵) when:14d"),
    ("CN", "zh", "RF_ESC", "(英杰电气 OR 射频电源 OR 静电吸盘 OR ESC OR 珂玛科技 OR 先锋精科) 半导体 when:14d"),
    ("CN", "zh", "OPT",    "(富创精密 OR 茂莱光学 OR 福晶科技 OR 氟化钙 OR 半导体精密腔体) when:14d"),
    ("CN", "zh", "MAT",    "(西安奕材 OR 沪硅产业 OR 安集科技 OR 鼎龙股份 OR 南大光电 OR 彤程新材 OR 12英寸硅片 OR 光刻胶) when:14d"),
    ("CN", "zh", "FAB",    "(中芯国际 OR 华虹 OR 长江存储 OR 长鑫科技 OR 长鑫存储) (产能 OR 利用率 OR 扩产 OR HBM OR 国产设备 OR IPO) when:14d"),
    ("CN", "zh", "AI_FAB", "(半导体设备 OR 晶圆厂) (数字孪生 OR AI自适应 OR 预测性维护 OR 智能诊断 OR AI定义晶圆厂) when:30d"),
    ("CN", "zh", "REG",    "(半导体 OR 芯片) (商务部 OR 工信部 OR 关税 OR 出口管制 OR 稀土反制 OR 贸易壁垒 OR S.6088 OR MATCH法案) when:14d"),

    # ---- 🇯🇵 JP 日本咽喉探针 ----
    ("JP", "en", "MFC",    '(HORIBA OR Fujikin OR Ulvac) semiconductor (MFC OR "lead time" OR valve OR shortage OR capacity) when:30d'),
    ("JP", "en", "MAT",    '("Tokyo Ohka" OR JSR OR "Shin-Etsu" OR SUMCO OR Disco) semiconductor (photoresist OR wafer OR export OR price OR expansion) when:30d'),
    ("JP", "en", "LITH",   '("Tokyo Electron" OR Nikon OR Canon) (China OR DUV OR immersion OR "export control" OR earnings) when:30d'),

    # ---- 🇳🇱 NL/EU 光刻与盟友闸门 ----
    ("NL", "en", "LITH",   '(ASML OR "Carl Zeiss") (China OR DUV OR EUV OR "MATCH Act" OR maintenance OR shipment OR capacity OR earnings) when:21d'),
    ("NL", "en", "REG",    '(Netherlands OR Dutch OR "Rob Jetten" OR EU) (ASML OR "MATCH Act" OR "S.6088" OR "export control") when:21d'),

    # ---- 🇺🇸 US 法定闸门 / 巨头WFE / AI晶圆厂 (严屏蔽云债八卦) ----
    ("US", "en", "REG",    '("MATCH Act" OR "S.6088" OR "Export Controls Modernization" OR "AI OVERWATCH" OR "BIS") semiconductor when:14d'),
    ("US", "en", "FAB",    '("Applied Materials" OR "Lam Research" OR KLA OR SEMI) (WFE OR China OR earnings OR guidance OR forecast OR "export control") when:21d'),
    ("US", "en", "AI_FAB", '("AI-defined fab" OR "Semiverse" OR "Fabtex" OR "Mistral" ASML OR "predictive maintenance" fab OR "run-to-run" semiconductor) when:30d'),

    # ---- 🇰🇷🇹🇼 KT 韩台存储与代工周期锚 ----
    ("KT", "en", "FAB",    '("TSMC" OR "SK Hynix" OR "Samsung" memory) (Capex OR WFE OR HBM OR DRAM OR NAND price OR "lead time") when:21d'),
]

# 噪音黑名单 (坚决剔除泛AI融资八卦、股价播报与无关地域建厂新闻)
NOISE_PATTERNS = [
    r"涨停", r"跌停", r"早盘", r"午盘", r"尾盘", r"收评", r"盘前", r"盘中", r"收盘",
    r"主力资金", r"龙虎榜", r"概念股", r"龙头股", r"ETF份额", r"北向资金", r"融资余额",
    r"荐股", r"股评", r"复盘", r"异动拉升", r"资金净流入", r"资金净流出",
    r"\bOracle\b", r"\bNscale\b", r"\bCoreWeave\b", r"\bAnthropic\b", r"\bOpenAI\b",
    r"\bCDS spread\b", r"\bprivate credit\b", r"\bbond sale\b", r"\bElon Musk\b",
    r"\bshares jump\b", r"\bshares fall\b", r"\bstock rally\b", r"\bstock drops\b",
    r"\bprice target\b", r"\bbuy rating\b", r"\bsell rating\b", r"\bshort squeeze\b",
    r"\bIndia fab\b", r"\bSaudi\b", r"\bMagdeburg\b", r"\bIntel Germany\b",
]
NOISE_RE = re.compile("|".join(NOISE_PATTERNS), re.IGNORECASE)

# 信源分级 (S1 一手官方/公告 > S2 权威财经媒体 > S3 线索源)
S1_SOURCES = [
    "巨潮资讯", "federal register", "congress.gov", "gov.cn", "商务部", "工信部", "统计局",
    "国务院", "semi.org", "asml", "applied materials", "lam research", "kla corporation",
    "tsmc", "samsung newsroom", "sk hynix"
]
S2_SOURCES = [
    "reuters", "bloomberg", "financial times", "wall street journal", "wsj", "nikkei",
    "the information", "trendforce", "digitimes", "ee times", "semiconductor engineering",
    "tom's hardware", "cnbc", "barron's", "dw.com", "deutsche welle",
    "财联社", "界面", "证券时报", "第一财经", "上海证券报", "中国证券报",
    "21世纪经济报道", "每日经济新闻", "科创板日报", "新华社", "澎湃", "央视",
    "集微网", "爱集微", "半导体行业观察", "电子发烧友", "与非网",
    "东方财富", "新浪财经", "同花顺", "格隆汇"
]

# 极性与分子赛道二次重判词典 (移除“上市”防误撞“上市公司”)
BULL_WORDS = [
    "扩产", "投建", "投资建设", "产业化项目", "开工", "通线", "满产", "上修", "订满", "大单",
    "中标", "新高", "突破", "验证通过", "量产", "交付", "并购", "收购", "暴增", "涨价",
    "紧缺", "提价", "扭亏", "翻倍", "科创板上市", "正式上市", "登陆科创板", "募资", "自主",
    "国产化", "重复订单", "适配", "售罄", "增持", "回购", "100%国产", "缩短", "提升",
    "AI-defined", "expansion", "record", "sold out", "price hike", "shortage",
    "breakthrough", "qualification", "raise guidance", "beat", "capacity increase",
    "boost capacity", "oppose match", "withdraw", "pocket veto"
]
BEAR_WORDS = [
    "断供", "卡脖子", "交期拉长", "100周", "延期", "放缓", "下滑", "下修", "砍单",
    "亏损", "减持", "停滞", "违约", "制裁", "受阻", "受限", "取消", "滞胀", "暴跌",
    "禁止", "封锁", "缺货承压", "毛利率下降", "disruption", "delay", "bottleneck",
    "cut capex", "cancel", "decline", "drop", "miss", "restrict", "ban", "sanction",
    "lead time", "tight supply", "unintended consequences", "slump", "downgrade", "headwind"
]

# 细化分类规则
SECTOR_RULES = {
    "AI_FAB": ["数字孪生", "自适应控制", "预测性维护", "智能诊断", "ai定义晶圆厂", "semiverse", "fabtex", "mistral", "ai-defined fab", "run-to-run", "pdm", "智能参数"],
    "MFC":    ["mfc", "质量流量", "horiba", "堀场", "高凯", "华丞", "邦瓷", "压电陶瓷", "分子泵", "超洁净阀", "阀门", "fujikin", "ulvac", "新莱应材"],
    "RF_ESC": ["射频电源", "rf power", "匹配器", "静电吸盘", "静电卡盘", "esc", "英杰电气", "珂玛", "陶瓷加热器", "mks", "advanced energy"],
    "OPT":    ["氟化钙", "caf2", "精密腔体", "富创精密", "茂莱光学", "福晶", "zeiss", "蔡司", "石英件", "硅环", "先锋精科"],
    "LITH":   ["光刻", "duv", "euv", "arfi", "asml", "爱晟纳", "宇量昇", "smee", "上海微电子", "涂胶显影", "芯源微", "套刻精度", "双工件台", "tokyo electron", "nikon"],
    "ETCH":   ["刻蚀", "harc", "清洗", "电镀", "中微公司", "盛美上海", "lam research", "泛林", "北方华创"],
    "DEP":    ["薄膜", "pecvd", "ald", "lpcvd", "pvd", "外延", "混合键合", "hybrid bonding", "拓荆", "无锡尚积", "诺合键维", "applied materials"],
    "MET":    ["量检测", "缺陷检测", "明场", "套刻", "电子束", "测试机", "中科飞测", "精测电子", "长川科技", "华峰测控", "kla", "advantest"],
    "CMP":    ["cmp", "抛光", "减薄", "去胶", "炉管", "离子注入", "华海清科", "屹唐", "凯世通", "京仪装备"],
    "MAT":    ["硅片", "西安奕材", "沪硅", "光刻胶", "photoresist", "特气", "靶材", "江丰", "安集", "鼎龙", "南大光电", "彤程", "jsr", "shin-etsu", "sumco", "tokyo ohka"],
    "REG":    ["s.6088", "match act", "match法案", "export controls", "ai overwatch", "chip security", "rasa", "blade act", "出口管制", "口袋否决", "pocket veto", "bis", "301关税", "贸易壁垒", "150天", "稀土反制", "rob jetten", "耶滕"],
    "FAB":    ["中芯国际", "smic", "华虹", "长江存储", "长鑫", "dram", "nand", "hbm", "tsmc", "台积电", "sk hynix", "海力士", "samsung", "三星", "wfe", "capex", "资本开支", "晶圆厂", "产能利用率", "存储涨价"],
}

# ==============================================================================
# 1. 工具函数
# ==============================================================================
def now_utc_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def clean_html(s):
    s = re.sub(r"<[^>]+>", "", s or "")
    s = re.sub(r"\s+", " ", s).strip()
    return s

def strip_trailing_source(title):
    # 仅剥离形如 "标题 - DW.com" 的尾缀 (连字符前至少有一个空格，避免误伤英文连字符词或年份区间)
    return re.sub(r"\s+[-–—]\s*[A-Za-z0-9._\u4e00-\u9fff]+(?:\.com|\.cn|\.org|\.net)?$", "", title or "").strip()

def normalize_title(t):
    t = strip_trailing_source(t).lower()
    t = re.sub(r"\s*[-–—|｜]\s*[^-–—|｜]{2,25}$", "", t)
    t = re.sub(r"[^\w\u4e00-\u9fff]+", "", t)
    return t

def title_ngrams(t):
    nt = normalize_title(t)
    if len(nt) < 4:
        return {nt} if nt else set()
    return {nt[i:i+2] for i in range(len(nt) - 1)}

def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / max(len(a | b), 1)

def classify_source_tier(source_name, url=""):
    s_name = (source_name or "").lower()
    url_low = (url or "").lower()
    # 关键修复：Google News 的跳转链接是 Base64 随机字符串，严禁拿它匹配 S1 短词
    check_str = s_name if ("news.google.com" in url_low) else f"{s_name} {url_low}"
    if any(k in check_str for k in S1_SOURCES):
        return "S1"
    if any(k in check_str for k in S2_SOURCES):
        return "S2"
    return "S3"

def refine_sector(title, default_sector):
    low = title.lower()
    best_sec, best_hits = default_sector, 0
    priority_order = ["AI_FAB", "MFC", "RF_ESC", "OPT", "REG", "LITH", "DEP", "MET", "CMP", "ETCH", "MAT", "FAB"]
    for sec in priority_order:
        hits = sum(1 for kw in SECTOR_RULES[sec] if kw in low)
        if hits > best_hits:
            best_hits = hits
            best_sec = sec
    return best_sec

def score_polarity(title, sector):
    low = title.lower()
    bull = sum(1 for w in BULL_WORDS if w in low)
    bear = sum(1 for w in BEAR_WORDS if w in low)
    raw = (bull - bear) * 3

    if sector == "REG":
        if any(k in low for k in ["euv解禁", "放开euv", "松绑维保", "lift ban", "ease restriction", "allow euv"]):
            raw = -8
        elif any(k in low for k in ["match", "s.6088", "export control", "出口管制"]):
            if any(k in low for k in ["pocket veto", "口袋否决", "不签", "oppose", "反对", "withdraw", "撤回", "reject", "否决"]):
                raw = -2
            elif any(k in low for k in ["pass", "通过", "sign", "签署", "150天", "维保"]):
                raw = -4 if "断供" in low else -1
    return max(-10, min(10, raw))

def detect_flags(title):
    low = title.lower()
    flags = []
    if any(k in low for k in ["euv解禁", "放开euv", "lift euv", "0.33 na", "松绑维保", "allow euv"]):
        flags.append("EUV_UNBAN")
    if any(k in low for k in ["20台", "50台", "1.5nm", "爱晟纳", "宇量昇", "smee", "国产duv", "浸没式duv"]):
        flags.append("DUV_PROG")
    if any(k in low for k in ["100周", "断供", "horiba", "交期拉长", "物料供应紧张", "shortage", "lead time"]):
        flags.append("PARTS_TIGHT")
    if any(k in low for k in ["砍单", "capex下修", "资本开支下调", "合同负债下滑", "cut capex", "order cancel"]):
        flags.append("FALSIFY")
    if any(k in low for k in ["数字孪生", "自适应控制", "预测性维护", "ai-defined", "semiverse", "fabtex", "run-to-run"]):
        flags.append("AI_FAB")
    return flags

def make_id(title, url):
    key = normalize_title(title)[:60] or url
    return hashlib.md5(key.encode("utf-8", errors="ignore")).hexdigest()[:12]

def is_noise(title):
    if not title or len(title) < 6:
        return True
    if NOISE_RE.search(title):
        return True
    low = title.lower()
    if "nvidia" in low and not any(k in low for k in ["amat", "applied materials", "kla", "lam", "ai-defined", "digital twin", "s.6088", "export", "bis", "chip security", "track"]):
        return True
    return False

# ==============================================================================
# 2. 三大采集器：Google News RSS / Federal Register / 巨潮公告 S1
# ==============================================================================
def fetch_gnews_one(region, lang, default_sector, query):
    out = []
    params = {"q": query}
    if lang == "zh":
        params.update({"hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans"})
    else:
        params.update({"hl": "en-US", "gl": "US", "ceid": "US:en"})
    url = "https://news.google.com/rss/search?" + urlencode(params)
    try:
        r = requests.get(url, headers=HEADERS, timeout=8.5)
        if r.status_code != 200:
            return out, f"ERR({r.status_code})"
        feed = feedparser.parse(r.content)
        for e in feed.entries[:18]:
            raw_title = clean_html(getattr(e, "title", ""))
            src_name = ""
            if hasattr(e, "source") and isinstance(e.source, dict):
                src_name = clean_html(e.source.get("title", ""))
            # 先提取 src_name，再剥离标题尾缀 " - DW.com"
            if not src_name and " - " in raw_title:
                raw_title, src_name = raw_title.rsplit(" - ", 1)
                raw_title, src_name = raw_title.strip(), src_name.strip()
            raw_title = strip_trailing_source(raw_title)

            if is_noise(raw_title):
                continue
            link = getattr(e, "link", "")
            ts = datetime.now(timezone.utc)
            if getattr(e, "published_parsed", None):
                ts = datetime.fromtimestamp(calendar.timegm(e.published_parsed), tz=timezone.utc)
            sector = refine_sector(raw_title, default_sector)
            tier = classify_source_tier(src_name, link)
            out.append({
                "id": make_id(raw_title, link),
                "title": raw_title,
                "url": link,
                "source": src_name or "GoogleNews",
                "tier": tier,
                "region": region,
                "sector": sector,
                "pub_at": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "score": score_polarity(raw_title, sector),
                "flags": detect_flags(raw_title),
                "kind": "NEWS",
                "ai_summary": "",
            })
        return out, "OK"
    except Exception as ex:
        return out, f"FAIL({type(ex).__name__})"

def fetch_federal_register():
    out = []
    try:
        r = requests.get(
            "https://www.federalregister.gov/api/v1/documents.json",
            params={"conditions[term]": "semiconductor export control", "order": "newest", "per_page": 10},
            headers=HEADERS, timeout=8
        )
        if r.status_code != 200:
            return out, f"ERR({r.status_code})"
        results = (r.json() or {}).get("results") or []
        for d in results:
            title = clean_html(d.get("title", ""))
            if not title:
                continue
            pdate = d.get("publication_date", "")
            ts = datetime.strptime(pdate, "%Y-%m-%d").replace(tzinfo=timezone.utc) if pdate else datetime.now(timezone.utc)
            if (datetime.now(timezone.utc) - ts).days > 45:
                continue
            link = d.get("html_url", "")
            out.append({
                "id": make_id(title, link),
                "title": f"[BIS/联邦公报] {title}",
                "url": link,
                "source": "Federal Register",
                "tier": "S1",
                "region": "US",
                "sector": "REG",
                "pub_at": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "score": score_polarity(title, "REG"),
                "flags": detect_flags(title),
                "kind": "OFFICIAL",
                "ai_summary": "",
            })
        return out, "OK"
    except Exception as ex:
        return out, f"FAIL({type(ex).__name__})"

def fetch_cninfo_announcements(days_back=21):
    out = []
    try:
        r_map = requests.get(
            "http://www.cninfo.com.cn/new/data/szse_stock.json",
            headers={"User-Agent": HEADERS["User-Agent"], "Referer": "http://www.cninfo.com.cn/"},
            timeout=6
        )
        if r_map.status_code != 200:
            return out, f"MAP_ERR({r_map.status_code})"
        stock_list = (r_map.json() or {}).get("stockList") or []
        org_map = {x["code"]: x["orgId"] for x in stock_list if "code" in x and "orgId" in x}
    except Exception as ex:
        return out, f"MAP_FAIL({type(ex).__name__})"

    end_d = datetime.now(timezone.utc) + timedelta(hours=8)
    start_d = end_d - timedelta(days=days_back)
    se_date = f"{start_d.strftime('%Y-%m-%d')}~{end_d.strftime('%Y-%m-%d')}"

    def _one_stock(code, name, default_sec, pool_tag):
        org_id = org_map.get(code)
        if not org_id:
            return []
        col = "sse" if code.startswith(("6", "9")) else "szse"
        payload = {
            "stock": f"{code},{org_id}",
            "tabName": "fulltext",
            "pageSize": 10,
            "pageNum": 1,
            "column": col,
            "seDate": se_date,
            "isHLtitle": "true",
        }
        try:
            rr = requests.post(
                "http://www.cninfo.com.cn/new/hisAnnouncement/query",
                data=payload,
                headers={"User-Agent": HEADERS["User-Agent"], "Referer": "http://www.cninfo.com.cn/"},
                timeout=6
            )
            if rr.status_code != 200:
                return []
            anns = (rr.json() or {}).get("announcements") or []
            items = []
            for a in anns:
                raw_t = clean_html(a.get("announcementTitle", ""))
                if not raw_t:
                    continue
                if any(dw in raw_t for dw in ANN_DROP_WORDS):
                    continue
                if not any(kw in raw_t for kw in ANN_KEEP_WORDS):
                    continue
                ts_ms = a.get("announcementTime")
                ts = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc) if ts_ms else datetime.now(timezone.utc)
                adj = a.get("adjunctUrl", "")
                link = f"http://static.cninfo.com.cn/{adj}" if adj else "http://www.cninfo.com.cn/"
                full_t = f"[{name}·{'池内' if pool_tag == 'IN' else '池外'}] {raw_t}"
                sec = refine_sector(raw_t, default_sec)
                items.append({
                    "id": make_id(full_t, link),
                    "title": full_t,
                    "url": link,
                    "source": "巨潮资讯",
                    "tier": "S1",
                    "region": "CN",
                    "sector": sec,
                    "pub_at": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "score": score_polarity(raw_t, sec),
                    "flags": detect_flags(raw_t),
                    "kind": "FILING",
                    "ai_summary": "",
                })
            return items
        except Exception:
            return []

    ok_cnt = 0
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = [ex.submit(_one_stock, *row) for row in CNINFO_WATCHLIST]
        for fut in as_completed(futs):
            try:
                res = fut.result(timeout=8)
                out.extend(res)
                ok_cnt += 1
            except Exception:
                pass
    return out, f"OK({ok_cnt}/{len(CNINFO_WATCHLIST)})"

# ==============================================================================
# 3. 聚类去重 + 规则重洗 + 战略警报计算
# ==============================================================================
TIER_RANK = {"S1": 3, "S2": 2, "S3": 1}

def sanitize_item(x):
    """用最新规则重洗单条历史或新条目，彻底消除旧缓存脏数据与错标等级。"""
    item = dict(x)
    title_x = item.get("title", "")
    kind_x = item.get("kind", "NEWS")

    if kind_x == "FILING":
        if any(dw in title_x for dw in ANN_DROP_WORDS):
            return None
        body_x = re.sub(r"^\[[^\]]+\]\s*", "", title_x)
        if not any(kw in body_x for kw in ANN_KEEP_WORDS):
            return None
        item["tier"] = "S1"
        sec_x = refine_sector(body_x, item.get("sector", "ETCH"))
        item["sector"] = sec_x
        item["score"] = score_polarity(body_x, sec_x)
        item["flags"] = detect_flags(body_x)
    else:
        title_x = strip_trailing_source(title_x)
        if is_noise(title_x):
            return None
        item["title"] = title_x
        if kind_x != "OFFICIAL":
            item["tier"] = classify_source_tier(item.get("source", ""), item.get("url", ""))
        sec_x = refine_sector(title_x, item.get("sector", "FAB"))
        item["sector"] = sec_x
        item["score"] = score_polarity(title_x, sec_x)
        item["flags"] = detect_flags(title_x)

    return item

def cluster_items(items):
    items_sorted = sorted(
        items,
        key=lambda x: (TIER_RANK.get(x["tier"], 1), x["pub_at"]),
        reverse=True
    )
    clusters = []
    cluster_grams = []
    for it in items_sorted:
        grams = title_ngrams(it["title"])
        it_dt = datetime.strptime(it["pub_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        matched_idx = -1
        for i, cl in enumerate(clusters):
            if cl["region"] != it["region"]:
                continue
            cl_dt = datetime.strptime(cl["pub_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            if abs((cl_dt - it_dt).days) > 4:
                continue
            if jaccard(grams, cluster_grams[i]) >= 0.48:
                matched_idx = i
                break
        if matched_idx >= 0:
            cl = clusters[matched_idx]
            if it["source"] not in cl["sources"]:
                cl["sources"].append(it["source"])
                cl["source_count"] = len(cl["sources"])
            if it["pub_at"] > cl["pub_at"]:
                cl["pub_at"] = it["pub_at"]
            for fl in it.get("flags", []):
                if fl not in cl["flags"]:
                    cl["flags"].append(fl)
            if not cl.get("ai_summary") and it.get("ai_summary"):
                cl["ai_summary"] = it["ai_summary"]
        else:
            new_cl = dict(it)
            new_cl["sources"] = it.get("sources") or [it["source"]]
            new_cl["source_count"] = len(new_cl["sources"])
            clusters.append(new_cl)
            cluster_grams.append(grams)

    clusters.sort(key=lambda x: (x["pub_at"], TIER_RANK.get(x["tier"], 1), x["source_count"]), reverse=True)
    return clusters

def compute_analytics(clusters, days_window=7):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days_window)
    recent = [
        c for c in clusters
        if datetime.strptime(c["pub_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) >= cutoff
    ]
    recent_s12 = [c for c in recent if c["tier"] in ("S1", "S2")]

    sector_stats = {}
    for s in SECTORS:
        sc = s["code"]
        sc_items = [c for c in recent_s12 if c["sector"] == sc]
        cn_cnt = sum(1 for c in sc_items if c["region"] == "CN")
        ext_cnt = len(sc_items) - cn_cnt
        avg_score = round(sum(c["score"] for c in sc_items) / len(sc_items), 1) if sc_items else 0.0
        sum_score = sum(c["score"] for c in sc_items)
        if not sc_items:
            lamp = "N"
        elif any(f in ("EUV_UNBAN", "FALSIFY") for c in sc_items for f in c.get("flags", [])) or sum_score <= -6:
            lamp = "R"
        elif sum_score >= 4:
            lamp = "G"
        else:
            lamp = "Y"
        top_head = sc_items[0]["title"] if sc_items else "近期无 S1/S2 硬事件"
        sector_stats[sc] = {
            "count": len(sc_items), "cn": cn_cnt, "ext": ext_cnt,
            "avg_score": avg_score, "sum_score": sum_score, "lamp": lamp, "top": top_head
        }

    def _count_flag(flag_name):
        return sum(1 for c in recent_s12 if flag_name in c.get("flags", []))

    parts_tight_n = _count_flag("PARTS_TIGHT")
    duv_n = _count_flag("DUV_PROG")
    euv_unban_n = _count_flag("EUV_UNBAN")
    falsify_n = _count_flag("FALSIFY")
    ai_fab_n = sum(1 for c in recent_s12 if c["sector"] == "AI_FAB" or "AI_FAB" in c.get("flags", []))
    reg_n = sum(1 for c in recent_s12 if c["sector"] == "REG")

    alerts = {
        "PARTS":   {"lamp": "R" if parts_tight_n >= 2 else ("Y" if parts_tight_n == 1 else "G"), "count": parts_tight_n, "label": "零部件交期卡点"},
        "DUV_EUV": {"lamp": "R" if euv_unban_n >= 1 else ("Y" if duv_n >= 1 else "N"), "count": duv_n + euv_unban_n, "label": "DUV突破/EUV解禁"},
        "REG":     {"lamp": "R" if reg_n >= 4 else ("Y" if reg_n >= 1 else "G"), "count": reg_n, "label": "法规/关税/反制"},
        "FALSIFY": {"lamp": "R" if falsify_n >= 1 else "G", "count": falsify_n, "label": "扩产砍单证伪"},
        "AI_FAB":  {"lamp": "G" if ai_fab_n >= 2 else ("Y" if ai_fab_n == 1 else "N"), "count": ai_fab_n, "label": "AI定义晶圆厂"},
    }
    return sector_stats, alerts

# ==============================================================================
# 4. 可选 AI 一句话穿透摘要 (Gemini / DeepSeek 双通道，无Key自动跳过)
# ==============================================================================
def _call_gemini(prompt, api_key, model="gemini-2.5-flash"):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 900}
    }
    r = requests.post(url, json=payload, timeout=20)
    if r.status_code != 200:
        return ""
    cands = (r.json() or {}).get("candidates") or []
    parts = (((cands[0].get("content") or {}).get("parts")) or []) if cands else []
    return (parts[0].get("text") or "").strip() if parts else ""

def _call_deepseek(prompt, api_key, model="deepseek-chat"):
    url = "https://api.deepseek.com/chat/completions"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2, "max_tokens": 900
    }
    r = requests.post(url, json=payload, headers={"Authorization": f"Bearer {api_key}"}, timeout=20)
    if r.status_code != 200:
        return ""
    choices = (r.json() or {}).get("choices") or []
    return (((choices[0].get("message") or {}).get("content")) or "").strip() if choices else ""

def enrich_ai_summaries(clusters, max_items=18, gemini_key=None, deepseek_key=None):
    gemini_key = gemini_key or os.environ.get("GEMINI_API_KEY", "").strip()
    deepseek_key = deepseek_key or os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not gemini_key and not deepseek_key:
        return clusters, "SKIP(NO_KEY)"

    targets = [c for c in clusters if c["tier"] in ("S1", "S2") and not c.get("ai_summary")][:max_items]
    if not targets:
        return clusters, "SKIP(ALL_CACHED)"

    numbered = "\n".join([f"{i+1}. [{c['region']}][{c['sector']}] {c['title']}" for i, c in enumerate(targets)])
    prompt = (
        "你是客观冷静的半导体设备行业研究员。请用中文为以下每条新闻写【唯一一句≤38字】的影响穿透摘要"
        "（必须指明影响159558半导体设备指数的哪类环节、是利好/中性/利空，绝不说废话）。\n"
        "严格按 JSON 数组返回，形如 [{\"idx\":1,\"sum\":\"...\"}]，不要输出 Markdown 代码块：\n"
        + numbered
    )
    raw = ""
    used = ""
    if gemini_key:
        raw = _call_gemini(prompt, gemini_key, os.environ.get("GEMINI_MODEL", "gemini-2.5-flash"))
        used = "Gemini"
    if not raw and deepseek_key:
        raw = _call_deepseek(prompt, deepseek_key, os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"))
        used = "DeepSeek"
    if not raw:
        return clusters, "FAIL(API)"

    try:
        m = re.search(r"\[.*\]", raw, re.S)
        arr = json.loads(m.group(0) if m else raw)
        cnt = 0
        for row in arr:
            idx = int(row.get("idx", 0)) - 1
            txt = str(row.get("sum", "")).strip()
            if 0 <= idx < len(targets) and txt:
                targets[idx]["ai_summary"] = txt
                cnt += 1
        return clusters, f"OK({used}:{cnt})"
    except Exception:
        return clusters, "FAIL(PARSE)"

# ==============================================================================
# 5. 主流程 (可供 CLI / GitHub Actions / Streamlit 按钮直接调用)
# ==============================================================================
def run_pipeline(use_ai=False, gemini_key=None, deepseek_key=None, save_file=True):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    existing = []
    if INTEL_PATH.exists():
        try:
            old_data = json.loads(INTEL_PATH.read_text(encoding="utf-8"))
            existing = old_data.get("items") or []
        except Exception:
            existing = []

    raw_new = []
    sources_status = {}

    with ThreadPoolExecutor(max_workers=6) as ex:
        g_futs = {ex.submit(fetch_gnews_one, *q): f"GN:{q[0]}-{q[2]}" for q in GNEWS_QUERIES}
        fr_fut = ex.submit(fetch_federal_register)
        cn_fut = ex.submit(fetch_cninfo_announcements, 21)

        for fut, tag in list(g_futs.items()):
            try:
                items, st_s = fut.result(timeout=14)
                raw_new.extend(items)
                sources_status[tag] = f"{st_s}({len(items)})"
            except Exception:
                sources_status[tag] = "TIMEOUT"

        for fut, tag in [(fr_fut, "FED_REG(S1)"), (cn_fut, "CNINFO(S1)")]:
            try:
                items, st_s = fut.result(timeout=28)
                raw_new.extend(items)
                sources_status[tag] = f"{st_s}({len(items)})"
            except Exception:
                sources_status[tag] = "TIMEOUT"

    # 合并旧历史与新数据，统一用最新规则重洗重算并剔除超 90 天旧条目
    cutoff_90 = datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)
    merged = []
    for x in existing + raw_new:
        try:
            dt = datetime.strptime(x["pub_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            if dt < cutoff_90:
                continue
        except Exception:
            continue
        cleaned = sanitize_item(x)
        if cleaned is not None:
            merged.append(cleaned)

    clusters = cluster_items(merged)[:MAX_CLUSTERS]

    ai_status = "OFF"
    if use_ai:
        clusters, ai_status = enrich_ai_summaries(clusters, max_items=18, gemini_key=gemini_key, deepseek_key=deepseek_key)

    sector_stats_7d, alerts_7d = compute_analytics(clusters, days_window=7)
    cn_cnt = sum(1 for c in clusters if c["region"] == "CN")
    cn_ratio = round(cn_cnt / max(len(clusters), 1) * 100.0, 1)

    payload = {
        "updated_at": now_utc_iso(),
        "meta": {
            "raw_fetched": len(raw_new),
            "total_clusters": len(clusters),
            "cn_ratio_pct": cn_ratio,
            "ai_status": ai_status,
            "sources_status": sources_status,
        },
        "alerts_7d": alerts_7d,
        "sector_stats_7d": sector_stats_7d,
        "items": clusters,
    }

    if save_file:
        INTEL_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--use-ai", action="store_true", help="Enable optional Gemini/DeepSeek 1-sentence summary")
    args = parser.parse_args()
    env_ai = os.environ.get("ENABLE_AI_SUMMARY", "").lower() in ("1", "true", "yes")
    res = run_pipeline(use_ai=(args.use_ai or env_ai), save_file=True)
    print(f"[SEMI-RADAR v1.1] Done: raw={res['meta']['raw_fetched']}, clusters={res['meta']['total_clusters']}, CN={res['meta']['cn_ratio_pct']}%, AI={res['meta']['ai_status']}")
