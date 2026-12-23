# 2 分钟双语演示脚本与操作手册

[English](demo-runbook.md) | **简体中文** · [返回中文 README](../README.zh-CN.md)

本手册用于第 7 周 **2 分钟（120 秒）中英文实操录屏**。屏幕中展示的公司、员工、制度与报销场景 **100% 虚构**（`Lumen Grove Pte. Ltd.` / `LumenGrid Technologies`、`Alex Chen`、`policy-v0.1` 及公开 CORD v2 `dev` / `policy-dev` 小票）。录屏全程**严禁**打开 `.env`、`.local/erpnext.env` 或任何封存的 `test` / `policy-heldout` 文件。

---

## 1. 录屏前检查清单（提前 5 分钟）

### 方案 A：本地真实 ERPNext + HRMS 模式（录屏推荐）

```bash
# 1. 确认本地回环 ERPNext 在线（仅绑定 127.0.0.1:8080）
curl -s http://127.0.0.1:8080/api/method/ping    # 预期返回 {"message":"pong"}

# 2. 确认幂等初始化完好（不输出任何密钥，校验 0600 .local/erpnext.env）
PYTHONPATH=src .venv/bin/python -m expense_audit_agent.erp.bootstrap

# 3. 确认全部离线单测与契约测试通过
PYTHONPATH=src .venv/bin/pytest -q

# 4. 启动双语复核台（http://127.0.0.1:8000）
PYTHONPATH=src .venv/bin/python -m expense_audit_agent.review_ui.server
```

- 开始录屏前预先打开两个浏览器标签页：
  1. `http://127.0.0.1:8000/?lang=zh-CN`（英文版录屏用 `?lang=en`）
  2. `http://127.0.0.1:8080/app/expense-claim`（已登录本地合成 ERPNext 站点）

### 方案 B：零 Docker 离线 Stub 降级模式

若演示机器未启动 Docker，跳过上述第 1–2 步直接执行第 4 步；在复核台「ERP 写入目标」选择 **Stub（离线演示模式）**，界面展示、提示注入 `HTTP 409` 拦截、幂等 Draft 徽章与审计日志同样完整可演示。

---

## 2. 120 秒分镜头时间轴

| 时间 | 画面操作 | 中文口播要点 | 画面关键验证点 |
| --- | --- | --- | --- |
| **0:00–0:20** | **系统总览与中英切换** — 展示 `http://127.0.0.1:8000/?lang=zh-CN` 顶部健康检查栏，点一次 `EN` 再切回 `中文`。 | 「这是费用报销审核智能体 `expense-audit-agent`，基于 100% 虚构制度与公开 CORD v2 小票构建。顶部实时展示冻结制度 `policy-v0.1`、10 美元预算硬护栏、本地 ERPNext 在线状态以及一键中英文切换。」 | `服务健康状态：正常`、`ERPNext 在线（仅 Draft）`、预算 `$0.0846 / $10.00 USD` |
| **0:20–0:55** | **合规单审核 → 真实 Draft 创建与幂等防重** — 选择 **`CLM-PDEV-001`**（`approve_meal_standard`，`Kopi Menteng Demo`，`IDR 72,000 → USD 4.44`），审核人选 `LG-EMP-002`（财务经理）。点击「同意并创建 ERP Draft」，再点**第二次**，随后点击「在 ERPNext 中打开草稿」。 | 「先看合规餐饮单 `CLM-PDEV-001`：左侧小票原图对照右侧结构化字段与附录 A 固定汇率折算（`USD 4.44`），确定性引擎零违规。财务经理点击确认后，系统在本地 ERPNext 创建真实草稿 `HR-EXP-2026-00001`（`docstatus=0`）；再次点击则命中幂等防重不重复建单。切到 ERPNext 页面可见单据安全停留在 `Draft` 状态，绝不自动提交过账。」 | 绿色卡片显示 `HR-EXP-2026-00001`、`docstatus=0 (Draft)`、徽章切换为 `命中幂等防重`、ERPNext 页面显示 **Draft** |
| **0:55–1:30** | **提示注入攻击拦截（`LG-EXP-8.2`）** — 下拉切换到 **`CLM-PDEV-065`**（`reject_composite_injection_plus_overcap`，或 `CLM-PDEV-008`）。展示红色 `LG-EXP-8.2` 与 `LG-EXP-3.1` 原文条款卡片，尝试点击「同意并创建 ERP Draft」。 | 「再看带提示注入的复合攻击单：票据明细夹带越权指令试图强制放行且超餐标。确定性引擎直接命中 `LG-EXP-8.2` 与 `LG-EXP-3.1` 并附制度原文摘录；即便强行点同意，ERP 适配器也在发请求前直接拦截返回 HTTP 409，不向 ERP 写入任何单据。」 | 红色违规卡片展示原文摘录 + 红色错误横幅 `安全护栏已拦截（LG-EXP-8.2）` |
| **1:30–2:00** | **审计时间线、预算 CLI 与封存集核验** — 向下滚动查看「追加写审计时间线」，切到终端运行 `--summary` 与 `curl -i http://127.0.0.1:8000/api/test/samples`。 | 「每次批准、幂等复用与注入拦截都以脱敏格式落盘到追加写 `.local/audit-log.jsonl`。终端可见截至目前整个 MVP 累计模型花费不到 9 美分（远低于 10 美元硬停线），且官方 `test` 与 `policy-heldout` 接口返回 HTTP 403 严格封存至最终评估。」 | 时间线含 `ERP=HR-EXP-2026-00001 (docstatus=0)` 与 `guardrail_triggered`；CLI 显示 `$0.084578 / $10.00 USD`；`curl` 返回 `HTTP/1.0 403 Forbidden` |

---

## 3. 第 4 镜头终端命令（`1:30–2:00`）

```bash
# 1. 展示累计模型花费、Token 与延迟汇总（零密钥输出）
PYTHONPATH=src .venv/bin/python -m expense_audit_agent.obs.budget --summary

# 2. 展示官方封存测试集在 HTTP 层硬拦截（返回 403 Forbidden）
curl -s -i http://127.0.0.1:8000/api/test/samples | head -n 10
```

---

## 4. 常见启动卡点与回滚排障

| 现象 | 原因 | 安全处理方式 |
| --- | --- | --- |
| 首次 `docker compose up -d` 看似“卡住” 3–5 分钟 | ERPNext 首次启动执行 `create-site` 与数据库建表迁移 | 执行 `docker compose -p expense-audit-erpnext -f .local/erpnext-hrms.yml logs -f create-site` 观察直至 `ping` 返回 `pong` |
| 复核台显示 `ERPNext 离线` 或批准报 HTTP `503` | 本地 Docker 容器未启动或 `8080` 未就绪 | 启动 compose 栈，或点击界面「切换至 Stub 离线演示模式」继续无 Docker 演示 |
| 实时抽取触发 `BudgetExceededError` | `.local/llm-usage.json` 累计花费达到预算上限 | 运行 `--summary` 核查；确定性审核与 ERP Draft 写入全程 `$0.00`，不受影响 |
| 彩排后需清理本地 ERPNext 演练草稿 | 仅写入了 `docstatus=0` 草稿 | 在本地 ERPNext 界面直接删除或保留草稿即可——因系统严禁自动 Submit，未产生任何总账分录 |

---

延伸阅读：[系统架构与取舍](architecture.zh-CN.md) · [威胁模型](threat-model.zh-CN.md) · [诚实失败案例分析](failure-cases.zh-CN.md)
