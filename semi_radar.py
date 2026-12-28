import os
import json
from pathlib import Path
from datetime import datetime, timedelta, timezone

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import semi_scraper as sc

# ==============================================================================
# 1. 页面配置与 GSMI 同源暗黑指挥舱主题
# ==============================================================================
st.set_page_config(page_title="SEMI-RADAR v1.0 | 半导体设备全链条情报台", layout="wide")

st.markdown("""
    <style>
    .main { background-color: #0e1117; }
    .radar-banner { padding: 12px 18px; border-radius: 6px; border: 1px solid #2d313e; background-color: #151820; margin-bottom: 12px; }
    .tile { padding: 11px 13px; border-radius: 6px; border: 1px solid #2d313e; background-color: #141923; margin-bottom: 10px; min-height: 118px; }
    .tile-G { border-left: 4px solid #00ffcc; }
    .tile-Y { border-left: 4px solid #FFD700; }
    .tile-R { border-left: 4px solid #FF3131; }
    .tile-N { border-left: 4px solid #4b5563; }
    .tile-head { display: flex; justify-content: space-between; align-items: center; font-size: 13px; font-weight: 700; color: #fff; margin-bottom: 4px; }
    .tile-sub { font-size: 11px; color: #9aa0a6; margin-bottom: 6px; }
    .tile-news { font-size: 12px; color: #d6dae2; line-height: 1.4; }
    .item-card { padding: 10px 14px; border-radius: 6px; border: 1px solid #262b38; background-color: #131720; margin-bottom: 8px; }
    .badge { display: inline-block; padding: 1px 6px; border-radius: 3px; font-size: 11px; font-weight: 700; margin-right: 5px; }
    .b-S1 { background: #0f3d33; color: #00ffcc; }
    .b-S2 { background: #3b3211; color: #FFD700; }
    .b-S3 { background: #262a34; color: #9ca3af; }
    .b-CN { background: #1e293b; color: #7dd3fc; }
    .b-EXT { background: #2e1d36; color: #e879f9; }
    .b-POS { background: #0c352b; color: #34d399; }
    .b-NEG { background: #3f1515; color: #f87171; }
    .b-FLG { background: #4a1d1d; color: #ff6b6b; border: 1px solid #ef4444; }
    .ai-note { margin-top: 5px; padding: 5px 9px; border-left: 3px solid #00ffcc; background: #0f1f21; color: #a7f3d0; font-size: 12px; }
    </style>
    """, unsafe_allow_html=True)

DATA_DIR = Path(__file__).resolve().parent / "data"
INTEL_PATH = DATA_DIR / "semi_intel.json"
SLOW_PATH = DATA_DIR / "slow_vars.json"

REGION_LABELS = {"CN": "🇨🇳 本土", "JP": "🇯🇵 日本咽喉", "NL": "🇳🇱 荷欧光刻", "US": "🇺🇸 美国闸门", "KT": "🇰🇷 韩台周期"}
LAMP_EMOJI = {"G": "🟢", "Y": "🟡", "R": "🔴", "N": "⚪"}
POOL_TAG = {"IN": "池内核心", "OUT": "池外卡点", "MIX": "池内+外", "LEAD": "领先锚", "GATE": "外部闸门"}
SECTOR_MAP = {s["code"]: s for s in sc.SECTORS}

def to_bjt_str(iso_str):
    try:
        dt = datetime.strptime(iso_str, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) + timedelta(hours=8)
        return dt.strftime("%m-%d %H:%M")
    except Exception:
        return iso_str[:10]

def get_secret(name):
    try:
        if name in st.secrets:
            return str(st.secrets[name]).strip()
    except Exception:
        pass
    return os.environ.get(name, "").strip()

def load_intel():
    if INTEL_PATH.exists():
        try:
            return json.loads(INTEL_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return None

DEFAULT_SLOW_VARS = {
    "smic_quarterly": [
        {"quarter": "2024Q4", "util_pct": 85.5, "cap_8eq_k": 947.6, "delta_k": 63.4, "rev_12in_pct": 75.0, "note": "底部爬坡"},
        {"quarter": "2025Q1", "util_pct": 89.6, "cap_8eq_k": 973.3, "delta_k": 25.7, "rev_12in_pct": 76.2, "note": "逼近90%"},
        {"quarter": "2025Q2", "util_pct": 92.5, "cap_8eq_k": 991.3, "delta_k": 18.0, "rev_12in_pct": 76.8, "note": "高景气线"},
        {"quarter": "2025Q3", "util_pct": 95.8, "cap_8eq_k": 1022.8, "delta_k": 31.5, "rev_12in_pct": 77.2, "note": "首破百万片; 25.9首台国产浸没式进厂测试"},
        {"quarter": "2025Q4", "util_pct": 95.7, "cap_8eq_k": 1058.8, "delta_k": 36.0, "rev_12in_pct": 77.6, "note": "持续事实满产"},
        {"quarter": "2026Q1", "util_pct": 95.2, "cap_8eq_k": 1076.0, "delta_k": 17.2, "rev_12in_pct": 77.9, "note": "单季转固放缓"},
        {"quarter": "2026Q2", "util_pct": 96.4, "cap_8eq_k": 1115.0, "delta_k": 39.0, "rev_12in_pct": 78.1, "note": "扩产小提速"},
        {"quarter": "2026Q3", "util_pct": 97.3, "cap_8eq_k": 1135.0, "delta_k": 20.0, "rev_12in_pct": 78.4, "note": "近4年满产极值; 盯27Q1/Q2是否单季跳变>=45k"},
    ],
    "cl_to_rev": {
        "updated": "2026-12-10",
        "source": "招银国际 5大设备龙头口径",
        "points": [
            {"period": "2022", "ratio_pct": 53.0},
            {"period": "2023", "ratio_pct": 44.0},
            {"period": "2024", "ratio_pct": 33.0},
            {"period": "2025", "ratio_pct": 26.0},
            {"period": "3Q26", "ratio_pct": 22.0},
        ],
        "note": "5大龙头合同负债/年化收入。若2026年报继续跌破20%将压制PE上限；若止跌回升则打开估值修复。",
    },
    "asml_watch": {
        "updated": "2026-12-23",
        "cn_duvi_stock_26q1": "343台 (含270台1980i/28台2050i+)",
        "next_year_duv_plan": "2027计划提高DUV产能30%",
        "parts_price_hike": "2027.1起对三星/海力士备件提价10%",
        "policy_stance": "ASML及荷兰首相公开反对MATCH Act/S.6088",
        "trigger_rule": "当ASML对华出货显著失血 + 国产DUV迈向50台/1.5nm时，警惕放开成熟代0.33NA EUV讨论",
    },
    "parts_milestones": [
        {"date": "2026-08", "item": "高凯技术 (压电MFC)", "status": "🟢 科创板上市募资15.33亿，切入7nm/5nm刻蚀前道产线"},
        {"date": "2026-10", "item": "邦瓷电子 (MFC压电陶瓷)", "status": "🟢 景德镇200万件项目开工，直供华创/中微/新凯来/宇量昇"},
        {"date": "2026-10", "item": "富创精密 (12寸ESC静电吸盘)", "status": "🟢 完成部分国内设备商验证实现本土化，Q3净利+293%"},
        {"date": "2026-11", "item": "鼎源精密 (聚合物钽电容)", "status": "🟢 南通产线正式通线"},
        {"date": "2026-12", "item": "HORIBA (日本MFC)", "status": "🔴 部分型号交期拉长至100周、产能锁至2028年"},
        {"date": "2026-12", "item": "行业统标", "status": "🟡 《半导体设备与零部件质量管理体系》标准发布"},
    ],
}

def load_slow():
    if SLOW_PATH.exists():
        try:
            loaded = json.loads(SLOW_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and loaded.get("smic_quarterly"):
                return loaded
        except Exception as ex:
            st.warning(f"⚠️ data/slow_vars.json 解析失败({ex})，已自动使用内置默认数据。")
    return DEFAULT_SLOW_VARS
# ==============================================================================
# 2. 侧边栏控制台（含 AI 摘要预留开关 + 实时抓取按钮）
# ==============================================================================
st.sidebar.header("⚡ SEMI-RADAR 控制台")
win_label = st.sidebar.selectbox("📅 统计时间窗口", ["近 24 小时", "近 3 天", "近 7 天", "近 30 天", "近 90 天"], index=2)
win_days = {"近 24 小时": 1, "近 3 天": 3, "近 7 天": 7, "近 30 天": 30, "近 90 天": 90}[win_label]

tier_mode = st.sidebar.radio("🛡️ 信源去噪等级", ["仅 S1+S2 (推荐)", "仅 S1 一手硬源", "全部 (含 S3 线索)"], index=0)
region_filter = st.sidebar.multiselect("🌍 地区过滤", ["CN", "JP", "NL", "US", "KT"], default=["CN", "JP", "NL", "US", "KT"])

st.sidebar.markdown("---")
st.sidebar.header("🤖 AI 一句话摘要 (预留开关)")
g_key = get_secret("GEMINI_API_KEY")
d_key = get_secret("DEEPSEEK_API_KEY")
key_status = "Gemini ✅" if g_key else ("DeepSeek ✅" if d_key else "未配置 Key (将纯规则运行)")
st.sidebar.caption(f"后端通道：{key_status}")
use_ai_toggle = st.sidebar.toggle("启用 AI 穿透摘要", value=False, help="需在 Secrets 或环境变量配置 GEMINI_API_KEY / DEEPSEEK_API_KEY；无 Key 时自动跳过。")

if st.sidebar.button("🔄 立即增量抓取最新情报", use_container_width=True, type="primary"):
    with st.spinner("正在并发抓取 Google News 中英双轨 / 巨潮公告 S1 / 联邦公报..."):
        fresh = sc.run_pipeline(use_ai=use_ai_toggle, gemini_key=g_key, deepseek_key=d_key, save_file=True)
        st.session_state["semi_intel_mem"] = fresh
    st.success(f"更新完成：抓取 {fresh['meta']['raw_fetched']} 条 → 聚类 {fresh['meta']['total_clusters']} 簇 | AI: {fresh['meta']['ai_status']}")
    st.rerun()

# 加载数据 (优先内存最新抓取，其次磁盘 JSON，首次空仓自动触发抓取)
intel = st.session_state.get("semi_intel_mem") or load_intel()
if intel is None:
    with st.spinner("首次启动，正在初始化抓取半导体设备全链条情报..."):
        intel = sc.run_pipeline(use_ai=False, save_file=True)
        st.session_state["semi_intel_mem"] = intel

all_items = intel.get("items") or []
sector_stats, alerts = sc.compute_analytics(all_items, days_window=win_days)

# 过滤视图序列
cutoff_dt = datetime.now(timezone.utc) - timedelta(days=win_days)
def _tier_ok(t):
    if tier_mode == "仅 S1 一手硬源": return t == "S1"
    if tier_mode == "仅 S1+S2 (推荐)": return t in ("S1", "S2")
    return True

filtered = []
for c in all_items:
    try:
        dt = datetime.strptime(c["pub_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except Exception:
        continue
    if dt >= cutoff_dt and _tier_ok(c["tier"]) and c["region"] in region_filter:
        filtered.append(c)

cn_pct_win = round(sum(1 for x in filtered if x["region"] == "CN") / max(len(filtered), 1) * 100.0, 1)

# ==============================================================================
# 2.5 12 分子赛道完整行业背景字典 (渐进式展示，零侵入免重抓)
# ==============================================================================
SECTOR_META = {
    "LITH": {
        "cn_in":  "芯源微(涂胶显影,已并入华创生态)",
        "cn_out": "爱晟纳/宇量昇/SMEE(未上市)、新凯来",
        "ext":    "ASML(荷·唯一EUV/主力DUV)、TEL(日·Track)、Nikon/Canon",
        "pain":   "光刻机决定先进制程上限与整条产线木桶；28nm→14nm核心在套刻(2.4→1.1nm)、双工件台与高NA物镜。",
        "impact": "决定扩产能否组线；注意：国产DUV放量20→50台反而是触发欧美讨论放开成熟EUV的逆向开关。",
        "watch":  "爱晟纳5→20→50台进度 / 套刻精度 / ASML对华出货与表态"
    },
    "ETCH": {
        "cn_in":  "北方华创(002371·硅/金属刻蚀)、中微公司(688012·介质刻蚀)、盛美上海(688082·清洗/电镀)",
        "cn_out": "屹唐(去胶偏CMP域)",
        "ext":    "LAM泛林(美)、TEL东京电子(日)、AMAT",
        "pain":   "3D NAND超高深宽比(HARC 60:1~90:1)与DUV四重曝光成倍消耗刻蚀与清洗机台。",
        "impact": "159558最核心利润引擎，直接受益国内扩产与非光刻工序全面替代。",
        "watch":  "Q4单季营收是否摆脱Q3放缓 / 新签订单与合同负债 / 验证周期(现~6月)"
    },
    "DEP": {
        "cn_in":  "拓荆科技(688072·PECVD/ALD/混合键合)、中微(LPCVD/ALD)、北方华创(PVD/外延)",
        "cn_out": "无锡尚积(拓荆拟收购PVD)、诺合键维(华创全资混合键合)",
        "ext":    "AMAT应用材料(美)、ASM国际(荷)",
        "pain":   "缺EUV逼迫转向3D堆叠/Chiplet/HBM3，晶圆级混合键合(W2W精度<100nm)与ALD成倍放量。",
        "impact": "159558高弹性核心权重；需警惕拓荆2027年7.29亿股权激励费用摊销。",
        "watch":  "混合键合重复订单 / 扣非净利与毛利率(剔除持股公允价值波动)"
    },
    "MET": {
        "cn_in":  "中科飞测(688361)、精测电子(300567)、长川科技(300604·测试)、华峰测控(688200)",
        "cn_out": "睿励仪器(未上市)",
        "ext":    "KLA科磊(美·明场霸主)、爱德万(日·测试)、泰瑞达(美)",
        "pain":   "前道量检测曾是最弱环节(明场缺陷检测难度仅次光刻)；单步99.5%良率走1000步整颗不到1%。",
        "impact": "测试机(长川/华峰)已进入盈利爆发；前道量检测(飞测)高研发高PS，容错率较低。",
        "watch":  "明场样机产线验证进度 / 长川高端SoC与存储测试机现金流"
    },
    "CMP": {
        "cn_in":  "华海清科(688120·CMP/减薄)、京仪装备(688652·温控/废气)、北方华创(炉管)",
        "cn_out": "屹唐股份(干法去胶/退火)、凯世通(离子注入)",
        "ext":    "AMAT(美)、Ebara荏原(日)、Disco迪思科(日·减薄)",
        "pain":   "多重曝光与3D混合键合要求极高晶圆平坦化精度与超精密减薄。",
        "impact": "稳健现金流与高维保黏性环节，华海清科正叠加AI智能参数与远程诊断。",
        "watch":  "CMP机台先进制程重复订单 / 离子注入国产化率 / 京仪扩产节奏"
    },
    "MFC": {
        "cn_in":  "北方华创(旗下七星流量·MFC龙头)",
        "cn_out": "高凯技术(科创板·压电MFC)、华丞电子、邦瓷电子(压电陶瓷)、新莱应材(300260·阀门)",
        "ext":    "HORIBA堀场(日·交期拉至100周)、Fujikin富士金(日)、Ulvac爱发科(日)",
        "pain":   "【2027交付咽喉】精准控制刻蚀/薄膜特种气体流量，此前国产化率<5%，日系产能锁至2028。",
        "impact": "池外企业为主，但直接卡住北方华创850亿订单的营收确收速度！",
        "watch":  "HORIBA 100周交期是否松动 / 高凯与邦瓷通线批量导入整机厂"
    },
    "RF_ESC": {
        "cn_in":  "珂玛科技(301611·ESC陶瓷)、富创精密(12寸ESC验证)",
        "cn_out": "英杰电气(300820·射频电源RF)、先锋精科(688605·金属件)",
        "ext":    "MKS(美)、AE Advanced Energy(美)、NTK/京瓷(日)",
        "pain":   "【2027交付咽喉】射频电源点燃刻蚀等离子体，ESC靠静电吸附晶圆控温，S.6088点名限制RF。",
        "impact": "打通后直接释放整机龙头交付弹性并提升存量机台自主维保能力。",
        "watch":  "英杰射频电源批量放量 / 富创与珂玛ESC在刻蚀/薄膜产线良率"
    },
    "OPT": {
        "cn_in":  "富创精密(688409·精密腔体/管路)、江丰电子(溅射靶材+零部件)",
        "cn_out": "茂莱光学、福晶科技(光学晶体)",
        "ext":    "蔡司Zeiss(德·顶级物镜)、特种钢与超精密机加日企",
        "pain":   "光刻机物镜氟化钙(CaF2)镜片与真空腔体精度直接决定Duv产能上限(爱晟纳最后15%卡点)。",
        "impact": "决定国产浸没式DUV能否从20台扩到50–80台/年。",
        "watch":  "氟化钙光学件与高精度传感器替代报道 / 富创净利与毛利增速"
    },
    "MAT": {
        "cn_in":  "沪硅产业(大硅片)、安集科技(抛光液)、鼎龙股份(抛光垫)、南大光电/彤程(光刻胶)、江丰电子(靶材)",
        "cn_out": "西安奕材(12寸硅片·157亿扩产)",
        "ext":    "信越Shin-Etsu(日)、SUMCO(日)、JSR/东京应化(日)",
        "pain":   "晶圆厂满产消耗品（剃须刀片模式），高端ArF光刻胶与12寸大硅片仍高度依赖日本。",
        "impact": "占159558约23%权重，与设备Capex互补，抗单季设备交付波动能力更强。",
        "watch":  "日本胶/硅片出口政策与涨价 / 本土12寸硅片扩产与ArF放量"
    },
    "FAB": {
        "cn_in":  "核心甲方(非池内)：中芯国际(SMIC)、华虹、长江存储、长鑫科技、腾讯/阿里Capex",
        "cn_out": "国内封测厂(长电/通富)",
        "ext":    "TSMC台积电(台·全球WFE基准)、SK海力士(韩)、三星电子(韩)",
        "pain":   "设备商没有独立需求，100%依赖下游晶圆厂满产赚钱与资本开支(SMIC 97.3%/华虹102.9%)。",
        "impact": "【全系统最强领先指标】甲方扩产稳则设备无忧；一旦甲方砍Capex则触发证伪。",
        "watch":  "SMIC季度月产能跳变(≥45k?)与12寸占比 / 长存三期100%国产 / DRAM现货价"
    },
    "AI_FAB": {
        "cn_in":  "北方华创(数字孪生/自适应控制)、华海清科(CMP智能)、中微、中科飞测(ADC)",
        "cn_out": "国产EDA与工业大模型厂商",
        "ext":    "NVIDIA+AMAT/KLA/Lam/Cadence(AI定义晶圆厂)、ASML(投资Mistral AI)",
        "pain":   "设备研发试错昂贵、20年经验调参老师傅稀缺、单机意外停机每小时亏10–50万美元。",
        "impact": "中国设备“换道超车”新赛道，压缩验证周期、用PdM远程诊断弥补外资FSE退出缺口。",
        "watch":  "客户端闭环控制(Run-to-Run)落地 / 本土AI定义晶圆厂联盟 / 软件服务毛利"
    },
    "REG": {
        "cn_in":  "中国商务部、工信部、外交部、关税税则委、行业协会",
        "cn_out": "中国稀土反制端",
        "ext":    "美国会(S.6088/MATCH Act)、BIS、白宫、荷兰首相/欧盟、ASML",
        "pain":   "外资管制既倒逼国产替代，又试图卡死150天盟友对齐下的存量维保与上游零件。",
        "impact": "【情绪放大器】注意去噪：只认S1成文法/联邦公报/商务部公告，忽略政客发帖口水！",
        "watch":  "S.6088元旦生效后执行细则 / 150天日荷对齐(2027.5月底) / 中方对等反制清单"
    },
}

def compute_dual_sector_stats(items_all, days_win):
    now_dt = datetime.now(timezone.utc)
    cur_cut = now_dt - timedelta(days=days_win)
    prev_start = now_dt - timedelta(days=days_win + 21)  # 用前3周均值测“异动升温”

    s12 = [c for c in items_all if c["tier"] in ("S1", "S2")]
    cur_items, prev_items = [], []
    for c in s12:
        try:
            dt = datetime.strptime(c["pub_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except Exception:
            continue
        if dt >= cur_cut:
            cur_items.append(c)
        elif prev_start <= dt < cur_cut:
            prev_items.append(c)

    def _lamp_from(lst):
        if not lst:
            return "N", 0
        sc_sum = sum(x["score"] for x in lst)
        if any(f in ("EUV_UNBAN", "FALSIFY") for x in lst for f in x.get("flags", [])) or sc_sum <= -5:
            return "R", sc_sum
        if sc_sum >= 3:
            return "G", sc_sum
        return "Y", sc_sum

    out = {}
    for s in sc.SECTORS:
        code = s["code"]
        c_list = [x for x in cur_items if x["sector"] == code]
        p_list = [x for x in prev_items if x["sector"] == code]
        cn_list = [x for x in c_list if x["region"] == "CN"]
        ext_list = [x for x in c_list if x["region"] != "CN"]
        s1_cnt = sum(1 for x in c_list if x["tier"] == "S1")

        cn_lamp, cn_sum = _lamp_from(cn_list)
        ext_lamp, ext_sum = _lamp_from(ext_list)
        all_lamp, all_sum = _lamp_from(c_list)

        prev_rate_per_win = (len(p_list) / 21.0) * days_win
        is_surge = (len(c_list) >= 3) and (prev_rate_per_win > 0) and (len(c_list) >= prev_rate_per_win * 2.0)

        out[code] = {
            "count": len(c_list), "s1": s1_cnt,
            "cn": len(cn_list), "cn_lamp": cn_lamp, "cn_sum": cn_sum,
            "ext": len(ext_list), "ext_lamp": ext_lamp, "ext_sum": ext_sum,
            "lamp": all_lamp, "sum_score": all_sum, "is_surge": is_surge,
            "recent5": c_list[:5],
            "top": c_list[0]["title"] if c_list else "近期无 S1/S2 硬事件"
        }
    return out, cur_items

dual_stats, cur_s12_all = compute_dual_sector_stats(all_items, win_days)

# 挑选唯一 1 条顶部焦点 (SPOTLIGHT)
spotlight = None
if cur_s12_all:
    spotlight = sorted(
        cur_s12_all,
        key=lambda x: (
            2 if any(f in ("EUV_UNBAN", "FALSIFY") for f in x.get("flags", [])) else (1 if x.get("flags") else 0),
            sc.TIER_RANK.get(x["tier"], 1),
            x.get("source_count", 1),
            abs(x.get("score", 0)),
            x.get("pub_at", "")
        ),
        reverse=True
    )[0]

# ==============================================================================
# 3. 顶部标题、5 盏【行动语义灯】与 1 行 SPOTLIGHT 焦点
# ==============================================================================
st.title("🔬 SEMI-RADAR v1.1 | 半导体设备全链条情报作战台")
st.caption(f"更新于：{to_bjt_str(intel['updated_at'])} (BJT) | 历史总簇：{intel['meta']['total_clusters']} | 当前过滤：{len(filtered)} 条 (CN {cn_pct_win:.0f}%) | AI摘要：{intel['meta'].get('ai_status','OFF')}")

def _action_hint(ak, info):
    cnt = info["count"]
    s1_flag_cnt = sum(1 for c in cur_s12_all if c["tier"] == "S1" and (
        (ak == "PARTS" and "PARTS_TIGHT" in c.get("flags", [])) or
        (ak == "DUV_EUV" and any(f in ("DUV_PROG", "EUV_UNBAN") for f in c.get("flags", []))) or
        (ak == "REG" and c["sector"] == "REG") or
        (ak == "FALSIFY" and "FALSIFY" in c.get("flags", [])) or
        (ak == "AI_FAB" and (c["sector"] == "AI_FAB" or "AI_FAB" in c.get("flags", [])))
    ))
    if ak == "FALSIFY":
        return "🚨 立即查原公告! 可能破逻辑" if cnt > 0 else "无砍单·核心底仓稳固"
    if ak == "PARTS":
        return "⏳ 盯交付节奏(1.15前防拖累)" if cnt > 0 else "无新增断供·交付平稳"
    if ak == "DUV_EUV":
        if info["lamp"] == "R": return "🚨 出现EUV松绑风声→审视兑现"
        return "记账追踪(距50台/1.5nm)" if cnt > 0 else "无范式突变·安全窗"
    if ak == "REG":
        if s1_flag_cnt == 0 and cnt >= 4: return "媒体重复热议·无新S1法规"
        return f"含 {s1_flag_cnt} 条S1·只认成文法" if cnt > 0 else "监管平静"
    if ak == "AI_FAB":
        return "✨ 追踪闭环控制/PdM进展" if cnt > 0 else "暂无新硬突破"
    return ""

a_cols = st.columns(5)
for idx, (ak, info) in enumerate(alerts.items()):
    # REG 若完全无 S1 源仅媒体炒作，视觉降级为黄灯防误恐慌
    disp_lamp = info["lamp"]
    hint = _action_hint(ak, info)
    if ak == "REG" and disp_lamp == "R" and "无新S1" in hint:
        disp_lamp = "Y"
    col_hex = {"R": "#FF3131", "Y": "#FFD700", "G": "#00ffcc", "N": "#6b7280"}[disp_lamp]
    a_cols[idx].markdown(
        f"<div class='radar-banner' style='border-left:5px solid {col_hex}; padding:10px 12px; min-height:84px;'>"
        f"<div style='font-size:12px;color:#9aa0a6;'>{LAMP_EMOJI[disp_lamp]} {info['label']} ({info['count']})</div>"
        f"<div style='font-size:13px;font-weight:700;color:{col_hex};margin-top:4px;line-height:1.35;'>{hint}</div>"
        f"</div>",
        unsafe_allow_html=True
    )

if spotlight:
    sp_col = "#FF3131" if any(f in ("EUV_UNBAN", "FALSIFY") for f in spotlight.get("flags", [])) else "#00ffcc"
    st.markdown(
        f"<div style='padding:8px 14px;border-radius:6px;background:#111923;border-left:4px solid {sp_col};margin-bottom:10px;font-size:13px;'>"
        f"<b style='color:{sp_col};'>🎯 本期焦点 [{spotlight['tier']}][{spotlight['region']}][{spotlight['sector']}]</b> · "
        f"<a href='{spotlight['url']}' target='_blank' style='color:#f3f4f6;text-decoration:none;'>{spotlight['title']}</a> "
        f"<span style='color:#9aa0a6;'>({to_bjt_str(spotlight['pub_at'])} · {spotlight['source']})</span>"
        f"</div>",
        unsafe_allow_html=True
    )

# ==============================================================================
# 4. 四大作战室 Tabs
# ==============================================================================
tabs = st.tabs([
    "🧭 1. 12宫格分子行业矩阵",
    "📡 2. 高信噪比情报流",
    "📊 3. 四大慢变量记分卡",
    "⚡ 4. #SEMI1.0 战报与规则"
])

# ------------------------------------------------------------------------------
# TAB 1: 升级版 12 宫格 (双灯 + 升温标 + 浓缩标的 + 可展开行业百科抽屉)
# ------------------------------------------------------------------------------
with tabs[0]:
    st.caption("阅读法：左上灯=总体极性；右侧双点=`CN`本土 / `外`日荷美韩台；出现 `⚡升温` 表示事件密度较前3周翻倍。点各域下方抽屉熟悉【龙头池内/外 · 物理痛点 · 近5条硬新闻】。")
    domain_titles = {
        "A": "域 A · 前道核心整机 (159558 权重核心 ~65%)",
        "B": "域 B · 上游卡脖子零部件 (决定 2027 交付天花板)",
        "C": "域 C · 关键材料与耗材 (~23% 权重)",
        "D": "域 D · 下游甲方、AI新赛道与外部闸门",
    }
    for dk in ["A", "B", "C", "D"]:
        st.markdown(f"##### {domain_titles[dk]}")
        ds = [s for s in sc.SECTORS if s["domain"] == dk]
        cols = st.columns(len(ds))
        for i, s in enumerate(ds):
            st_obj = dual_stats[s["code"]]
            meta = SECTOR_META[s["code"]]
            lamp = st_obj["lamp"]
            surge_tag = " <span style='color:#FFD700;'>⚡升温</span>" if st_obj["is_surge"] else ""
            # 极简 1 行标的提示（优先摘取池内简称）
            lead_line = meta["cn_in"].split("、")[0][:18]
            top_short = st_obj["top"][:46] + ("…" if len(st_obj["top"]) > 46 else "")
            cols[i].markdown(
                f"<div class='tile tile-{lamp}' style='min-height:132px;'>"
                f"<div class='tile-head'><span>{LAMP_EMOJI[lamp]} {s['code']}·{s['name']}{surge_tag}</span></div>"
                f"<div class='tile-sub'>CN{LAMP_EMOJI[st_obj['cn_lamp']]}{st_obj['cn']} · 外{LAMP_EMOJI[st_obj['ext_lamp']]}{st_obj['ext']} | S1:{st_obj['s1']} | 净{st_obj['sum_score']:+.0f}</div>"
                f"<div style='font-size:11px;color:#7dd3fc;margin-bottom:5px;'>🎯 {lead_line}</div>"
                f"<div class='tile-news'>{top_short}</div>"
                f"</div>",
                unsafe_allow_html=True
            )

        with st.expander(f"📖 展开查看【域 {dk}】重点追踪对象、行业背景与近期硬新闻", expanded=False):
            for s in ds:
                meta = SECTOR_META[s["code"]]
                st_obj = dual_stats[s["code"]]
                st.markdown(f"**{LAMP_EMOJI[st_obj['lamp']]} `{s['code']}` {s['name']}**（{POOL_TAG[s['pool']]}）")
                st.markdown(
                    f"- **✅ 池内 (`159558`)**：{meta['cn_in']}  \n"
                    f"- **⬜ 池外关键**：{meta['cn_out']}  \n"
                    f"- **🌍 海外对标**：{meta['ext']}  \n"
                    f"- **🔧 行业痛点**：{meta['pain']}  \n"
                    f"- **📐 传导与盯盘**：{meta['impact']} → **核心指标**：`{meta['watch']}`"
                )
                if st_obj["recent5"]:
                    for n in st_obj["recent5"]:
                        st.markdown(f"  - `[{n['tier']}][{n['region']}][{n['score']:+d}]` [{n['title']}]({n['url']}) *({to_bjt_str(n['pub_at'])[:5]} · {n['source']})*")
                else:
                    st.caption("  *(当前时间窗内无 S1/S2 硬新闻)*")
                st.markdown("---")

    st.markdown("##### 📈 近 14 天四大域 S1/S2 情报密度走势")
    end_day = (datetime.now(timezone.utc) + timedelta(hours=8)).date()
    days_axis = [end_day - timedelta(days=i) for i in range(13, -1, -1)]
    sec_to_dom = {s["code"]: s["domain"] for s in sc.SECTORS}
    dom_series = {d: [0]*14 for d in ["A", "B", "C", "D"]}
    day_idx = {d: i for i, d in enumerate(days_axis)}
    for c in all_items:
        if c["tier"] not in ("S1", "S2"):
            continue
        try:
            d_bjt = (datetime.strptime(c["pub_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) + timedelta(hours=8)).date()
        except Exception:
            continue
        if d_bjt in day_idx:
            dom_series[sec_to_dom.get(c["sector"], "D")][day_idx[d_bjt]] += 1

    fig_h = go.Figure()
    x_lbl = [d.strftime("%m-%d") for d in days_axis]
    for dk, name, color in [
        ("A", "前道整机", "#00ffcc"),
        ("B", "上游部件", "#FF8C00"),
        ("C", "关键材料", "#38bdf8"),
        ("D", "甲方/AI/管制", "#e879f9"),
    ]:
        fig_h.add_trace(go.Bar(x=x_lbl, y=dom_series[dk], name=name, marker_color=color))
    fig_h.update_layout(
        barmode="stack", height=290, template="plotly_dark",
        legend=dict(orientation="h", y=1.12, x=0), margin=dict(l=10, r=10, t=30, b=10)
    )
    st.plotly_chart(fig_h, use_container_width=True)
# ------------------------------------------------------------------------------
# TAB 2: 去重高信噪比情报流
# ------------------------------------------------------------------------------
with tabs[1]:
    f1, f2, f3 = st.columns([1.2, 1.0, 1.8])
    with f1:
        sec_pick = st.multiselect("分子赛道", sc.SECTOR_CODES, default=[])
    with f2:
        pol_pick = st.selectbox("信号极性", ["全部", "仅利好 (>0)", "仅风险 (<0)", "仅战略警报旗标"])
    with f3:
        kw_search = st.text_input("关键词检索 (如 HORIBA / 长鑫 / 拓荆 / S.6088)", "")

    show_list = []
    for c in filtered:
        if sec_pick and c["sector"] not in sec_pick:
            continue
        if pol_pick == "仅利好 (>0)" and c["score"] <= 0:
            continue
        if pol_pick == "仅风险 (<0)" and c["score"] >= 0:
            continue
        if pol_pick == "仅战略警报旗标" and not c.get("flags"):
            continue
        if kw_search.strip():
            blob = (c["title"] + " " + c.get("ai_summary", "") + " " + c.get("source", "")).lower()
            if kw_search.strip().lower() not in blob:
                continue
        show_list.append(c)

    st.caption(f"匹配结果：**{len(show_list)}** 条（已按最新时间 + 一手源优先聚类去重）")
    for c in show_list[:80]:
        t_cls = f"b-{c['tier']}"
        r_cls = "b-CN" if c["region"] == "CN" else "b-EXT"
        s_badge = ""
        if c["score"] > 0: s_badge = f"<span class='badge b-POS'>{c['score']:+d}</span>"
        elif c["score"] < 0: s_badge = f"<span class='badge b-NEG'>{c['score']:+d}</span>"
        res_badge = f"<span class='badge b-S2'>🔥{c['source_count']}源共振</span>" if c.get("source_count", 1) >= 2 else ""
        flg_badges = "".join([f"<span class='badge b-FLG'>🚨{fl}</span>" for fl in c.get("flags", [])])
        ai_html = f"<div class='ai-note'>🤖 {c['ai_summary']}</div>" if c.get("ai_summary") else ""
        st.markdown(
            f"<div class='item-card'>"
            f"<div><span class='badge {t_cls}'>{c['tier']}</span>"
            f"<span class='badge {r_cls}'>{c['region']}</span>"
            f"<span class='badge b-S3'>{c['sector']}</span>"
            f"{s_badge}{res_badge}{flg_badges}"
            f"<span style='color:#9ca3af;font-size:12px;'>{to_bjt_str(c['pub_at'])} · {c['source']}</span></div>"
            f"<div style='margin-top:5px;'><a href='{c['url']}' target='_blank' style='color:#f3f4f6;text-decoration:none;font-size:14px;font-weight:600;'>{c['title']}</a></div>"
            f"{ai_html}"
            f"</div>",
            unsafe_allow_html=True
        )

# ------------------------------------------------------------------------------
# TAB 3: 四大慢变量记分卡 (反推国产DUV / 估值安全 / 交付卡点)
# ------------------------------------------------------------------------------
with tabs[2]:
    slow = load_slow()
    c_s1, c_s2 = st.columns([1.4, 1.0])
    with c_s1:
        st.markdown("##### 🏭 慢变量 1：中芯国际月产能与利用率 (反推国产 DUV 转固上线)")
        smic_df = pd.DataFrame(slow.get("smic_quarterly") or [])
        if not smic_df.empty:
            fig_s = go.Figure()
            fig_s.add_trace(go.Bar(x=smic_df["quarter"], y=smic_df["cap_8eq_k"], name="8寸等效月产能 (千片)", marker_color="#00ffcc", opacity=0.75))
            fig_s.add_trace(go.Scatter(x=smic_df["quarter"], y=smic_df["util_pct"], name="产能利用率 (%)", line=dict(color="#FFD700", width=3), yaxis="y2"))
            fig_s.update_layout(height=280, template="plotly_dark", yaxis2=dict(overlaying="y", side="right", range=[80, 102], showgrid=False), legend=dict(orientation="h", y=1.15, x=0), margin=dict(l=10, r=10, t=30, b=10))
            st.plotly_chart(fig_s, use_container_width=True)
            st.dataframe(smic_df, use_container_width=True, height=250)
    with c_s2:
        st.markdown("##### 💰 慢变量 2：五大龙头【合同负债 / 年化收入】")
        cl = slow.get("cl_to_rev") or {}
        cl_df = pd.DataFrame(cl.get("points") or [])
        if not cl_df.empty:
            fig_cl = go.Figure()
            fig_cl.add_trace(go.Scatter(x=cl_df["period"], y=cl_df["ratio_pct"], mode="lines+markers+text", text=[f"{v:.0f}%" for v in cl_df["ratio_pct"]], textposition="top center", line=dict(color="#FF8C00", width=3)))
            fig_cl.update_layout(height=280, template="plotly_dark", yaxis=dict(range=[10, 62], title="占比 (%)"), margin=dict(l=10, r=10, t=30, b=10))
            st.plotly_chart(fig_cl, use_container_width=True)
            st.caption(f"来源：{cl.get('source','-')} ({cl.get('updated','-')}) | {cl.get('note','')}")

        st.markdown("##### 🇳🇱 慢变量 3：ASML & 荷欧风向标")
        aw = slow.get("asml_watch") or {}
        for k, v in aw.items():
            st.write(f"- **{k}**：`{v}`")

    st.markdown("---")
    st.markdown("##### ⚙️ 慢变量 4：上游核心零部件 (MFC / RF / ESC) 国产化里程碑")
    pm_df = pd.DataFrame(slow.get("parts_milestones") or [])
    if not pm_df.empty:
        st.dataframe(pm_df, use_container_width=True)

    with st.expander("✏️ 季报期手动更新 slow_vars.json (可选)", expanded=False):
        edited = st.text_area("直接编辑 JSON（保存仅支持本地或可写盘环境；云端可下载覆盖仓库）", json.dumps(slow, ensure_ascii=False, indent=2), height=240)
        b1, b2 = st.columns(2)
        if b1.button("💾 写入 data/slow_vars.json"):
            try:
                parsed = json.loads(edited)
                DATA_DIR.mkdir(parents=True, exist_ok=True)
                SLOW_PATH.write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
                st.success("已保存！")
                st.rerun()
            except Exception as ex:
                st.error(f"保存失败：{ex}")
        b2.download_button("⬇️ 下载 slow_vars.json", data=edited, file_name="slow_vars.json", mime="application/json")

# ------------------------------------------------------------------------------
# TAB 4: 一键导出 #SEMI1.0 极简 AI 协议快照 & 边界规则审计
# ------------------------------------------------------------------------------
with tabs[3]:
    st.subheader("⚡ 一键导出《#SEMI1.0 极简协议快照》(与 #GSMI3.2.3 并排喂给 AI)")
    top_n = st.slider("导出 Top 硬事件条数", 6, 20, 12)
    bjt_stamp = (datetime.now(timezone.utc) + timedelta(hours=8)).strftime("%y%m%d-%H%M")
    heat_line = "|".join([f"{s['code']}:{sector_stats[s['code']]['lamp']}({sector_stats[s['code']]['count']})" for s in sc.SECTORS])
    alert_line = " | ".join([f"{k}={v['lamp']}({v['count']})" for k, v in alerts.items()])

    s12_sorted = sorted(
        [c for c in all_items if c["tier"] in ("S1", "S2") and datetime.strptime(c["pub_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) >= cutoff_dt],
        key=lambda x: (1 if x["flags"] else 0, sc.TIER_RANK.get(x["tier"], 1), x["source_count"], abs(x["score"])),
        reverse=True
    )[:top_n]
    top_lines = []
    for c in s12_sorted:
        dt_s = to_bjt_str(c["pub_at"])[:5]
        fl_s = f" !{','.join(c['flags'])}" if c.get("flags") else ""
        res_s = f" x{c['source_count']}" if c.get("source_count", 1) >= 2 else ""
        top_lines.append(f"[{c['tier']}][{c['region']}][{c['sector']}][{c['score']:+d}][{dt_s}]{res_s}{fl_s} {c['title']}")

    semi_brief = "\n".join([
        f"#SEMI1.0 {bjt_stamp} [{win_days}D] CN={cn_pct_win:.0f}%",
        f"ALERT: {alert_line}",
        f"HEAT: {heat_line}",
        "TOP:",
        *top_lines
    ])
    st.code(semi_brief, language="text")

    st.markdown("---")
    c_r1, c_r2 = st.columns(2)
    with c_r1:
        st.markdown("##### 🛠️ 本次各通道抓取健康度")
        st_rows = [{"通道": k, "状态": v} for k, v in (intel["meta"].get("sources_status") or {}).items()]
        st.dataframe(pd.DataFrame(st_rows), use_container_width=True, height=340)
    with c_r2:
        st.markdown("##### 🚫 已硬编码屏蔽的噪音规则 (防华尔街八卦污染)")
        st.write(", ".join([p.replace(r"\b", "") for p in sc.NOISE_PATTERNS]))
        st.markdown("##### 📌 巨潮公告 S1 监控清单")
        st.dataframe(pd.DataFrame(sc.CNINFO_WATCHLIST, columns=["代码", "简称", "默认赛道", "池内/外"]), use_container_width=True, height=230)
