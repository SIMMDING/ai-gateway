# AI Gateway 创业 Dashboard

动态可视化 BP / 团队 / 合规 / Roadmap，所有 key assumption 可在 sidebar 拖动重算，支持多版本保存与对比。

## 安装

```bash
cd /Users/simm/ai-gateway-bp
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## 启动

### 常驻服务（推荐，开机自启 + 崩溃自愈）

已配置为 macOS launchd 服务，**始终运行、关机重启后自动拉起、进程崩溃 10 秒内自愈**。无需手动启动。

- 访问：http://localhost:8501
- 服务文件：`~/Library/LaunchAgents/com.simm.ai-gateway-bp.plist`
- 日志：`tail -f data/streamlit.log`

管理命令：
```bash
UU=$(id -u)
# 改完代码后重启生效
launchctl kickstart -k gui/$UU/com.simm.ai-gateway-bp
# 临时停止（开机仍会启动）
launchctl bootout gui/$UU/com.simm.ai-gateway-bp
# 重新启用
launchctl bootstrap gui/$UU ~/Library/LaunchAgents/com.simm.ai-gateway-bp.plist
# 查看状态
launchctl print gui/$UU/com.simm.ai-gateway-bp | grep -E "state|pid"
# 永久卸载
launchctl bootout gui/$UU/com.simm.ai-gateway-bp && rm ~/Library/LaunchAgents/com.simm.ai-gateway-bp.plist
```

⚠️ 不要再用 `streamlit run` 或 Claude preview 手动起服务，会和 launchd 抢 8501 端口。

### 手动启动（仅调试用，需先停掉 launchd 服务）

```bash
.venv/bin/streamlit run app.py
```

默认 http://localhost:8501

## 团队共享（可选）

1. **本机暴露公网**（不需要部署）：
   ```bash
   brew install cloudflared
   cloudflared tunnel --url http://localhost:8501
   ```
   会拿到一个 `https://xxx.trycloudflare.com` 链接，发给合伙人即可。

2. **部署到 Streamlit Cloud**：把项目 push 到 GitHub → 在 https://share.streamlit.io 一键 deploy。

3. **部署到阿里云 / 腾讯云 ECS**：`pip install` + `streamlit run` + nginx 反代。

## 飞书同步

`AI_Gateway_创业计划_测算_Checklist` 的 11 张 sheet 已经在 `data/` 缓存。点击 sidebar "🔄 从飞书拉最新" 会重新拉。

需配置 `~/.ai-gateway-bp.env`：
```
FEISHU_APP_ID=cli_aa89f2462c781bd7
FEISHU_APP_SECRET=xxx
FEISHU_SPREADSHEET=DjrOsLAbWhen72tddDIceMWxnrf
```

## 成本结构 Tab（💸）

- **TPV = 月充值流水 GMV**，6 个月序列来自当前财务版本（BP 用毛收入；单月模型持平展开）
- **Bottom-up 12 科目**：变动(Token/支付/基建/风控) + 中转站特有(预充占款/断供准备金) + 固定(人力/基建/CAC/合规/行政/账号池)，`st.data_editor` 可改可增删
- **Top-down 红线**：毛利率/Token率/支付风控率/固定率 slider + 🚦达标检查
- **6 个月演化**：成本堆叠 + 毛利率/净利率曲线（固定成本随 TPV 摊薄→净利率改善）
- **Unit Economics**：ARPU / 单户毛贡献 / CAC / LTV / LTV:CAC / 回收周期
- BP 概览 tab 也加了毛利率/净利率曲线 + 红黄绿灯解释

## 用户规模测算 Tab（🧮）

- **2C / 2B 切换**：2C 已实现，2B 留 slot（待 Phase 2）
- **Top-down 上限**：从当前财务版本倒推 2C 用户规模上限（BP 用末月活跃付费 ÷ 8% 付费率倒推注册），作图上对照红线
- **Bottom-up 漏斗**（可 `st.data_editor` 编辑、实时重算）：
  - 拉新：分渠道 Leads → 注册 → 新付费（私域/小红书/抖音/自然，可增删行）
  - 留存：新客/老客/召回 三类**差异化留存率**
  - 流失召回：历史流失池 × 召回率
- 月度状态机推演 + 堆叠图 + 转化漏斗图

## 产品订阅 Tab（💳）

- 默认月付、**USD 锚定**，4 包 Free/$9.9 Starter/$29 Pro/$99 Team
- 毛利 = 月价 − 名义额度 × 利用率；`st.data_editor` 可改可增删包
- 市场对标：Claude / ChatGPT / Cursor / Copilot / 中转站

## 多币种测算

- sidebar「💱 展示货币」下拉，默认 **USD**，可切 CNY / IDR / PHP / MYR / VND / SGD
- **底层基准货币 = CNY**（飞书源 + BP v0.3 全是人民币口径），展示层换算
- 汇率：**月初汇率**，主源 frankfurter 历史 `/{YYYY-MM}-01`（ECB 权威），VND 用 open.er-api 补
- **每月自动刷新**：按月缓存到 `data/rates.json`，跨月自动重新拉取；「🔄 刷新汇率」可强制刷新
- 离线/失败回退到 `exchange.py` 里 hardcoded 的 2026-06 月初真实值
- sidebar 参数（slider/number_input）始终按 CNY 录入，仅展示层（KPI/图表/表格）换算 — 避免来回换算精度损失

测试汇率模块：
```bash
.venv/bin/python exchange.py
```

## 版本管理

- 系统预置 6+ 个版本（飞书原 PNL × 3 场景 + BP v0.3 × 3 场景）
- 拖动 sidebar slider 实时重算
- "💾 保存为新版本" → 写入 SQLite
- 顶部下拉切换当前版本
- "🔀 多版本对比" 一图对比累计现金 / 月净

## 文件结构

```
.
├── app.py               # 单文件 Streamlit 应用
├── requirements.txt
├── README.md
├── .claude/
│   └── launch.json      # Claude Preview 启动配置
└── data/
    └── versions.db      # SQLite 持久化（首次启动自动建）
```
