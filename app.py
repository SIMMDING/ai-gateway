"""
AI Gateway 创业 Dashboard
=========================
动态可视化 BP / 团队 / 合规 / Roadmap
所有 key assumption 可在 sidebar 拖动重算，支持多版本保存与对比。

启动: .venv/bin/streamlit run app.py
"""
import os
# 锁定 cwd 到本脚本目录：无论 launchd/preview/任何方式启动（cwd 可能是 / 或 home），
# 都先 chdir 到项目目录，避免 numpy 在错误工作目录下触发 "import from source directory" 崩溃。
os.chdir(os.path.dirname(os.path.abspath(__file__)))
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import plotly.io as pio
import sqlite3
import json
import exchange
from datetime import datetime
from pathlib import Path
from copy import deepcopy

# ============================================================
# 0. CONFIG
# ============================================================
st.set_page_config(
    page_title="AI Gateway 创业 Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ============================================================
# Economist 风格：配色 + Plotly 模板 + CSS + 报头
# ============================================================
ECON_RED = "#E3120B"
ECON_BLUE = "#006BA2"
ECON_COLORS = ["#006BA2", "#DB444B", "#3EBCD2", "#EBB434", "#379A8B", "#9A607F", "#D1B07C", "#B4BA39"]
ECON_COST_PALETTE = ["#DB444B", "#EBB434", "#9A607F", "#D1B07C", "#B4BA39", "#3EBCD2", "#B0B0B0"]

pio.templates["economist"] = go.layout.Template(layout=dict(
    font=dict(family="'Source Sans 3', Helvetica, Arial, sans-serif", color="#121212", size=13),
    title=dict(font=dict(family="Georgia, 'Times New Roman', serif", size=15, color="#121212"),
               x=0.0, xanchor="left"),
    colorway=ECON_COLORS,
    plot_bgcolor="#ffffff", paper_bgcolor="#ffffff",
    xaxis=dict(gridcolor="#ededed", linecolor="#121212", zerolinecolor="#cfcfcf",
               ticks="outside", tickcolor="#cfcfcf"),
    yaxis=dict(gridcolor="#ededed", linecolor="#cfcfcf", zerolinecolor="#cfcfcf"),
    legend=dict(font=dict(size=11), bgcolor="rgba(0,0,0,0)"),
    margin=dict(t=44, b=40, l=54, r=20),
))
pio.templates.default = "economist"
px.defaults.color_discrete_sequence = ECON_COLORS
px.defaults.template = "economist"

ECON_HEADER_HTML = """
<div style="border-top:4px solid #E3120B;padding-top:10px;margin-bottom:4px;">
  <span style="background:#E3120B;color:#ffffff;font-family:Georgia,serif;font-weight:700;
               font-size:13px;padding:3px 10px;letter-spacing:0.03em;">AI GATEWAY</span>
  <div style="font-family:Georgia,'Times New Roman',serif;font-weight:700;color:#121212;
             font-size:33px;line-height:1.1;margin:10px 0 3px 0;letter-spacing:-0.02em;">创业测算 Dashboard</div>
  <div style="color:#595959;font-size:14px;border-bottom:1px solid #d9d9d9;padding-bottom:9px;
              font-family:'Source Sans 3',sans-serif;">
     BP · 用户规模 · 成本结构 · 产品订阅 · 团队 · 合规 · Roadmap</div>
</div>
"""


def inject_economist_css():
    st.markdown('''
<style>
@import url('https://fonts.googleapis.com/css2?family=Source+Sans+3:wght@400;600;700&display=swap');
.stApp { background:#ffffff; }
html, body, [class*="css"], .stMarkdown, p, label, .stCaption { font-family:'Source Sans 3',Helvetica,Arial,sans-serif; }
h1,h2,h3,h4 { font-family:Georgia,'Times New Roman',serif !important; color:#121212 !important; font-weight:700 !important; letter-spacing:-0.01em; }
h2 { border-left:4px solid #E3120B; padding-left:11px; margin-top:0.3em; font-size:1.5rem; }
h3 { font-size:1.12rem; color:#1a1a1a !important; }
a, a:visited { color:#E3120B; }
section[data-testid="stSidebar"] { background:#f5f4ef; border-right:1px solid #d9d9d9; }
section[data-testid="stSidebar"] h2 { border-left:none; padding-left:0; font-size:1.05rem; }
section[data-testid="stSidebar"] h3 { border-left:none; padding-left:0; font-size:0.95rem; }
[data-testid="stMetric"] { background:#fbfbf9; border:1px solid #e2e2dd; border-top:3px solid #E3120B; padding:10px 14px; }
[data-testid="stMetricValue"] { font-family:Georgia,serif !important; font-weight:700; color:#121212; font-size:1.5rem; }
[data-testid="stMetricLabel"] p { color:#595959 !important; text-transform:uppercase; font-size:10.5px !important; letter-spacing:0.05em; font-weight:600; }
.stTabs [data-baseweb="tab-list"] { gap:0; border-bottom:2px solid #121212; }
.stTabs [data-baseweb="tab"] { font-weight:600; color:#595959; font-size:14px; padding:6px 15px; }
.stTabs [aria-selected="true"] { color:#E3120B !important; }
.stTabs [data-baseweb="tab-highlight"] { background:#E3120B; }
hr { border-color:#d9d9d9; margin:0.8em 0; }
[data-testid="stDataFrame"] { border:1px solid #e2e2dd; }
.stButton button { border-radius:0; border:1px solid #121212; color:#121212; font-weight:600; }
.stButton button:hover { background:#E3120B; color:#ffffff; border-color:#E3120B; }
[data-testid="stMetricDelta"] svg { display:none; }
</style>
''', unsafe_allow_html=True)

DB_PATH = Path(__file__).parent / "data" / "versions.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

# ============================================================
# 1. SEED DATA
# ============================================================
SEED_VERSIONS = [
    # ---------- 飞书原 单 PNL 三场景 ----------
    {
        "name": "飞书_单PNL_保守",
        "description": "复用飞书 PNL_测算 保守列（v0.1 原始）",
        "kind": "system",
        "assumptions": {
            "model": "single_pnl",
            "注册用户数": 2000, "付费转化率": 0.05, "ARPPU": 100,
            "模型成本率": 0.45, "支付费率": 0.03,
            "云成本": 3000, "客服成本": 2000, "风控损耗率": 0.05,
            "人力": 80000, "法务": 10000, "获客": 10000,
            "倍率系数": 1.0, "准备金率": 0.0, "账号池月损失": 0,
        },
    },
    {
        "name": "飞书_单PNL_中性",
        "description": "复用飞书 PNL_测算 中性列",
        "kind": "system",
        "assumptions": {
            "model": "single_pnl",
            "注册用户数": 10000, "付费转化率": 0.08, "ARPPU": 180,
            "模型成本率": 0.35, "支付费率": 0.03,
            "云成本": 15000, "客服成本": 10000, "风控损耗率": 0.05,
            "人力": 180000, "法务": 30000, "获客": 50000,
            "倍率系数": 1.0, "准备金率": 0.0, "账号池月损失": 0,
        },
    },
    {
        "name": "飞书_单PNL_乐观",
        "description": "复用飞书 PNL_测算 乐观列",
        "kind": "system",
        "assumptions": {
            "model": "single_pnl",
            "注册用户数": 50000, "付费转化率": 0.10, "ARPPU": 250,
            "模型成本率": 0.28, "支付费率": 0.03,
            "云成本": 60000, "客服成本": 40000, "风控损耗率": 0.05,
            "人力": 400000, "法务": 80000, "获客": 250000,
            "倍率系数": 1.0, "准备金率": 0.0, "账号池月损失": 0,
        },
    },

    # ---------- BP v0.3 启动 + 6月 三场景（合规个体户路径）----------
    {
        "name": "BP_v0.3_启动6月_保守",
        "description": "v0.3 启动+6月 保守场景（合规个体户）",
        "kind": "system",
        "assumptions": {
            "model": "bp_6month",
            "启动投入": 5800, "月固定": 3200,
            "新增": [30, 45, 65, 85, 105, 130],
            "留存率": 0.70, "首充": 40, "复购": 60,
            "成本率": 0.50, "平台费": 0.04, "退款率": 0.07,
            "倍率系数": 1.2, "准备金率": 0.05,
        },
    },
    {
        "name": "BP_v0.3_启动6月_中性",
        "description": "v0.3 启动+6月 中性场景（主力假设）",
        "kind": "system",
        "assumptions": {
            "model": "bp_6month",
            "启动投入": 12000, "月固定": 6400,
            "新增": [80, 140, 230, 340, 470, 620],
            "留存率": 0.78, "首充": 60, "复购": 90,
            "成本率": 0.40, "平台费": 0.03, "退款率": 0.05,
            "倍率系数": 1.2, "准备金率": 0.10,
        },
    },
    {
        "name": "BP_v0.3_启动6月_乐观",
        "description": "v0.3 启动+6月 乐观场景（爆款）",
        "kind": "system",
        "assumptions": {
            "model": "bp_6month",
            "启动投入": 22400, "月固定": 15700,
            "新增": [200, 400, 700, 1100, 1600, 2200],
            "留存率": 0.85, "首充": 90, "复购": 150,
            "成本率": 0.30, "平台费": 0.025, "退款率": 0.03,
            "倍率系数": 1.5, "准备金率": 0.15,
        },
    },

    # ---------- B2B/B2D 混合模型 三场景 ----------
    {
        "name": "B2B+B2D_保守",
        "description": "飞书 B2B_B2D 混合模型 保守列",
        "kind": "system",
        "assumptions": {
            "model": "b2b_b2d",
            "开发者充值": 30000,
            "Team客户数": 10, "Team单价": 999,
            "企业客户数": 1, "企业月均": 10000,
            "私有化折月": 0,
            "模型成本率": 0.40, "其他运营": 25000, "人力": 120000,
        },
    },
    {
        "name": "B2B+B2D_中性",
        "description": "飞书 B2B_B2D 混合模型 中性列",
        "kind": "system",
        "assumptions": {
            "model": "b2b_b2d",
            "开发者充值": 100000,
            "Team客户数": 30, "Team单价": 1999,
            "企业客户数": 5, "企业月均": 20000,
            "私有化折月": 30000,
            "模型成本率": 0.32, "其他运营": 100000, "人力": 250000,
        },
    },
    {
        "name": "B2B+B2D_乐观",
        "description": "飞书 B2B_B2D 混合模型 乐观列",
        "kind": "system",
        "assumptions": {
            "model": "b2b_b2d",
            "开发者充值": 300000,
            "Team客户数": 100, "Team单价": 2999,
            "企业客户数": 20, "企业月均": 50000,
            "私有化折月": 150000,
            "模型成本率": 0.25, "其他运营": 350000, "人力": 600000,
        },
    },
]

# ============================================================
# 2. 团队 / 合规 / 产品 / Roadmap 静态数据（从飞书 sheet 抽取）
# ============================================================
TEAM_ROLES = [
    {"阶段": "MVP", "角色": "CEO/商业负责人", "人数": "1", "必须": "是", "职责": "战略、融资、BD、定价、渠道", "状态": "✅ 在岗（增长合伙人）"},
    {"阶段": "MVP", "角色": "产品负责人", "人数": "1", "必须": "是", "职责": "PRD、控制台、用户体验、需求管理", "状态": "⚠️ 缺口"},
    {"阶段": "MVP", "角色": "CTO/后端负责人", "人数": "1", "必须": "是", "职责": "API Gateway、计费、路由、稳定性", "状态": "🔴 缺口（最优先）"},
    {"阶段": "MVP", "角色": "数据负责人", "人数": "1", "必须": "是", "职责": "指标体系、PNL、用量分析、风控", "状态": "✅ 在岗（数据分析合伙人）"},
    {"阶段": "MVP", "角色": "数仓/数据平台", "人数": "1", "必须": "是", "职责": "数据平台、日志、计费数据", "状态": "✅ 在岗（数仓合伙人）"},
    {"阶段": "MVP", "角色": "前端/全栈", "人数": "1", "必须": "建议", "职责": "控制台、官网、文档站", "状态": "⚠️ 缺口"},
    {"阶段": "MVP", "角色": "法务顾问（外聘）", "人数": "1", "必须": "是", "职责": "合规、协议、数据出境、资质", "状态": "🔴 缺口"},
    {"阶段": "MVP", "角色": "CFO（兼，v0.2 新增）", "人数": "1", "必须": "建议", "职责": "准备金核算、对账、税务、退款流程", "状态": "🟡 可由数据合伙人兼"},
    {"阶段": "0-6月", "角色": "客服/运营", "人数": "1", "必须": "建议", "职责": "用户支持、社群、反馈收集", "状态": "—"},
    {"阶段": "0-6月", "角色": "BD/企业销售", "人数": "1", "必须": "建议", "职责": "企业客户、上游合作", "状态": "—"},
    {"阶段": "6-12月", "角色": "安全工程师", "人数": "1", "必须": "建议", "职责": "风控、安全、审计", "状态": "—"},
    {"阶段": "6-12月", "角色": "客户成功", "人数": "1-2", "必须": "建议", "职责": "企业续费、培训、落地", "状态": "—"},
]

EQUITY_PLAN_A = {
    "CEO/商业/Growth": 30, "CTO（预留）": 18, "CPO/产品": 20,
    "数据/数分": 13, "数仓/数据平台": 11, "期权池": 13,
}
# 合计 105? -> 调整: 30+18+20+13+11+13 = 105, 让我重新读飞书 - 飞书是 28-32/15-20/18-22/12-15/10-12/10-15
# 取中位: 30+17.5+20+13.5+11+12.5 = 104.5 ≈ 100 (有重叠和讨价空间)
# 实际使用范围中点并归一化
def _normalize(d):
    s = sum(d.values()); return {k: round(v / s * 100, 1) for k, v in d.items()}
EQUITY_PLAN_A = _normalize({
    "CEO/商业/Growth": 30, "CTO（预留）": 17.5, "CPO/产品": 20,
    "数据/数分": 13.5, "数仓/数据平台": 11, "期权池": 12.5,
})
EQUITY_PLAN_B = {
    "CEO/商业/Growth": 30, "CTO": 25, "CPO/产品": 18,
    "数仓/数据平台": 12, "期权池": 15,
}

COMPLIANCE_ITEMS = [
    {"模块": "公司主体", "检查项": "大陆/香港/新加坡主体选择", "优先级": "P0", "状态": "待确认", "负责人": "CEO/法务"},
    {"模块": "ICP", "检查项": "ICP 备案", "优先级": "P0", "状态": "待确认", "负责人": "法务"},
    {"模块": "ICP许可证", "检查项": "经营性互联网信息服务", "优先级": "P0", "状态": "待确认", "负责人": "法务"},
    {"模块": "生成式AI", "检查项": "面向境内公众提供生成式 AI 服务（核心风险）", "优先级": "P0", "状态": "待确认", "负责人": "法务"},
    {"模块": "模型备案", "检查项": "上游模型是否已备案", "优先级": "P0", "状态": "待确认", "负责人": "产品/法务"},
    {"模块": "API调用登记", "检查项": "走调用已备案模型应用登记", "优先级": "P0", "状态": "待确认", "负责人": "法务"},
    {"模块": "数据出境", "检查项": "用户 prompt 是否传到境外", "优先级": "P0", "状态": "待确认", "负责人": "CTO/法务"},
    {"模块": "隐私政策", "检查项": "清晰隐私政策", "优先级": "P0", "状态": "未完成", "负责人": "法务"},
    {"模块": "用户协议", "检查项": "明确禁止违法用途", "优先级": "P0", "状态": "未完成", "负责人": "法务"},
    {"模块": "数据处理协议", "检查项": "企业 DPA", "优先级": "P0", "状态": "未完成", "负责人": "法务"},
    {"模块": "内容安全", "检查项": "输入输出审核", "优先级": "P0", "状态": "未完成", "负责人": "CTO"},
    {"模块": "上游ToS", "检查项": "允许转售/聚合/二次分发", "优先级": "P0", "状态": "待确认", "负责人": "BD/法务"},
    {"模块": "账号安全", "检查项": "账号池/共享 Key", "优先级": "P0", "状态": "不建议", "负责人": "CTO"},
    {"模块": "反滥用", "检查项": "风控策略", "优先级": "P0", "状态": "未完成", "负责人": "CTO/数据"},
    {"模块": "渠道合规（v0.2）", "检查项": "私域/淘宝/闲鱼引流话术 SOP", "优先级": "P0", "状态": "未完成", "负责人": "增长/法务"},
    {"模块": "账号池断供（v0.2）", "检查项": "上游账号池被封时的退款流程+准备金", "优先级": "P0", "状态": "未完成", "负责人": "财务/CTO/法务"},
    {"模块": "日志留存", "检查项": "保存必要调用日志", "优先级": "P1", "状态": "未完成", "负责人": "CTO"},
    {"模块": "数据删除", "检查项": "用户可删除数据", "优先级": "P1", "状态": "未完成", "负责人": "CTO"},
    {"模块": "敏感信息脱敏", "检查项": "手机号、邮箱、身份证识别", "优先级": "P1", "状态": "未完成", "负责人": "CTO/数据"},
    {"模块": "深度合成", "检查项": "图片/视频/音频生成", "优先级": "P1", "状态": "建议暂不做", "负责人": "产品"},
    {"模块": "支付合规", "检查项": "退款、发票、对公收款", "优先级": "P1", "状态": "未完成", "负责人": "财务"},
    {"模块": "客服SOP", "检查项": "投诉、退款、封号流程", "优先级": "P2", "状态": "未完成", "负责人": "运营"},
]

RISK_MATRIX = [
    {"风险": "海外模型未备案", "概率": "高", "影响": "高", "等级": "极高", "应对": "不主打大陆公众服务，优先企业/出海/合规模型"},
    {"风险": "上游封禁", "概率": "中高", "影响": "高", "等级": "高", "应对": "官方渠道、多模型备份、减少账号池依赖"},
    {"风险": "支付通道关闭", "概率": "中高", "影响": "高", "等级": "高", "应对": "对公收款、企业合同、合规支付"},
    {"风险": "内容违规", "概率": "中", "影响": "高", "等级": "高", "应对": "输入输出审核、封禁、日志审计"},
    {"风险": "数据出境投诉", "概率": "中", "影响": "高", "等级": "高", "应对": "明示告知、DPA、脱敏、企业隔离"},
    {"风险": "价格战", "概率": "高", "影响": "中", "等级": "高", "应对": "不卖低价 token，卖团队能力和成本治理"},
    {"风险": "毛利过低", "概率": "中", "影响": "高", "等级": "高", "应对": "路由优化、套餐设计、B 端收入"},
    {"风险": "技术不稳定", "概率": "中", "影响": "高", "等级": "高", "应对": "CTO、监控、fallback、SLA"},
    {"风险": "用户流失", "概率": "高", "影响": "中", "等级": "中高", "应对": "做工作流、团队绑定、企业合同"},
    {"风险": "合伙人分歧", "概率": "中", "影响": "高", "等级": "高", "应对": "股权 vesting、决策机制、退出条款"},
    {"风险": "资金不足", "概率": "中", "影响": "高", "等级": "高", "应对": "控人力、先验证付费、早期轻团队"},
    {"风险": "无技术合伙人", "概率": "高", "影响": "高", "等级": "极高", "应对": "立刻补 CTO"},
    {"风险": "倍率被截图传播（v0.2）", "概率": "中", "影响": "中", "等级": "中高", "应对": "倍率≤1.3x、不在响应头/日志暴露 cost、变更需审计"},
]

PRODUCT_CHECKLIST = [
    ("用户系统", "注册/登录", "是", "P0"),
    ("用户系统", "邮箱/手机号验证", "是", "P0"),
    ("团队系统", "创建团队", "是", "P0"),
    ("团队系统", "成员邀请", "建议", "P1"),
    ("权限系统", "Owner/Admin/Member 角色", "是", "P1"),
    ("API Key", "创建 Key", "是", "P0"),
    ("API Key", "禁用/删除 Key", "是", "P0"),
    ("API Key", "Key 级别限额", "是", "P0"),
    ("API Key", "IP 白名单", "建议", "P1"),
    ("模型列表", "展示可用模型", "是", "P0"),
    ("模型路由", "手动选择模型", "是", "P0"),
    ("模型路由", "自动 fallback", "是", "P1"),
    ("模型路由", "成本优先路由", "否", "P2"),
    ("计费系统", "Token 统计", "是", "P0"),
    ("计费系统", "余额扣费", "是", "P0"),
    ("计费系统", "套餐订阅", "建议", "P1"),
    ("账单系统", "每日用量", "是", "P0"),
    ("账单系统", "模型维度成本", "是", "P0"),
    ("账单系统", "团队成员维度成本", "建议", "P1"),
    ("控制台", "用量看板", "是", "P0"),
    ("控制台", "账单导出", "建议", "P1"),
    ("文档站", "API 文档", "是", "P0"),
    ("文档站", "示例代码", "是", "P0"),
    ("文档站", "错误码说明", "是", "P0"),
    ("客服系统", "工单/反馈入口", "建议", "P1"),
    ("企业版", "审计日志", "后续", "P1"),
    ("企业版", "数据脱敏", "后续", "P1"),
    ("企业版", "私有化部署", "后续", "P2"),
    ("风控（v0.2）", "设备指纹+手机实名+异常检测", "是", "P0"),
    ("风控（v0.2）", "新人 credit 上限+脚本拦截", "是", "P0"),
]

TECH_CHECKLIST = [
    ("API Gateway", "OpenAI-compatible API", "是", "P0"),
    ("API Gateway", "请求鉴权", "是", "P0"),
    ("API Gateway", "请求转发", "是", "P0"),
    ("API Gateway", "Streaming 支持", "是", "P0"),
    ("API Gateway", "超时控制", "是", "P0"),
    ("API Gateway", "重试机制", "是", "P1"),
    ("模型适配", "OpenAI Adapter", "是", "P0"),
    ("模型适配", "Anthropic Adapter（视情况，合规需谨慎）", "视情况", "P1"),
    ("模型适配", "Gemini Adapter（视情况，合规需谨慎）", "视情况", "P1"),
    ("模型适配", "国内模型 Adapter（DeepSeek/Kimi/Qwen）", "是", "P0"),
    ("路由系统", "按模型名路由", "是", "P0"),
    ("路由系统", "失败自动切换", "是", "P1"),
    ("路由系统", "成本最优路由", "否", "P2"),
    ("限流系统", "用户级限流", "是", "P0"),
    ("限流系统", "Key 级限流", "是", "P0"),
    ("限流系统", "模型级限流", "是", "P1"),
    ("计量系统", "Input/Output token 统计", "是", "P0"),
    ("计量系统", "成本换算（含倍率）", "是", "P0"),
    ("账单系统", "实时扣费", "是", "P0"),
    ("账单系统", "余额不足拦截", "是", "P0"),
    ("账单系统", "账单对账", "是", "P1"),
    ("日志系统", "Request ID 链路", "是", "P0"),
    ("日志系统", "状态码/延迟记录", "是", "P0"),
    ("日志系统", "Prompt 原文存储（谨慎）", "谨慎", "P1"),
    ("安全系统", "敏感词检测", "是", "P0"),
    ("安全系统", "PII 脱敏", "建议", "P1"),
    ("安全系统", "Abuse 检测", "是", "P0"),
    ("监控系统", "成功率/成本异常/上游错误率", "是", "P0"),
    ("管理后台", "用户/充值退款/封禁解封", "是", "P0"),
]

ROADMAP = [
    ("立项期", "第1-2周", "判断是否值得做", "用户访谈、竞品分析、合规初判", "完成 20 个访谈"),
    ("规划期", "第3-4周", "明确 MVP", "PRD、技术架构、PNL、股权协议", "合伙人确认方向"),
    ("MVP开发", "第2个月", "做出可用 API 网关", "API、控制台、计费、文档", "10 个种子用户可用"),
    ("内测期", "第3个月", "验证真实调用", "用量数据、反馈、稳定性报告", "100 注册、20 付费"),
    ("商业验证", "第4-6个月", "验证收入", "Team 套餐、企业版报价", "MRR ¥5-20 万"),
    ("企业化", "第6-9个月", "获取 B 端客户", "审计、权限、DPA、私有化方案", "5-10 个企业客户"),
    ("规模化", "第9-12个月", "提高收入和毛利", "成本路由、行业模板、销售体系", "MRR ¥50 万+"),
    ("融资/扩张", "第12个月后", "形成融资故事", "BP、财务模型、客户案例", "讲清楚增长和留存"),
]

ACTION_14DAYS = [
    ("D1-D2", "个体户注册（你自己 KYC）", "拿到营业执照电子版", "P0"),
    ("D2-D3", "拼多多 / 淘宝 / 闲鱼个人店开通", "3 个店上线", "P0"),
    ("D3-D5", "3 套小红书种草发布", "7 天 30 个留资", "P0"),
    ("D5-D7", "公众号 + 1 个微信群", "群 ≥ 50 人", "P0"),
    ("D8-D10", "最小闭环：用户加群→询单→兑换码→调用", "10 笔真实付费", "P0"),
    ("D11-D12", "上游账号+兑换码生成系统", "自动化率≥50%", "P1"),
    ("D13", "14 天数据复盘：转化漏斗", "决定走保守/中性", "P0"),
    ("D14", "go/no-go：三人 + 律师签字", "进入下一阶段或回炉", "P0"),
]

# ============================================================
# 3. DATA LAYER
# ============================================================
def get_conn():
    return sqlite3.connect(DB_PATH)

def init_db():
    conn = get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE,
            description TEXT,
            created_at TEXT,
            assumptions TEXT,
            kind TEXT DEFAULT 'user'
        )
    """)
    conn.commit()
    cnt = conn.execute("SELECT COUNT(*) FROM versions").fetchone()[0]
    if cnt == 0:
        for v in SEED_VERSIONS:
            conn.execute(
                "INSERT INTO versions (name, description, created_at, assumptions, kind) VALUES (?, ?, ?, ?, ?)",
                (v["name"], v["description"], datetime.now().isoformat(),
                 json.dumps(v["assumptions"], ensure_ascii=False), v["kind"])
            )
        conn.commit()
    conn.close()

def list_versions():
    conn = get_conn()
    rows = conn.execute(
        "SELECT name, description, created_at, kind FROM versions ORDER BY kind DESC, created_at DESC"
    ).fetchall()
    conn.close()
    return rows

def load_version(name):
    conn = get_conn()
    row = conn.execute("SELECT assumptions, description, kind FROM versions WHERE name = ?", (name,)).fetchone()
    conn.close()
    if not row:
        return None
    return {"assumptions": json.loads(row[0]), "description": row[1], "kind": row[2]}

def save_version(name, description, assumptions, kind='user'):
    conn = get_conn()
    conn.execute(
        "INSERT OR REPLACE INTO versions (name, description, created_at, assumptions, kind) VALUES (?, ?, ?, ?, ?)",
        (name, description, datetime.now().isoformat(),
         json.dumps(assumptions, ensure_ascii=False), kind)
    )
    conn.commit()
    conn.close()

def delete_version(name):
    conn = get_conn()
    conn.execute("DELETE FROM versions WHERE name = ? AND kind = 'user'", (name,))
    conn.commit()
    conn.close()

# ============================================================
# 4. COMPUTE
# ============================================================
def compute_bp_6month(a, acq_per_new=0.0):
    """BP v0.3 启动 + 6 月现金流；acq_per_new=单新增付费获客成本(来自漏斗CAC,默认0)"""
    rows = []
    cumulative = -a['启动投入']
    rows.append({'月': 'M0', '新增': 0, '复购': 0, '活跃': 0,
                 '毛收入': 0, '净收入': 0, '上游': 0, '获客费': 0,
                 '月净': -a['启动投入'], '累计': cumulative})
    active_last = 0
    for m in range(6):
        new = a['新增'][m]
        ret = round(active_last * a['留存率'])
        active = new + ret
        revenue = new * a['首充'] + ret * a['复购']
        net_rev = revenue * (1 - a['退款率']) * (1 - a['平台费'])
        upstream = revenue * a['成本率']
        acq = new * acq_per_new                      # 真实获客费 = 当月新增 × 漏斗 CAC
        net = net_rev - upstream - a['月固定'] - acq
        cumulative += net
        active_last = active
        rows.append({'月': f'M{m+1}', '新增': new, '复购': ret, '活跃': active,
                     '毛收入': round(revenue), '净收入': round(net_rev),
                     '上游': round(upstream), '获客费': round(acq), '月净': round(net),
                     '累计': round(cumulative)})
    return pd.DataFrame(rows)


def get_cac_unit():
    """单新增付费获客成本：用户规模 Tab 漏斗累计获客费 / 累计新付费（与规模无关）"""
    us_eff = st.session_state.get("us_effective")
    if us_eff is not None and "获客费" in us_eff["df"].columns and us_eff["df"]["新付费"].sum() > 0:
        udf = us_eff["df"]
        return udf["获客费"].sum() / udf["新付费"].sum()
    return 0.0

def compute_single_pnl(a):
    """飞书单 PNL 模型"""
    paid = a['注册用户数'] * a['付费转化率']
    rev = paid * a['ARPPU']
    cost = rev * a['模型成本率']
    pay = rev * a['支付费率']
    refund = rev * a['风控损耗率']
    op_gross = rev - cost - pay - a['云成本'] - a['客服成本'] - refund
    net = op_gross - a['人力'] - a['法务'] - a['获客'] - a.get('账号池月损失', 0)
    return {
        '付费用户数': round(paid),
        '月收入': round(rev),
        '模型成本': round(cost),
        '支付手续费': round(pay),
        '风控损耗': round(refund),
        '云+客服': a['云成本'] + a['客服成本'],
        '运营毛利': round(op_gross),
        '月净利': round(net),
        '毛利率': op_gross / rev if rev else 0,
        '净利率': net / rev if rev else 0,
        '年净利': round(net * 12),
    }

def compute_b2b_b2d(a):
    """B2B + B2D 混合模型"""
    dev = a['开发者充值']
    team = a['Team客户数'] * a['Team单价']
    ent = a['企业客户数'] * a['企业月均']
    priv = a['私有化折月']
    total = dev + team + ent + priv
    cost = total * a['模型成本率']
    net = total - cost - a['其他运营'] - a['人力']
    return {
        '开发者收入': dev,
        'Team 套餐收入': team,
        '企业收入': ent,
        '私有化收入': priv,
        '总月收入': total,
        '模型成本': round(cost),
        '其他运营': a['其他运营'],
        '人力': a['人力'],
        '月净利': round(net),
        '净利率': net / total if total else 0,
        '年净利': round(net * 12),
    }


# ============================================================
# 4b. 用户规模测算（2C 漏斗）+ 产品订阅
# ============================================================
USER_SCALE_2C_PRESETS = {
    "保守": {
        "channels": [
            {"渠道": "私域(微信群/朋友圈)", "月Leads": 500, "Lead→注册%": 45.0, "注册→付费%": 10.0, "单Lead成本¥": 3.0},
            {"渠道": "小红书", "月Leads": 600, "Lead→注册%": 22.0, "注册→付费%": 6.0, "单Lead成本¥": 9.0},
            {"渠道": "抖音/视频号", "月Leads": 500, "Lead→注册%": 15.0, "注册→付费%": 5.0, "单Lead成本¥": 12.0},
            {"渠道": "自然/SEO/口碑", "月Leads": 150, "Lead→注册%": 55.0, "注册→付费%": 14.0, "单Lead成本¥": 2.0},
        ],
        "Leads月增长%": 10.0, "新客次月留存%": 35.0, "老客留存%": 70.0,
        "召回用户留存%": 45.0, "流失池召回%": 5.0, "初始流失池": 0, "月数": 6,
    },
    "中性": {
        # D 方案默认（2026-06 调优）：抖音砍半 + 私域/自然加码 → CAC ¥184→¥82，进绿区
        "channels": [
            {"渠道": "私域(微信群/朋友圈)", "月Leads": 1500, "Lead→注册%": 45.0, "注册→付费%": 13.0, "单Lead成本¥": 2.0},
            {"渠道": "小红书", "月Leads": 1200, "Lead→注册%": 25.0, "注册→付费%": 9.0, "单Lead成本¥": 5.5},
            {"渠道": "抖音/视频号", "月Leads": 700, "Lead→注册%": 18.0, "注册→付费%": 6.0, "单Lead成本¥": 7.0},
            {"渠道": "自然/SEO/口碑", "月Leads": 800, "Lead→注册%": 55.0, "注册→付费%": 16.0, "单Lead成本¥": 1.5},
        ],
        "Leads月增长%": 20.0, "新客次月留存%": 42.0, "老客留存%": 78.0,
        "召回用户留存%": 52.0, "流失池召回%": 10.0, "初始流失池": 0, "月数": 6,
    },
    "乐观": {
        "channels": [
            {"渠道": "私域(微信群/朋友圈)", "月Leads": 1500, "Lead→注册%": 50.0, "注册→付费%": 15.0, "单Lead成本¥": 1.5},
            {"渠道": "小红书", "月Leads": 3000, "Lead→注册%": 28.0, "注册→付费%": 10.0, "单Lead成本¥": 5.0},
            {"渠道": "抖音/视频号", "月Leads": 4000, "Lead→注册%": 20.0, "注册→付费%": 8.0, "单Lead成本¥": 6.0},
            {"渠道": "自然/SEO/口碑", "月Leads": 1000, "Lead→注册%": 60.0, "注册→付费%": 18.0, "单Lead成本¥": 1.0},
        ],
        "Leads月增长%": 30.0, "新客次月留存%": 45.0, "老客留存%": 82.0,
        "召回用户留存%": 55.0, "流失池召回%": 10.0, "初始流失池": 0, "月数": 6,
    },
}


def _safe_float(x):
    try:
        v = float(x)
        return 0.0 if v != v else v  # NaN → 0
    except (TypeError, ValueError):
        return 0.0


def compute_user_scale_2c(channels, leads_growth, ret_new, ret_old, ret_recall,
                          recall_rate, init_churn_pool=0, months=6):
    """
    2C 用户规模月度状态机：
    - 拉新：各渠道 leads → 注册 → 新付费
    - 留存：上月 新客/老客/召回 各自不同留存率 → 本月留存老客
    - 流失召回：历史流失池 × 召回率 → 本月召回；未留存的进流失池
    """
    rows = []
    churn_pool = float(init_churn_pool)
    N_prev = O_prev = R_prev = 0.0
    # 入参率均为百分数(0-100)，内部转小数
    g = leads_growth / 100.0
    rn, ro, rr = ret_new / 100.0, ret_old / 100.0, ret_recall / 100.0
    rec = recall_rate / 100.0
    for m in range(int(months)):
        gf = (1 + g) ** m
        total_leads = total_reg = new_pay = acq_cost = 0.0
        for ch in channels:
            leads = _safe_float(ch.get("月Leads", 0)) * gf
            reg = leads * _safe_float(ch.get("Lead→注册%", 0)) / 100.0
            pay = reg * _safe_float(ch.get("注册→付费%", 0)) / 100.0
            total_leads += leads
            total_reg += reg
            new_pay += pay
            acq_cost += leads * _safe_float(ch.get("单Lead成本¥", 0))
        N_m = new_pay
        R_m = churn_pool * rec                                  # 召回（基于上月末流失池）
        O_m = N_prev * rn + O_prev * ro + R_prev * rr            # 本月留存老客
        churn_m = N_prev * (1 - rn) + O_prev * (1 - ro) + R_prev * (1 - rr)
        churn_pool = max(0.0, churn_pool - R_m + churn_m)
        active = N_m + O_m + R_m
        rows.append({
            "月": f"M{m+1}",
            "Leads": round(total_leads),
            "新注册": round(total_reg),
            "新付费": round(N_m),
            "留存老客": round(O_m),
            "召回": round(R_m),
            "活跃付费": round(active),
            "获客费": round(acq_cost),
            "当月CAC": round(acq_cost / N_m) if N_m else 0,
            "月末流失池": round(churn_pool),
        })
        N_prev, O_prev, R_prev = N_m, O_m, R_m
    return pd.DataFrame(rows)


def topdown_user_ceiling(a):
    """从财务版本倒推 2C 用户规模上限（对照线）"""
    model = a.get("model")
    if model == "bp_6month":
        df = compute_bp_6month(a)
        paid = int(df['活跃'].iloc[-1])
        reg = int(paid / 0.08) if paid else 0
        return {"目标活跃付费": paid, "目标注册(倒推)": reg,
                "源": "BP 末月活跃付费", "is_b2b": False, "付费率假设": 0.08}
    if model == "single_pnl":
        reg = int(a.get("注册用户数", 0))
        paid = int(reg * a.get("付费转化率", 0))
        return {"目标活跃付费": paid, "目标注册": reg,
                "源": "单PNL 注册×转化", "is_b2b": False, "付费率假设": a.get("付费转化率", 0)}
    return {"目标活跃付费": None, "目标注册": None,
            "源": "B2B 版本无 2C 口径", "is_b2b": True, "付费率假设": None}


# 产品订阅（默认月付，USD 锚定）
SUBSCRIPTION_DEFAULT = [
    {"包名": "Free 体验", "月价$": 0.0,  "名义额度$": 1.5,  "席位": 1, "利用率%": 0.90,
     "等效调用量(混合均价)": "~3M tok DeepSeek / 试用", "适合": "试用、引流"},
    {"包名": "Starter",  "月价$": 9.9,  "名义额度$": 8.0,  "席位": 1, "利用率%": 0.65,
     "等效调用量(混合均价)": "~16M tok DeepSeek / ~0.5M Claude", "适合": "个人开发者"},
    {"包名": "Pro",      "月价$": 29.0, "名义额度$": 26.0, "席位": 1, "利用率%": 0.70,
     "等效调用量(混合均价)": "~50M tok DeepSeek / ~1.6M Claude", "适合": "重度个人 / 独立开发"},
    {"包名": "Team",     "月价$": 99.0, "名义额度$": 95.0, "席位": 5, "利用率%": 0.72,
     "等效调用量(混合均价)": "~180M tok DeepSeek / ~6M Claude", "适合": "小团队（5 席）"},
]

MARKET_BENCHMARK = [
    {"产品": "Claude (Pro / Max)", "入门": "$20", "进阶": "$100", "高阶/团队": "$200"},
    {"产品": "ChatGPT (Plus / Pro)", "入门": "$20", "进阶": "—", "高阶/团队": "$200"},
    {"产品": "Cursor", "入门": "$20 Pro", "进阶": "—", "高阶/团队": "$40 Business"},
    {"产品": "GitHub Copilot", "入门": "$10", "进阶": "$19 Business", "高阶/团队": "$39 Enterprise"},
    {"产品": "典型 API 中转站", "入门": "按量充值 $5+", "进阶": "$10-50 档", "高阶/团队": "—"},
    {"产品": "OpenRouter", "入门": "纯按量", "进阶": "纯按量", "高阶/团队": "—"},
]


def compute_subscription(plans_df):
    out = plans_df.copy()
    for col in ["月价$", "名义额度$", "利用率%"]:
        out[col] = out[col].apply(_safe_float)
    out["上游成本$"] = (out["名义额度$"] * out["利用率%"]).round(2)
    out["毛利$"] = (out["月价$"] - out["上游成本$"]).round(2)
    out["毛利率"] = out.apply(lambda r: (r["毛利$"] / r["月价$"]) if r["月价$"] > 0 else 0.0, axis=1)
    return out


# ============================================================
# 4c. 成本结构（bottom-up 12 科目 + top-down 红线）
# ============================================================
# 变动成本率（占 TPV）；CNY 基准
# Token 率 32% = D 方案默认（DeepSeek 主路由 + 路由优化 + 缓存命中 ~30%）
COST_VAR_RATES_DEFAULT = {
    "上游Token成本": 0.32,
    "支付结算": 0.03,
    "基础设施变动": 0.01,
    "风控损耗": 0.04,
}
# 固定成本（月绝对值，CNY）—— 含中转站特有的账号池运维
COST_FIXED_DEFAULT = {
    "人力(合伙人零薪)": 0,
    "基础设施固定": 300,
    "合规法务": 500,
    "行政": 200,
    "账号池运维(中转站)": 1000,
}
# 中转站特有变动率（占 TPV）
COST_SPECIAL_DEFAULT = {"上游预充值占款率": 0.005, "断供准备金率": 0.05}
# Top-down 红线
COST_REDLINES_DEFAULT = {
    "目标毛利率": 0.40, "Token成本率上限": 0.40,
    "支付风控率上限": 0.08, "固定成本率上限": 0.30, "目标净利率": 0.15,
}


def get_tpv_series(a, months=6):
    """从财务版本取 6 个月 TPV（= 月充值流水 GMV）"""
    model = a.get("model")
    if model == "bp_6month":
        df = compute_bp_6month(a)
        return [float(x) for x in df['毛收入'].tolist()[1:]], "BP 月充值流水(毛收入)"
    if model == "single_pnl":
        r = compute_single_pnl(a)
        return [float(r['月收入'])] * months, "单PNL 月收入(6 月持平展开)"
    if model == "b2b_b2d":
        r = compute_b2b_b2d(a)
        return [float(r['总月收入'])] * months, "B2B 总月收入(6 月持平展开)"
    return [0.0] * months, "未知模型"


def get_users_series(a):
    """取末月 (活跃付费, 新增付费)；不可用返回 (None, None)"""
    model = a.get("model")
    if model == "bp_6month":
        df = compute_bp_6month(a)
        return int(df['活跃'].iloc[-1]), int(df['新增'].iloc[-1])
    if model == "single_pnl":
        r = compute_single_pnl(a)
        return int(r['付费用户数']), int(r['付费用户数'])
    return None, None


def get_new_paid_series(a, months):
    """每月新增付费用户序列（把漏斗 CAC 单位成本换算成 BP 规模获客费）"""
    model = a.get("model")
    if model == "bp_6month":
        df = compute_bp_6month(a)
        return [float(x) for x in df['新增'].tolist()[1:]]
    if model == "single_pnl":
        r = compute_single_pnl(a)
        return [float(r['付费用户数'])] + [0.0] * (months - 1)
    return [0.0] * months


def compute_cost_model(tpv_list, var_rates, fixed_items, occupy_rate, reserve_rate, fixed_growth=0.0, acq_cost_list=None):
    """6 个月成本演化：变动成本=率×TPV，固定成本=绝对值×增长"""
    fixed_base = sum(_safe_float(v) for v in fixed_items.values())
    rows = []
    for i, tpv in enumerate(tpv_list):
        comp = {k: tpv * _safe_float(v) for k, v in var_rates.items()}
        occupy = tpv * occupy_rate
        reserve = tpv * reserve_rate
        variable = sum(comp.values()) + occupy + reserve
        acq = _safe_float(acq_cost_list[i]) if acq_cost_list and i < len(acq_cost_list) else 0.0
        fixed_other = fixed_base * ((1 + fixed_growth) ** i)
        fixed = fixed_other + acq
        gross = tpv - variable
        net = gross - fixed
        token = sum(v for k, v in comp.items() if "Token" in str(k))
        pay_risk = sum(v for k, v in comp.items() if ("支付" in str(k) or "风控" in str(k)))
        row = {"月": f"M{i+1}", "TPV": round(tpv)}
        for k, v in comp.items():
            row[k] = round(v)
        row.update({
            "预充占款": round(occupy), "准备金": round(reserve),
            "获客费": round(acq), "其他固定": round(fixed_other),
            "变动成本": round(variable), "固定成本": round(fixed), "总成本": round(variable + fixed),
            "毛利": round(gross), "净利": round(net),
            "毛利率": gross / tpv if tpv else 0, "净利率": net / tpv if tpv else 0,
            "Token率": token / tpv if tpv else 0,
            "支付风控率": pay_risk / tpv if tpv else 0,
            "变动率": variable / tpv if tpv else 0, "固定率": fixed / tpv if tpv else 0,
        })
        rows.append(row)
    return pd.DataFrame(rows)


# ============================================================
# 5. SIDEBAR
# ============================================================
def render_sidebar():
    with st.sidebar:
        st.markdown("## 🚀 AI Gateway BP")
        st.caption("v0.3 · 动态可视化 · 多版本对比")

        st.divider()
        st.markdown("### 💱 展示货币")
        fx = load_rates_cached()
        st.session_state["fx_rates"] = fx["rates"]
        if "display_currency" not in st.session_state:
            st.session_state["display_currency"] = "USD"
        cur = st.selectbox(
            "测算结果展示币种（底层基准 = CNY）",
            exchange.CURRENCY_ORDER,
            format_func=lambda c: f"{exchange.CURRENCIES[c]['symbol']} {c} · {exchange.CURRENCIES[c]['name']}",
            key="display_currency",
        )
        st.caption("💡 " + exchange.rate_caption(cur, fx))
        if st.button("🔄 刷新汇率", width='stretch', help="强制重新拉取本月月初汇率"):
            load_rates_cached.clear()
            st.rerun()

        st.divider()
        st.markdown("### 📂 版本选择")
        versions = list_versions()
        version_names = [v[0] for v in versions]

        # 默认选 BP 中性
        default_idx = next((i for i, n in enumerate(version_names) if n == "BP_v0.3_启动6月_中性"), 0)
        selected = st.selectbox("当前版本", version_names, index=default_idx, key="version_selector")
        meta = load_version(selected)

        if meta:
            kind_icon = "🔒" if meta["kind"] == "system" else "✏️"
            st.caption(f"{kind_icon} {meta['description']}")

        st.divider()
        st.markdown("### 🔀 多版本对比")
        cmp = st.multiselect(
            "（选择 2-5 个版本叠加在 BP 图表）",
            version_names,
            default=[],
            key="compare_selector",
        )

        st.divider()
        st.markdown("### 🎚️ Key Assumptions")
        st.caption("拖动实时重算（💴 参数按 CNY 录入，结果按上方所选币种展示；不会自动保存）")
        a = deepcopy(meta["assumptions"]) if meta else {}
        model = a.get("model", "unknown")

        if model == "bp_6month":
            render_bp_sliders(a)
        elif model == "single_pnl":
            render_single_pnl_sliders(a)
        elif model == "b2b_b2d":
            render_b2b_sliders(a)
        else:
            st.warning(f"未知模型类型: {model}")

        st.divider()
        st.markdown("### 💾 保存")
        with st.form("save_form", clear_on_submit=True):
            new_name = st.text_input("新版本名", value=f"{selected}_我的调整")
            new_desc = st.text_area("描述", value="基于上述参数的调整", height=68)
            if st.form_submit_button("💾 保存为新版本", width='stretch'):
                if new_name and new_name not in version_names:
                    save_version(new_name, new_desc, a)
                    st.success(f"✅ 已保存为 `{new_name}`")
                    st.rerun()
                elif new_name in version_names:
                    st.error("版本名已存在")
                else:
                    st.error("请输入版本名")

        if meta and meta["kind"] == "user":
            if st.button("🗑️ 删除当前版本", width='stretch'):
                delete_version(selected)
                st.success(f"已删除 `{selected}`")
                st.rerun()

        st.divider()
        with st.expander("🔄 飞书同步", expanded=False):
            st.caption("从飞书表格拉最新数据 / 回写当前版本")
            st.button("📥 从飞书拉最新", width='stretch', disabled=True,
                      help="等 sheets:read scope 配置完成（已有）")
            st.button("📤 回写当前版本到飞书", width='stretch', disabled=True,
                      help="等 sheets:spreadsheet write scope 配置完成")
            st.caption("⚠️ 写权限未授予，回写功能 disabled")

        return selected, a, cmp

def render_bp_sliders(a):
    with st.expander("💰 启动 & 月固定", expanded=True):
        a['启动投入'] = st.number_input("启动投入 ¥", min_value=0, max_value=100000,
                                       value=int(a.get('启动投入', 12000)), step=500)
        a['月固定'] = st.number_input("月固定成本 ¥", min_value=0, max_value=50000,
                                     value=int(a.get('月固定', 6400)), step=200)

    with st.expander("👥 用户增长（M1-M6 新增付费）", expanded=True):
        new_list = a.get('新增', [80, 140, 230, 340, 470, 620])
        for i in range(6):
            new_list[i] = st.slider(f"M{i+1} 新增付费",
                                    min_value=0, max_value=5000,
                                    value=int(new_list[i]), step=10, key=f"new_{i}")
        a['新增'] = new_list
        a['留存率'] = st.slider("月留存率", 0.0, 100.0,
                              float(a.get('留存率', 0.78)) * 100, 1.0,
                              format="%.1f%%") / 100.0

    with st.expander("💵 客单价（ARPPU）", expanded=True):
        a['首充'] = st.number_input("首充 ARPPU ¥", min_value=0, max_value=500,
                                  value=int(a.get('首充', 60)), step=5)
        a['复购'] = st.number_input("复购 ARPPU ¥", min_value=0, max_value=1000,
                                  value=int(a.get('复购', 90)), step=5)

    with st.expander("💸 成本 & 损耗", expanded=False):
        a['成本率'] = st.slider("模型成本率", 0.0, 100.0,
                              float(a.get('成本率', 0.40)) * 100, 1.0,
                              format="%.1f%%") / 100.0
        a['平台费'] = st.slider("平台 + 支付费率", 0.0, 10.0,
                              float(a.get('平台费', 0.03)) * 100, 0.1,
                              format="%.1f%%") / 100.0
        a['退款率'] = st.slider("退款率", 0.0, 20.0,
                              float(a.get('退款率', 0.05)) * 100, 0.5,
                              format="%.1f%%") / 100.0

    with st.expander("⚙️ v0.2 新增（倍率 & 准备金）", expanded=False):
        a['倍率系数'] = st.slider("计费倍率系数", 1.0, 2.0,
                              float(a.get('倍率系数', 1.2)), 0.05,
                              help="上游成本 × 倍率 = 卖给用户的单价（建议 ≤ 1.3x）")
        a['准备金率'] = st.slider("准备金率", 0.0, 30.0,
                              float(a.get('准备金率', 0.10)) * 100, 1.0,
                              format="%.1f%%",
                              help="未消耗充值的留存比例，应对账号池断供时退款") / 100.0

def render_single_pnl_sliders(a):
    with st.expander("👥 用户参数", expanded=True):
        a['注册用户数'] = st.number_input("注册用户数（月）", value=int(a.get('注册用户数', 10000)), step=500)
        a['付费转化率'] = st.slider("付费转化率", 0.0, 50.0, float(a.get('付费转化率', 0.08)) * 100, 0.5, format="%.1f%%") / 100.0
        a['ARPPU'] = st.number_input("ARPPU ¥", value=int(a.get('ARPPU', 180)), step=10)

    with st.expander("💸 成本率", expanded=True):
        a['模型成本率'] = st.slider("模型成本率", 0.0, 100.0, float(a.get('模型成本率', 0.35)) * 100, 1.0, format="%.1f%%") / 100.0
        a['支付费率'] = st.slider("支付费率", 0.0, 10.0, float(a.get('支付费率', 0.03)) * 100, 0.1, format="%.1f%%") / 100.0
        a['风控损耗率'] = st.slider("风控损耗率", 0.0, 20.0, float(a.get('风控损耗率', 0.05)) * 100, 0.5, format="%.1f%%") / 100.0

    with st.expander("📦 月固定成本", expanded=True):
        a['云成本'] = st.number_input("云成本 ¥", value=int(a.get('云成本', 15000)), step=1000)
        a['客服成本'] = st.number_input("客服 ¥", value=int(a.get('客服成本', 10000)), step=1000)
        a['人力'] = st.number_input("人力 ¥", value=int(a.get('人力', 180000)), step=5000)
        a['法务'] = st.number_input("法务 ¥", value=int(a.get('法务', 30000)), step=1000)
        a['获客'] = st.number_input("获客 ¥", value=int(a.get('获客', 50000)), step=1000)

    with st.expander("⚙️ v0.2 新增", expanded=False):
        a['倍率系数'] = st.slider("倍率系数", 1.0, 2.0, float(a.get('倍率系数', 1.0)), 0.05)
        a['账号池月损失'] = st.number_input("账号池月损失 ¥", value=int(a.get('账号池月损失', 0)), step=500)

def render_b2b_sliders(a):
    with st.expander("💰 收入", expanded=True):
        a['开发者充值'] = st.number_input("开发者充值 ¥/月", value=int(a.get('开发者充值', 100000)), step=5000)
        a['Team客户数'] = st.number_input("Team 客户数", value=int(a.get('Team客户数', 30)), step=1)
        a['Team单价'] = st.number_input("Team 单价 ¥/月", value=int(a.get('Team单价', 1999)), step=100)
        a['企业客户数'] = st.number_input("企业客户数", value=int(a.get('企业客户数', 5)), step=1)
        a['企业月均'] = st.number_input("企业月均 ¥", value=int(a.get('企业月均', 20000)), step=1000)
        a['私有化折月'] = st.number_input("私有化折月 ¥", value=int(a.get('私有化折月', 30000)), step=5000)

    with st.expander("💸 成本", expanded=True):
        a['模型成本率'] = st.slider("模型成本率", 0.0, 100.0, float(a.get('模型成本率', 0.32)) * 100, 1.0, format="%.1f%%") / 100.0
        a['其他运营'] = st.number_input("其他运营 ¥", value=int(a.get('其他运营', 100000)), step=5000)
        a['人力'] = st.number_input("人力 ¥", value=int(a.get('人力', 250000)), step=10000)

# ============================================================
# 6. TABS
# ============================================================
@st.cache_data(ttl=3600)
def load_rates_cached():
    # 每小时检查；exchange.get_rates 内部按月缓存到 data/rates.json，跨月自动重新拉取（=每月自动刷新）
    return exchange.get_rates()


def _cur():
    return st.session_state.get("display_currency", "USD")


def _conv(v):
    """CNY 基准值 → 当前展示币种数值（用于图表）"""
    rates = st.session_state.get("fx_rates", exchange.FALLBACK_RATES)
    return exchange.convert(v, _cur(), rates)


def fmt_yuan(v):
    """历史命名保留；现已支持多币种：把 CNY 基准值换算并格式化为当前展示币种"""
    rates = st.session_state.get("fx_rates", exchange.FALLBACK_RATES)
    return exchange.fmt_money(v, _cur(), rates)

def render_bp_tab(selected, a, compare):
    model = a.get("model")

    if model == "bp_6month":
        cac_u = get_cac_unit()
        df = compute_bp_6month(a, cac_u)

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("启动投入", fmt_yuan(a['启动投入']))
        breakeven = next((i for i, v in enumerate(df['月净']) if i > 0 and v > 0), None)
        c2.metric("月转正", f"M{breakeven}" if breakeven else "> M6 ❌")
        cum_break = next((i for i, v in enumerate(df['累计']) if i > 0 and v > 0), None)
        c3.metric("累计回本", f"M{cum_break}" if cum_break else "> M6 ❌")
        c4.metric("M6 累计现金", fmt_yuan(df['累计'].iloc[-1]),
                  delta=fmt_yuan(df['月净'].iloc[-1]) + " / 月")

        st.markdown("### 📈 现金流曲线（当前版本）")
        y_net = [_conv(x) for x in df['月净']]
        y_cum = [_conv(x) for x in df['累计']]
        fig = go.Figure()
        fig.add_trace(go.Bar(x=df['月'], y=y_net, name='月净流入',
                             marker_color=['#B0B0B0' if v < 0 else '#006BA2' for v in df['月净']]))
        fig.add_trace(go.Scatter(x=df['月'], y=y_cum, name='累计现金',
                                mode='lines+markers', line=dict(width=3, color='#379A8B')))
        fig.add_hline(y=0, line_dash="dash", line_color="red", opacity=0.5)
        fig.update_layout(height=400, hovermode='x unified',
                          xaxis_title="月份", yaxis_title=f"金额（{_cur()}）",
                          legend=dict(orientation="h", yanchor="bottom", y=1.02))
        st.plotly_chart(fig, use_container_width=True)

        col1, col2 = st.columns([2, 1])
        with col1:
            st.markdown("### 📋 6 个月明细")
            disp = df.copy()
            for c in ['毛收入', '净收入', '上游', '获客费', '月净', '累计']:
                disp[c] = disp[c].apply(fmt_yuan)
            st.dataframe(disp, hide_index=True, width='stretch')
        with col2:
            st.markdown("### 👥 用户增长")
            fig2 = px.area(df, x='月', y=['新增', '复购'],
                          color_discrete_sequence=['#006BA2', '#379A8B'])
            fig2.update_layout(height=300, yaxis_title="付费用户",
                              legend=dict(orientation="h"))
            st.plotly_chart(fig2, use_container_width=True)

        # 毛利率 / 净利率曲线 + 合理性解释
        st.markdown("### 📐 毛利率 / 净利率曲线（按 BP 口径）")
        mdf = df.iloc[1:].copy()
        mdf['毛利率%'] = (mdf['净收入'] - mdf['上游']) / mdf['毛收入'].replace(0, pd.NA) * 100
        mdf['净利率%'] = mdf['月净'] / mdf['毛收入'].replace(0, pd.NA) * 100
        figm = go.Figure()
        figm.add_trace(go.Scatter(x=mdf['月'], y=mdf['毛利率%'], name='毛利率%',
                                  mode='lines+markers', line=dict(color='#379A8B', width=3)))
        figm.add_trace(go.Scatter(x=mdf['月'], y=mdf['净利率%'], name='净利率%',
                                  mode='lines+markers', line=dict(color='#006BA2', width=3)))
        figm.add_hline(y=0, line_dash="dot", line_color="red", opacity=0.4)
        figm.add_hline(y=40, line_dash="dash", line_color="green", opacity=0.35,
                       annotation_text="毛利健康线 40%", annotation_position="bottom right")
        figm.update_layout(height=320, yaxis_title="%", hovermode='x unified',
                           legend=dict(orientation="h", yanchor="bottom", y=1.02))
        st.plotly_chart(figm, use_container_width=True)
        gm = mdf['毛利率%'].iloc[-1]
        nm = mdf['净利率%'].iloc[-1]
        gm = 0 if pd.isna(gm) else gm
        nm = 0 if pd.isna(nm) else nm
        gm_icon = "🟢" if gm >= 40 else ("🟡" if gm >= 20 else "🔴")
        nm_icon = "🟢" if nm >= 15 else ("🟡" if nm >= 0 else "🔴")
        st.caption(f"{gm_icon} 末月毛利率 **{gm:.1f}%**（=收入−上游变动，不含获客）　"
                   f"{nm_icon} 末月净利率 **{nm:.1f}%**（**已含真实获客费**，与「成本结构」Tab 口径一致）。"
                   f"💡 净利率 = 毛利 − 月固定 − 获客费；获客费 = 当月新增 × 漏斗 CAC "
                   f"{fmt_yuan(cac_u)}/付费户（来自「🧮 用户规模」Tab，调渠道结构可降 CAC）。")

        if compare:
            st.divider()
            st.markdown("### 🔀 多版本累计现金对比")
            all_data = []
            for v in [selected] + compare:
                meta = load_version(v)
                if meta and meta["assumptions"].get("model") == "bp_6month":
                    cdf = compute_bp_6month(meta["assumptions"], cac_u)
                    cdf['版本'] = v
                    all_data.append(cdf[['月', '累计', '月净', '版本']])
            if all_data:
                cdf = pd.concat(all_data)
                cdf['累计'] = cdf['累计'].apply(_conv)
                fig3 = px.line(cdf, x='月', y='累计', color='版本', markers=True,
                              title="累计现金对比")
                fig3.add_hline(y=0, line_dash="dash", line_color="red", opacity=0.5)
                fig3.update_layout(height=400, yaxis_title=f"累计现金（{_cur()}）")
                st.plotly_chart(fig3, use_container_width=True)

                # 关键指标对比表
                summary = []
                for v in [selected] + compare:
                    meta = load_version(v)
                    if meta and meta["assumptions"].get("model") == "bp_6month":
                        cdf = compute_bp_6month(meta["assumptions"], cac_u)
                        bk = next((i for i, x in enumerate(cdf['月净']) if i > 0 and x > 0), None)
                        cbk = next((i for i, x in enumerate(cdf['累计']) if i > 0 and x > 0), None)
                        summary.append({
                            "版本": v,
                            "启动投入": fmt_yuan(meta["assumptions"]['启动投入']),
                            "月转正": f"M{bk}" if bk else ">M6",
                            "累计回本": f"M{cbk}" if cbk else ">M6",
                            "M6 月净": fmt_yuan(cdf['月净'].iloc[-1]),
                            "M6 累计": fmt_yuan(cdf['累计'].iloc[-1]),
                            "M6 活跃": int(cdf['活跃'].iloc[-1]),
                        })
                st.dataframe(pd.DataFrame(summary), hide_index=True, width='stretch')

    elif model == "single_pnl":
        r = compute_single_pnl(a)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("月收入", fmt_yuan(r['月收入']))
        c2.metric("运营毛利", fmt_yuan(r['运营毛利']), delta=f"{r['毛利率']*100:.1f}%")
        c3.metric("月净利", fmt_yuan(r['月净利']),
                  delta=f"{r['净利率']*100:.1f}%",
                  delta_color="normal" if r['净利率'] > 0 else "inverse")
        c4.metric("年净利", fmt_yuan(r['年净利']))

        st.markdown("### 💸 月度收入 → 成本 → 净利 瀑布图")
        fig = go.Figure(go.Waterfall(
            orientation="v",
            measure=["relative", "relative", "relative", "relative", "relative", "relative", "relative", "relative", "relative", "total"],
            x=["月收入", "-模型成本", "-支付", "-风控损耗", "-云", "-客服", "-人力", "-法务", "-获客", "净利"],
            y=[_conv(r['月收入']), -_conv(r['模型成本']), -_conv(r['支付手续费']), -_conv(r['风控损耗']),
               -_conv(a['云成本']), -_conv(a['客服成本']), -_conv(a['人力']), -_conv(a['法务']), -_conv(a['获客']), 0],
            connector={"line": {"color": "rgb(63, 63, 63)"}},
            increasing={"marker": {"color": "#10b981"}},
            decreasing={"marker": {"color": "#ef4444"}},
            totals={"marker": {"color": "#3b82f6"}},
        ))
        fig.update_layout(height=450, showlegend=False, yaxis_title=f"金额（{_cur()}）")
        st.plotly_chart(fig, use_container_width=True)

        st.markdown("### 📊 各项数字")
        df = pd.DataFrame([
            {"项": k, "值": (
                fmt_yuan(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and '率' not in k and '数' not in k
                else (f"{v*100:.1f}%" if isinstance(v, float) and abs(v) < 1
                      else (f"{v:,}" if isinstance(v, (int, float)) and not isinstance(v, bool) else v)))}
            for k, v in r.items()
        ])
        st.dataframe(df, hide_index=True, width='stretch')

    elif model == "b2b_b2d":
        r = compute_b2b_b2d(a)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("总月收入", fmt_yuan(r['总月收入']))
        c2.metric("企业收入占比", f"{r['企业收入']/r['总月收入']*100:.1f}%" if r['总月收入'] else "0%")
        c3.metric("月净利", fmt_yuan(r['月净利']),
                  delta=f"{r['净利率']*100:.1f}%",
                  delta_color="normal" if r['净利率'] > 0 else "inverse")
        c4.metric("年净利", fmt_yuan(r['年净利']))

        st.markdown("### 🥧 收入构成")
        rev_df = pd.DataFrame([
            {"来源": "开发者充值", "金额": _conv(r['开发者收入'])},
            {"来源": "Team 套餐", "金额": _conv(r['Team 套餐收入'])},
            {"来源": "企业收入", "金额": _conv(r['企业收入'])},
            {"来源": "私有化", "金额": _conv(r['私有化收入'])},
        ])
        col1, col2 = st.columns(2)
        with col1:
            fig = px.pie(rev_df, values='金额', names='来源', hole=0.45,
                        color_discrete_sequence=ECON_COLORS)
            fig.update_layout(height=350, title=f"收入构成（{_cur()}）")
            st.plotly_chart(fig, use_container_width=True)
        with col2:
            cost_df = pd.DataFrame([
                {"项": "模型成本", "金额": _conv(r['模型成本'])},
                {"项": "其他运营", "金额": _conv(r['其他运营'])},
                {"项": "人力", "金额": _conv(r['人力'])},
                {"项": "月净利", "金额": _conv(r['月净利'])},
            ])
            fig = px.bar(cost_df, x='项', y='金额',
                        color='项',
                        color_discrete_sequence=['#ef4444', '#EBB434', '#8b5cf6', '#379A8B'])
            fig.update_layout(height=350, showlegend=False, yaxis_title=f"金额（{_cur()}）")
            st.plotly_chart(fig, use_container_width=True)

def render_team_tab():
    st.markdown("### 👥 团队角色与缺口")
    df = pd.DataFrame(TEAM_ROLES)
    st.dataframe(df, hide_index=True, width='stretch')

    st.markdown("### 🥧 股权分配方案对比")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### 方案 A（保留 CTO 期权）")
        df_a = pd.DataFrame(list(EQUITY_PLAN_A.items()), columns=['角色', '%'])
        fig = px.pie(df_a, values='%', names='角色', hole=0.4,
                    color_discrete_sequence=ECON_COLORS)
        fig.update_layout(height=400)
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(df_a, hide_index=True, width='stretch')
    with c2:
        st.markdown("#### 方案 B（四核心合伙人）")
        df_b = pd.DataFrame(list(EQUITY_PLAN_B.items()), columns=['角色', '%'])
        fig = px.pie(df_b, values='%', names='角色', hole=0.4,
                    color_discrete_sequence=ECON_COLORS)
        fig.update_layout(height=400)
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(df_b, hide_index=True, width='stretch')

    st.markdown("### 📜 Vesting 条款")
    vesting = pd.DataFrame([
        ("归属期", "4 年"),
        ("Cliff", "1 年"),
        ("归属节奏", "每月或每季度"),
        ("离职处理", "未归属部分公司回收"),
        ("重大过错", "可低价回购"),
        ("保密协议", "必须签"),
        ("竞业限制", "核心合伙人建议设置"),
        ("重大事项决策", "2/3 或 3/4 通过"),
    ], columns=['条款', '建议'])
    st.dataframe(vesting, hide_index=True, width='stretch')

def render_compliance_tab():
    st.markdown("### ⚖️ 合规 Checklist")
    df = pd.DataFrame(COMPLIANCE_ITEMS)
    st.dataframe(df, hide_index=True, width='stretch', height=600)

    st.markdown("### 🔥 风险矩阵")
    df_r = pd.DataFrame(RISK_MATRIX)

    # 颜色映射
    def color_level(v):
        return {
            "极高": "background-color: #fecaca",
            "高":   "background-color: #fed7aa",
            "中高": "background-color: #fde68a",
            "中":   "background-color: #d9f99d",
            "低":   "background-color: #bbf7d0",
        }.get(v, "")
    st.dataframe(
        df_r.style.map(color_level, subset=["等级"]),
        hide_index=True, width='stretch', height=500
    )

    st.markdown("### 💡 灰度 vs 合规 财务对比")
    cmp_df = pd.DataFrame([
        {"参数": "综合税负", "合规版（个体户）": "0-2%", "灰度版（私域+KYC）": "0%", "差异": "灰度短期 +2pp 毛利"},
        {"参数": "风险准备金", "合规版（个体户）": "5%（退款）", "灰度版（私域+KYC）": "15-25%", "差异": "灰度长期 -15pp 净利"},
        {"参数": "平台扣点", "合规版（个体户）": "拼多多 0.6%", "灰度版（私域+KYC）": "闲鱼+个微+KYC 租金", "差异": "灰度月固定 +¥2-5k"},
        {"参数": "出事后净损失", "合规版（个体户）": "¥0", "灰度版（私域+KYC）": "历史营收 × (税+5×罚款) + 刑责", "差异": "灰度尾部风险无上限"},
    ])
    st.dataframe(cmp_df, hide_index=True, width='stretch')
    st.info("**结论**：灰度版表面省 2pp 税，扣完 KYC 租金 + 准备金，净利反而少 ¥5 万 / 半年。")

def render_product_tech_tab():
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("### 📦 产品 Checklist")
        df = pd.DataFrame(PRODUCT_CHECKLIST, columns=['模块', '功能', 'MVP必须', '优先级'])
        st.dataframe(df, hide_index=True, width='stretch', height=600)
    with c2:
        st.markdown("### 🔧 技术 Checklist")
        df = pd.DataFrame(TECH_CHECKLIST, columns=['模块', '技术项', 'MVP必须', '优先级'])
        st.dataframe(df, hide_index=True, width='stretch', height=600)

    st.markdown("### 🏗️ 9 层架构（v0.1 提案）")
    st.markdown("""
| 层 | 模块 | 主 Owner | Phase 1 状态 |
|---|---|---|---|
| 9 | 业务模板层（跨境/出海/客服）| 产品 | V2 |
| 8 | 管理后台层 | 前端+数据 | 部分缺口 |
| 7 | 数据层（ClickHouse/PG/Redis）| 数仓合伙人 | ✅ |
| 6 | 风控层（设备指纹/行为/异常）| 安全/CTO | 🔴 缺口 |
| 5 | 计费层（倍率/扣费/余额/兑换码）| 数仓合伙人 | ✅ |
| 4 | 计量层（tokenizer/usage 解析）| 数仓合伙人 | ✅ |
| 3 | 路由层（model→provider/账号池）| CTO | 🔴 缺口 |
| 2 | 适配层（OpenAI/DeepSeek/Kimi）| CTO | 🔴 缺口 |
| 1 | 接入层（HTTP/SSE/鉴权）| CTO | 🔴 缺口 |
""")

def render_roadmap_tab():
    st.markdown("### 🗺️ 12 个月里程碑")
    df = pd.DataFrame(ROADMAP, columns=['阶段', '时间', '核心目标', '关键产出', '验收标准'])
    st.dataframe(df, hide_index=True, width='stretch')

    st.markdown("### 📅 14 天行动计划（v0.3 替换版）")
    df2 = pd.DataFrame(ACTION_14DAYS, columns=['Day', '任务', '验收', '优先级'])
    st.dataframe(df2, hide_index=True, width='stretch')

    st.markdown("### 🎯 Gantt 视图")
    gantt_data = []
    base_week = 0
    duration_map = {"立项期": 2, "规划期": 2, "MVP开发": 4, "内测期": 4,
                   "商业验证": 12, "企业化": 12, "规模化": 12, "融资/扩张": 12}
    for stage, time, goal, output, accept in ROADMAP:
        w = duration_map.get(stage, 4)
        gantt_data.append({
            "阶段": stage, "开始周": base_week, "结束周": base_week + w,
            "时长": w, "目标": goal,
        })
        base_week += w
    gdf = pd.DataFrame(gantt_data)
    fig = px.bar(gdf, x="时长", y="阶段", orientation='h', text="目标",
                 color="阶段", color_discrete_sequence=ECON_COLORS)
    fig.update_layout(height=400, xaxis_title="周",
                     yaxis={'categoryorder': 'array', 'categoryarray': [r[0] for r in ROADMAP][::-1]})
    st.plotly_chart(fig, use_container_width=True)

def render_user_scale_tab(selected, a):
    st.markdown("## 🧮 用户规模测算")
    st.caption("Top-down 上限来自当前财务版本；Bottom-up 漏斗可自定义编辑、实时重算")

    seg = st.radio("用户类型", ["2C 个人 / 小团队", "2B 企业（slot 预留）"],
                   horizontal=True, key="user_scale_seg")

    if "2B" in seg:
        st.info("🚧 **2B 用户规模测算 — slot 预留，待 Phase 2 开发**")
        st.markdown("""
**规划中的 2B 漏斗（与 2C 的差异）：**

| 维度 | 2C（已做） | 2B（待做） |
|---|---|---|
| 获客单位 | leads（个人）| 线索 / 商机（公司）|
| 漏斗 | Lead→注册→付费 | MQL→SQL→商机→POC→签约 |
| 周期 | 当月转化 | 1-3 个月销售周期 |
| 客户分层 | 单一 | Team / 企业 / 私有化 |
| 留存口径 | 复购率 | NRR / logo churn |
| 单价 | $10-100/月 | $1k-50k/月 + 年签 |

→ 2B 收入测算暂用「📊 BP 概览」里的 **B2B+B2D** 版本。
        """)
        return

    # ===== 2C =====
    ceil = topdown_user_ceiling(a)
    st.markdown(f"### 🎯 Top-down 上限（财务版本：`{selected}`）")
    ceil_active = None
    if ceil["is_b2b"]:
        st.warning(f"当前财务版本是 B2B 口径（{ceil['源']}），无 2C 用户上限。下方 Bottom-up 仍可独立测算。")
    else:
        reg_key = "目标注册" if "目标注册" in ceil else "目标注册(倒推)"
        c1, c2, c3 = st.columns(3)
        c1.metric("目标活跃付费用户", f"{ceil['目标活跃付费']:,}")
        c2.metric("目标注册用户", f"{ceil[reg_key]:,}")
        c3.metric("付费率假设", f"{ceil['付费率假设']*100:.1f}%")
        st.caption(f"来源：{ceil['源']}（作为 bottom-up 漏斗的对照上限）")
        ceil_active = ceil['目标活跃付费']

    st.divider()
    st.markdown("### 🎚️ Bottom-up 漏斗参数（可编辑，实时重算）")
    base = st.selectbox("参数基底场景", ["中性", "保守", "乐观"], key="us_base")
    preset = USER_SCALE_2C_PRESETS[base]

    st.markdown("**① 拉新：分渠道 Leads → 注册 → 新付费**（双击单元格可改；表尾可增删渠道）")
    ch_df = pd.DataFrame(preset["channels"])
    edited = st.data_editor(
        ch_df, num_rows="dynamic", width='stretch', key=f"ch_editor_{base}",
        column_config={
            "渠道": st.column_config.TextColumn("渠道", width="medium"),
            "月Leads": st.column_config.NumberColumn("月Leads(M1)", min_value=0, step=50),
            "Lead→注册%": st.column_config.NumberColumn("Lead→注册", min_value=0.0, max_value=100.0, step=1.0, format="%.1f%%"),
            "注册→付费%": st.column_config.NumberColumn("注册→付费", min_value=0.0, max_value=100.0, step=1.0, format="%.1f%%"),
            "单Lead成本¥": st.column_config.NumberColumn("单Lead成本¥(CPL)", min_value=0.0, step=0.5, format="%.1f"),
        },
    )

    colA, colB = st.columns(2)
    with colA:
        st.markdown("**② 留存（三类用户差异化）**")
        ret_new = st.slider("新客次月留存", 0.0, 100.0, float(preset["新客次月留存%"]), 1.0, format="%.1f%%", key="ret_new")
        ret_old = st.slider("老客留存", 0.0, 100.0, float(preset["老客留存%"]), 1.0, format="%.1f%%", key="ret_old")
        ret_recall = st.slider("召回用户留存", 0.0, 100.0, float(preset["召回用户留存%"]), 1.0, format="%.1f%%", key="ret_recall")
    with colB:
        st.markdown("**③ 拉新增长 & 流失召回**")
        leads_growth = st.slider("Leads 月环比增长", 0.0, 100.0, float(preset["Leads月增长%"]), 1.0, format="%.1f%%", key="us_lg")
        recall_rate = st.slider("流失池月召回率", 0.0, 50.0, float(preset["流失池召回%"]), 1.0, format="%.1f%%", key="us_rr")
        months = st.slider("测算月数", 3, 12, int(preset["月数"]), 1, key="us_months")
        init_pool = st.number_input("初始流失池", min_value=0, value=int(preset["初始流失池"]), step=100, key="us_pool")

    edited = edited.fillna(0)
    channels = edited.to_dict("records")
    df = compute_user_scale_2c(channels, leads_growth, ret_new, ret_old, ret_recall,
                               recall_rate, init_pool, months)

    # 存给成本 Tab 用（获客口径打通：CPL 漏斗 → CAC 单位成本）
    st.session_state["us_effective"] = {"df": df, "base": base}

    st.divider()
    last = df.iloc[-1]
    cac_blended = (df['获客费'].sum() / df['新付费'].sum()) if df['新付费'].sum() else 0
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric(f"M{months} 活跃付费", f"{int(last['活跃付费']):,}")
    k2.metric(f"M{months} Leads", f"{int(last['Leads']):,}")
    k3.metric("累计新付费", f"{int(df['新付费'].sum()):,}")
    k4.metric("混合 CAC", fmt_yuan(cac_blended), help="6 月累计获客费 ÷ 累计新付费（CPL 加权）")
    if ceil_active:
        gap = last['活跃付费'] / ceil_active * 100 if ceil_active else 0
        k5.metric("vs Top-down 上限", f"{gap:.1f}%", help=f"上限 {ceil_active:,}")
    else:
        k5.metric("vs Top-down", "—")

    st.markdown("### 📈 活跃付费用户构成（新付费 / 留存老客 / 召回）")
    fig = go.Figure()
    fig.add_trace(go.Bar(x=df['月'], y=df['新付费'], name='新付费', marker_color='#006BA2'))
    fig.add_trace(go.Bar(x=df['月'], y=df['留存老客'], name='留存老客', marker_color='#379A8B'))
    fig.add_trace(go.Bar(x=df['月'], y=df['召回'], name='召回', marker_color='#EBB434'))
    if ceil_active:
        fig.add_hline(y=ceil_active, line_dash="dash", line_color="red",
                      annotation_text=f"Top-down 上限 {ceil_active:,}", annotation_position="top left")
    fig.update_layout(barmode='stack', height=400, hovermode='x unified',
                      yaxis_title="付费用户数",
                      legend=dict(orientation="h", yanchor="bottom", y=1.02))
    st.plotly_chart(fig, use_container_width=True)

    col1, col2 = st.columns([3, 2])
    with col1:
        st.markdown("### 📋 月度推演明细")
        disp_df = df.copy()
        for _c in ["获客费", "当月CAC"]:
            disp_df[_c] = disp_df[_c].apply(fmt_yuan)
        st.dataframe(disp_df, hide_index=True, width='stretch')
    with col2:
        st.markdown(f"### 🔻 转化漏斗（M{months}）")
        funnel = go.Figure(go.Funnel(
            y=["Leads", "新注册", "新付费"],
            x=[int(last['Leads']), int(last['新注册']), int(last['新付费'])],
            textinfo="value+percent initial",
            marker={"color": ["#93c5fd", "#3b82f6", "#1d4ed8"]},
        ))
        funnel.update_layout(height=320)
        st.plotly_chart(funnel, use_container_width=True)

    st.caption("💡 留存逻辑：上月『新客×新客留存 + 老客×老客留存 + 召回×召回留存』= 本月留存老客；"
               "未留存部分进入流失池，下月按召回率回捞。")


def render_subscription_tab():
    st.markdown("## 💳 产品订阅设计")
    st.caption("默认月付 · USD 锚定 · 按调用量模糊设计（毛利 = 月价 − 名义额度 × 利用率）")

    st.markdown("### 🎚️ 订阅包配置（可编辑，实时重算；表尾可增删包）")
    plans_df = pd.DataFrame(SUBSCRIPTION_DEFAULT)
    edited = st.data_editor(
        plans_df, num_rows="dynamic", width='stretch', key="sub_editor",
        column_config={
            "月价$": st.column_config.NumberColumn("月价 $", min_value=0.0, step=1.0, format="$%.1f"),
            "名义额度$": st.column_config.NumberColumn("名义额度 $", min_value=0.0, step=1.0, format="$%.1f"),
            "席位": st.column_config.NumberColumn("席位", min_value=1, step=1),
            "利用率%": st.column_config.NumberColumn("利用率", min_value=0.0, max_value=1.0, step=0.05, format="%.2f"),
        },
    )

    res = compute_subscription(edited)

    st.markdown("### 💰 各包毛利测算")
    show = res.copy()
    show["月价$"] = show["月价$"].apply(lambda x: f"${x:.1f}")
    show["名义额度$"] = show["名义额度$"].apply(lambda x: f"${x:.1f}")
    show["利用率%"] = show["利用率%"].apply(lambda x: f"{x*100:.1f}%")
    show["上游成本$"] = show["上游成本$"].apply(lambda x: f"${x:.1f}")
    show["毛利$"] = show["毛利$"].apply(lambda x: f"${x:.1f}")
    show["毛利率"] = show["毛利率"].apply(lambda x: f"{x*100:.1f}%")
    st.dataframe(show, hide_index=True, width='stretch')

    paid = res[res["月价$"] > 0]
    if not paid.empty:
        fig = px.bar(paid, x="包名", y="毛利率",
                     color="包名", color_discrete_sequence=ECON_COLORS)
        fig.update_traces(texttemplate='%{y:.1%}', textposition='outside')
        fig.update_layout(height=350, showlegend=False, yaxis_tickformat='.1%',
                          yaxis_title="毛利率", title="各订阅包毛利率")
        st.plotly_chart(fig, use_container_width=True)

    st.divider()
    st.markdown("### 📊 市场对标（公开定价，USD / 月，仅供参考）")
    st.dataframe(pd.DataFrame(MARKET_BENCHMARK), hide_index=True, width='stretch')
    st.caption("💡 定位建议：AI Gateway 不打『最低价』，靠『统一计费 + 多模型 + 团队管理』做 $9.9 / $29 / $99 三档锚定；"
               "Free 引流、Starter 走量、Pro 主毛利、Team 绑定团队；企业版（2B）单独报价。")


def render_cost_tab(selected, a):
    st.markdown("## 💸 成本结构测算")
    st.caption("TPV（月充值流水 GMV）来自当前财务版本；Bottom-up 12 科目细化 + Top-down 红线约束。金额随上方币种换算。")

    tpv_list, tpv_src = get_tpv_series(a)
    st.markdown(f"### 📥 TPV 来源：`{selected}` — {tpv_src}")
    tpv_df = pd.DataFrame({"月": [f"M{i+1}" for i in range(len(tpv_list))], "TPV": tpv_list})
    ctp1, ctp2 = st.columns([1, 3])
    ctp1.metric("末月 TPV", fmt_yuan(tpv_list[-1]))
    ctp1.metric("6 月累计 TPV", fmt_yuan(sum(tpv_list)))
    figtpv = px.bar(tpv_df, x="月", y="TPV", color_discrete_sequence=['#006BA2'])
    figtpv.update_layout(height=200, yaxis_title=f"TPV（{_cur()}）", margin=dict(t=10, b=10))
    ctp2.plotly_chart(figtpv, width="stretch")

    st.divider()
    st.markdown("### 🎚️ Top-down 红线（占 TPV 比例约束）")
    r1, r2, r3, r4 = st.columns(4)
    rl_gm = r1.slider("目标毛利率", 0.0, 100.0, COST_REDLINES_DEFAULT["目标毛利率"] * 100, 1.0, format="%.1f%%", key="rl_gm_pct") / 100.0
    rl_tok = r2.slider("Token率上限", 0.0, 100.0, COST_REDLINES_DEFAULT["Token成本率上限"] * 100, 1.0, format="%.1f%%", key="rl_tok_pct") / 100.0
    rl_pr = r3.slider("支付+风控率上限", 0.0, 30.0, COST_REDLINES_DEFAULT["支付风控率上限"] * 100, 1.0, format="%.1f%%", key="rl_pr_pct") / 100.0
    rl_fix = r4.slider("固定成本率上限", 0.0, 150.0, COST_REDLINES_DEFAULT["固定成本率上限"] * 100, 5.0, format="%.1f%%", key="rl_fix_pct") / 100.0

    st.divider()
    st.markdown("### 🎚️ Bottom-up 成本（可编辑，实时重算）")
    cc1, cc2 = st.columns(2)
    with cc1:
        st.markdown("**① 变动成本率（占 TPV，可增删行）**")
        var_df = pd.DataFrame([{"成本项": k, "占TPV%": v * 100} for k, v in COST_VAR_RATES_DEFAULT.items()])
        var_ed = st.data_editor(
            var_df, num_rows="dynamic", width='stretch', key="cost_var_ed_pct",
            column_config={"占TPV%": st.column_config.NumberColumn("占TPV%", min_value=0.0, max_value=100.0, step=0.1, format="%.1f%%")},
        )
        st.markdown("**② 中转站特有变动率**")
        occ = st.slider("上游预充值占款率", 0.0, 5.0, COST_SPECIAL_DEFAULT["上游预充值占款率"] * 100, 0.1, format="%.1f%%", key="cost_occ_pct") / 100.0
        rsv = st.slider("断供准备金率", 0.0, 25.0, COST_SPECIAL_DEFAULT["断供准备金率"] * 100, 1.0, format="%.1f%%", key="cost_rsv_pct") / 100.0
    with cc2:
        st.markdown("**③ 固定成本月额（CNY 录入，可增删行）**")
        fix_df = pd.DataFrame([{"成本项": k, "月额(CNY)": v} for k, v in COST_FIXED_DEFAULT.items()])
        fix_ed = st.data_editor(
            fix_df, num_rows="dynamic", width='stretch', key="cost_fix_ed",
            column_config={"月额(CNY)": st.column_config.NumberColumn("月额 ¥", min_value=0, step=100)},
        )
        fix_growth = st.slider("固定成本月环比增长", 0.0, 50.0, 0.0, 1.0, format="%.1f%%", key="cost_fg_pct",
                               help="团队/投放扩张导致固定成本逐月上升") / 100.0

    var_ed = var_ed.fillna(0)
    fix_ed = fix_ed.fillna(0)
    var_rates = {k: _safe_float(v) / 100.0 for k, v in zip(var_ed["成本项"], var_ed["占TPV%"])}
    fixed_items = dict(zip(fix_ed["成本项"], fix_ed["月额(CNY)"]))

    # 获客费打通：CAC 单位成本=漏斗(CPL×leads/新付费,与规模无关)，再×BP新增=自洽获客费
    us_eff = st.session_state.get("us_effective")
    if us_eff is not None and "获客费" in us_eff["df"].columns and us_eff["df"]["新付费"].sum() > 0:
        udf = us_eff["df"]
        cac_unit = udf["获客费"].sum() / udf["新付费"].sum()
        acq_src = f"用户规模 Tab「{us_eff['base']}」漏斗 · 单付费获客 {fmt_yuan(cac_unit)}"
    else:
        cac_unit = 0.0
        acq_src = "用户规模 Tab 未初始化（获客费=0）"
    new_series = get_new_paid_series(a, len(tpv_list))
    acq_list = [cac_unit * n for n in new_series]
    cdf = compute_cost_model(tpv_list, var_rates, fixed_items, occ, rsv, fix_growth, acq_cost_list=acq_list)
    st.caption(f"💡 获客费来源：{acq_src}（取代手填固定值，消除原 CAC 失真）")

    st.divider()
    last = cdf.iloc[-1]
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("末月毛利率", f"{last['毛利率']*100:.1f}%",
              delta=f"{(last['毛利率']-rl_gm)*100:+.1f}pp vs 目标")
    k2.metric("末月净利率", f"{last['净利率']*100:.1f}%")
    k3.metric("末月 Token 率", f"{last['Token率']*100:.1f}%",
              delta=f"{(rl_tok-last['Token率'])*100:+.1f}pp 余量", delta_color="normal")
    k4.metric("末月固定成本率", f"{last['固定率']*100:.1f}%")

    st.markdown("### 📊 6 个月成本结构 + 利润率曲线")
    comp_cols = [c for c in cdf.columns if c in var_rates] + ["预充占款", "准备金", "获客费", "其他固定"]
    figc = go.Figure()
    palette = ECON_COST_PALETTE
    for idx, c in enumerate(comp_cols):
        figc.add_trace(go.Bar(x=cdf['月'], y=[_conv(v) for v in cdf[c]], name=c,
                              marker_color=palette[idx % len(palette)]))
    figc.add_trace(go.Scatter(x=cdf['月'], y=[_conv(v) for v in cdf['TPV']], name='TPV',
                              mode='lines+markers', line=dict(color='#006BA2', width=3)))
    figc.update_layout(barmode='stack', height=380, hovermode='x unified',
                       yaxis_title=f"金额（{_cur()}）",
                       legend=dict(orientation="h", yanchor="bottom", y=1.02))
    st.plotly_chart(figc, use_container_width=True)

    figr = go.Figure()
    figr.add_trace(go.Scatter(x=cdf['月'], y=cdf['毛利率']*100, name='毛利率%',
                              mode='lines+markers', line=dict(color='#379A8B', width=3)))
    figr.add_trace(go.Scatter(x=cdf['月'], y=cdf['净利率']*100, name='净利率%',
                              mode='lines+markers', line=dict(color='#006BA2', width=3)))
    figr.add_hline(y=rl_gm*100, line_dash="dash", line_color="green", opacity=0.4,
                   annotation_text=f"目标毛利率 {rl_gm*100:.1f}%")
    figr.add_hline(y=0, line_dash="dot", line_color="red", opacity=0.4)
    figr.update_layout(height=300, yaxis_title="%", hovermode='x unified',
                       legend=dict(orientation="h", yanchor="bottom", y=1.02))
    st.plotly_chart(figr, use_container_width=True)

    st.markdown("### 🚦 Top-down 红线达标检查（末月）")
    checks = [
        ("综合毛利率", last['毛利率'], rl_gm, "≥", "毛利率 = (TPV−变动成本)/TPV"),
        ("Token 成本率", last['Token率'], rl_tok, "≤", "上游 token 占流水比，最大成本项"),
        ("支付+风控率", last['支付风控率'], rl_pr, "≤", "支付手续费+退款坏账"),
        ("固定成本率", last['固定率'], rl_fix, "≤", "固定成本/TPV，规模化应下降"),
    ]
    rows = []
    for name, actual, line, op, note in checks:
        ok = (actual >= line) if op == "≥" else (actual <= line)
        rows.append({"指标": name, "末月实际": f"{actual*100:.1f}%", "红线": f"{op} {line*100:.1f}%",
                     "状态": "🟢 达标" if ok else "🔴 超标", "说明": note})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width='stretch')

    st.markdown("### 📋 6 个月成本明细")
    show = cdf.copy()
    money_cols = ["TPV"] + [c for c in var_rates] + ["预充占款", "准备金", "获客费", "其他固定", "变动成本", "固定成本", "总成本", "毛利", "净利"]
    for c in money_cols:
        if c in show.columns:
            show[c] = show[c].apply(fmt_yuan)
    for c in ["毛利率", "净利率", "Token率", "支付风控率", "变动率", "固定率"]:
        show[c] = (cdf[c] * 100).round(1).astype(str) + "%"
    st.dataframe(show, hide_index=True, width='stretch')

    # ===== Unit Economics =====
    st.divider()
    st.markdown("### 🧩 Unit Economics（单付费用户经济，末月口径）")
    active_last, new_last = get_users_series(a)
    if not active_last:
        st.info("当前财务版本无用户数口径（B2B 版本）。Unit Economics 需 BP 或 单PNL 版本。")
    else:
        var_rate_total = sum(_safe_float(v) for v in var_rates.values()) + occ + rsv
        tpv_last = tpv_list[-1]
        arpu = tpv_last / active_last if active_last else 0
        service = arpu * var_rate_total
        gross_per_user = arpu - service
        cac_per_new = cac_unit  # 来自漏斗单位获客成本（已自洽，取代 BP获客费/BP新增 的失真值）
        # churn 默认与 BP 留存率联动（1 - retention），原 0.25 写死会让 LTV 被低估 ~15%
        ret_from_bp = a.get("留存率", 0.78) if a.get("model") == "bp_6month" else 0.75
        churn = st.slider("假设月流失率（用于 LTV，默认=1-BP留存率）", 0.05, 0.60,
                          float(round(1 - ret_from_bp, 2)), 0.05,
                          format="%.0f%%", key="ue_churn")
        ltv = gross_per_user / churn if churn else 0
        ltv_cac = ltv / cac_per_new if cac_per_new else 0
        payback = cac_per_new / gross_per_user if gross_per_user > 0 else float('inf')

        u1, u2, u3 = st.columns(3)
        u1.metric("单户 ARPU/月", fmt_yuan(arpu))
        u1.metric("单户服务成本/月", fmt_yuan(service))
        u2.metric("单户月毛贡献", fmt_yuan(gross_per_user))
        u2.metric("单户获客成本 CAC", fmt_yuan(cac_per_new))
        u3.metric("LTV", fmt_yuan(ltv))
        lc_icon = "🟢" if ltv_cac >= 3 else ("🟡" if ltv_cac >= 1 else "🔴")
        u3.metric("LTV : CAC", f"{lc_icon} {ltv_cac:.1f}x")
        pb_txt = f"{payback:.1f} 月" if payback != float('inf') else "永不回收 🔴"
        pb_icon = "🟢" if payback <= 3 else ("🟡" if payback <= 6 else "🔴")
        st.caption(f"{pb_icon} CAC 回收周期 **{pb_txt}**（健康≤3 月 / 危险>6 月）。"
                   f"LTV:CAC 健康≥3x（每花 1 元获客赚回 ≥3 元）。"
                   f"💡 ARPU={fmt_yuan(arpu)}=末月 TPV÷活跃付费 {active_last:,}；"
                   f"CAC={fmt_yuan(cac_per_new)} 来自用户规模漏斗（CPL 加权，已修正失真）；"
                   f"服务成本=ARPU×变动率 {var_rate_total*100:.1f}%；LTV=单户月毛贡献÷月流失率。")

    # ===== 盈亏平衡 + 敏感性 =====
    st.divider()
    st.markdown("### ⚖️ 盈亏平衡 & 敏感性")
    var_total = sum(_safe_float(v) for v in var_rates.values()) + occ + rsv
    gm_rate = 1 - var_total
    fixed_base_m = sum(_safe_float(v) for v in fixed_items.values())
    fixed_last = fixed_base_m * ((1 + fix_growth) ** (len(tpv_list) - 1))
    last_tpv = tpv_list[-1]
    last_new = new_series[-1] if new_series else 0.0
    acq_last = cac_unit * last_new
    be_tpv = (fixed_last + acq_last) / gm_rate if gm_rate > 0 else float('inf')
    be_tpv_nofix = fixed_last / gm_rate if gm_rate > 0 else float('inf')

    cash0 = st.number_input("初始现金储备（CNY，用于 Runway 测算）", min_value=0, value=300000, step=50000, key="cost_cash0")
    bb1, bb2, bb3 = st.columns(3)
    bb1.metric("盈亏平衡 TPV / 月", fmt_yuan(be_tpv), help="净利=0 的月流水 = (固定+获客) ÷ 毛利率")
    bb1.caption(f"毛利率 {gm_rate*100:.1f}% · 仅覆盖固定需 {fmt_yuan(be_tpv_nofix)}")
    gap_pct = (last_tpv / be_tpv - 1) * 100 if be_tpv not in (0, float('inf')) else 0
    bb2.metric("末月 TPV vs 平衡", f"{gap_pct:+.1f}%",
               delta=("缺口 " + fmt_yuan(be_tpv - last_tpv)) if last_tpv < be_tpv else ("盈余 " + fmt_yuan(last_tpv - be_tpv)),
               delta_color="inverse" if last_tpv < be_tpv else "normal")
    net_last = last_tpv * gm_rate - fixed_last - acq_last
    runway = cash0 / (-net_last) if net_last < 0 else float('inf')
    rw_txt = f"{runway:.1f} 月" if runway != float('inf') else "已盈利 ✅"
    rw_icon = "🟢" if (runway == float('inf') or runway >= 12) else ("🟡" if runway >= 6 else "🔴")
    bb3.metric("现金 Runway", f"{rw_icon} {rw_txt}", help="初始现金 ÷ 末月净流出（按当前末月口径外推）")

    st.markdown("**敏感性：末月净利率**（行 = Token 成本率，列 = 单户 CAC 倍数；CAC×1.0 = 当前漏斗实际值）")
    tok_base = sum(_safe_float(v) for k, v in var_rates.items() if "Token" in str(k))
    other_var = var_total - tok_base
    sens_rows = []
    for tok in [0.30, 0.35, 0.40, 0.45, 0.50]:
        row = {"Token率": f"{tok*100:.0f}%"}
        for cm in [0.5, 0.75, 1.0, 1.25, 1.5]:
            var_c = last_tpv * (other_var + tok)
            acq_c = cac_unit * cm * last_new
            net_c = last_tpv - var_c - fixed_last - acq_c
            row[f"CAC×{cm:g}"] = (net_c / last_tpv * 100) if last_tpv else 0.0
        sens_rows.append(row)
    sens_df = pd.DataFrame(sens_rows)
    num_cols = [c for c in sens_df.columns if c != "Token率"]

    def _color_net(val):
        if isinstance(val, str):
            return ""
        if val >= 15:
            return "background-color:#bbf7d0"
        if val >= 0:
            return "background-color:#fef9c3"
        return "background-color:#fecaca"

    sty = sens_df.style.map(_color_net, subset=num_cols).format({c: "{:.1f}%" for c in num_cols})
    st.dataframe(sty, hide_index=True, width="stretch")
    st.caption("💡 绿=净利率≥15% / 黄=0-15% / 红=亏损。向左调渠道结构（多私域少抖音）降 CAC、向上压 Token 成本"
               "（DeepSeek 占比↑/成本路由），才能进绿区。当前漏斗 CAC = " + fmt_yuan(cac_unit) + "/付费户。")

    st.caption("⚠️ 成本 Tab 是比「BP 概览」更精细的 12 科目视图；BP 概览的净利率现也已含获客费，两者口径已统一。")


def render_about_tab():
    st.markdown("""
## 📚 关于本 Dashboard

这是 **AI Gateway 创业项目的动态 BP / 团队 / 合规 / Roadmap 工作台**，复用飞书表格 `AI_Gateway_创业计划_测算_Checklist` 的 11 张 sheet 内容，并在此之上做了 v0.2 校准与 v0.3 启动 6 月 BP 测算。

### 数据来源
- 飞书表格 `DjrOsLAbWhen72tddDIceMWxnrf`
- v0.1 11 个核心判断（claude 提出）
- v0.2 PNL 数字校准 + 5 张 sheet 增量
- v0.3 启动 + 6 月 BP（合规个体户路径）

### 版本预置（系统）
- 飞书_单PNL × 3 场景
- BP_v0.3_启动6月 × 3 场景
- B2B+B2D × 3 场景

### 9 个 Tab
1. 📊 **BP 概览** — 财务现金流 + 毛利率/净利率曲线，sidebar 拖参 + 多版本对比
2. 💸 **成本结构** — bottom-up 12 科目 + top-down 红线 + 6 月演化 + Unit Economics
3. 🧮 **用户规模** — 2C 拉新/留存/召回漏斗 + top-down 倒推上限；2B slot 预留
4. 💳 **产品订阅** — 月付包设计（USD），毛利测算 + 市场对标
5. 🧑‍🤝‍🧑 团队 & 股权 / ⚖️ 合规 & 风险 / 📦 产品 & 技术 / 🗺️ Roadmap / 📚 关于

### 怎么用
1. 左侧选「展示货币」（默认 USD）+「当前版本」
2. 拖动 sliders / 双击表格实时重算
3. 「保存为新版本」固化调整、「多版本对比」叠图

### Roadmap
- [x] BP / 用户规模 / 订阅 / 团队 / 合规 / 产品技术 / Roadmap 共 8 个 Tab
- [x] 多币种（USD/CNY/IDR/PHP/MYR/VND/SGD，月初汇率自动刷新）
- [x] 用户规模 2C 漏斗 + top-down 倒推；订阅包毛利测算
- [ ] 用户规模 2B 漏斗（slot 已留）
- [ ] 飞书读写集成（等 sheets:spreadsheet write scope）
- [ ] 用户规模/订阅 版本保存到 SQLite（当前 session 内 tweak）
- [ ] 导出 PDF / 飞书文档；多人协作部署

### 飞书同步
等 `cli_aa89f2462c781bd7` 加 `sheets:spreadsheet` 写权限后，可一键回写。

### 团队共享方式
1. **本机 + cloudflared**（最快）：`cloudflared tunnel --url http://localhost:8501`
2. **Streamlit Cloud**（免费）：push 到 GitHub → share.streamlit.io
3. **阿里云 / 腾讯云 ECS**：自部署
""")

# ============================================================
# 7. MAIN
# ============================================================
def main():
    inject_economist_css()
    init_db()
    # 首轮初始化用户规模结果（成本 Tab 获客口径打通；用户规模 Tab 渲染时会刷新）
    if "us_effective" not in st.session_state:
        _p = USER_SCALE_2C_PRESETS["中性"]
        _df0 = compute_user_scale_2c(_p["channels"], _p["Leads月增长%"], _p["新客次月留存%"],
                                     _p["老客留存%"], _p["召回用户留存%"], _p["流失池召回%"],
                                     _p["初始流失池"], _p["月数"])
        st.session_state["us_effective"] = {"df": _df0, "base": "中性"}

    # Header (Economist 报头风格)
    st.markdown(ECON_HEADER_HTML, unsafe_allow_html=True)

    # Sidebar
    selected, current_a, compare = render_sidebar()

    # 中性 = D 方案优化默认，全局提示一次
    if selected == "BP_v0.3_启动6月_中性":
        st.info(
            "🟢 **中性场景 = D 方案优化默认（2026-06）** · "
            "四把杠杆已同时拧到合理强度：CAC **¥184→¥82**（抖音砍半 + 私域/自然加码）· "
            "Token **40%→32%**（DeepSeek 主路由 + 缓存 30% 命中）· "
            "首充/复购 **60/90→80/130**（订阅 + 倍率 1.2x）· 留存 **78%→82%**（工作流 + 席位绑定）· "
            "末月净利率 **+21.3%** / LTV:CAC **4.0x** / Runway **∞**。任何单一杠杆都进不了绿区，须组合使用。"
        )

    # Tabs
    tab1, tab_cost, tab_us, tab_sub, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        "📊 BP 概览", "💸 成本结构", "🧮 用户规模", "💳 产品订阅",
        "🧑‍🤝‍🧑 团队 & 股权", "⚖️ 合规 & 风险",
        "📦 产品 & 技术", "🗺️ Roadmap & 14 天", "📚 关于"
    ])

    with tab1:
        render_bp_tab(selected, current_a, compare)
    with tab_cost:
        render_cost_tab(selected, current_a)
    with tab_us:
        render_user_scale_tab(selected, current_a)
    with tab_sub:
        render_subscription_tab()
    with tab2:
        render_team_tab()
    with tab3:
        render_compliance_tab()
    with tab4:
        render_product_tech_tab()
    with tab5:
        render_roadmap_tab()
    with tab6:
        render_about_tab()

    # Footer
    st.divider()
    st.caption(
        f"当前版本: **{selected}** · "
        f"已对比: {len(compare)} 个 · "
        f"💾 SQLite: `{DB_PATH.relative_to(Path.cwd()) if Path.cwd() in DB_PATH.parents else DB_PATH}`"
    )

if __name__ == "__main__":
    main()
