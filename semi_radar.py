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
# 3. 顶部标题与 4 盏硬警报灯
# ==============================================================================
st.title("🔬 SEMI-RADAR v1.0 | 半导体设备全链条情报作战台")
st.caption(f"更新于：{to_bjt_str(intel['updated_at'])} (BJT) | 历史总簇：{intel['meta']['total_clusters']} | 当前窗口过滤后：{len(filtered)} 条 (CN 占比 {cn_pct_win:.0f}%) | AI摘要：{intel['meta'].get('ai_status','OFF')}")

a_cols = st.columns(5)
for idx, (ak, info) in enumerate(alerts.items()):
    col_hex = {"R": "#FF3131", "Y": "#FFD700", "G": "#00ffcc", "N": "#6b7280"}[info["lamp"]]
    a_cols[idx].markdown(
        f"<div class='radar-banner' style='border-left:5px solid {col_hex}; padding:10px 12px;'>"
        f"<div style='font-size:12px;color:#9aa0a6;'>{LAMP_EMOJI[info['lamp']]} {info['label']}</div>"
        f"<div style='font-size:20px;font-weight:800;color:{col_hex};'>{info['count']} <span style='font-size:12px;color:#bbb;'>({win_label})</span></div>"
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
# TAB 1: 12 宫格分子行业热力矩阵 + 趋势图
# ------------------------------------------------------------------------------
with tabs[0]:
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
            st_obj = sector_stats[s["code"]]
            lamp = st_obj["lamp"]
            top_short = st_obj["top"][:52] + ("…" if len(st_obj["top"]) > 52 else "")
            cols[i].markdown(
                f"<div class='tile tile-{lamp}'>"
                f"<div class='tile-head'><span>{LAMP_EMOJI[lamp]} {s['code']} · {s['name']}</span><span>{st_obj['count']}条</span></div>"
                f"<div class='tile-sub'>{POOL_TAG[s['pool']]} | CN:{st_obj['cn']} · 外:{st_obj['ext']} | 净分:{st_obj['sum_score']:+.0f}</div>"
                f"<div class='tile-news'>{top_short}</div>"
                f"</div>",
                unsafe_allow_html=True
            )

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
