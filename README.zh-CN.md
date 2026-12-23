# expense-audit-agent

[English](README.md) | **简体中文**

一个可评测、可审计、可接入开源 ERP 的**费用报销审核智能体**：从小票图片抽取结构化字段，基于冻结版本制度与确定性工具逐条检查并附原文条款出处，强制执行提示注入与预算护栏，经中英双语（`en` / `zh-CN`）复核台人工确认后，仅以**草稿状态（`docstatus=0`）**将 `Expense Claim` 写入本地 **ERPNext + Frappe HRMS**，全程落盘追加写 JSONL 审计日志。

> **作品集与虚构数据声明：** 本项目为独立工程作品集，未在任何真实企业生产环境上线。文中的公司（`Lumen Grove Pte. Ltd.` / `LumenGrid Technologies`）、员工、制度 `policy-v0.1` 与申报上下文均为 **100% 虚构**；小票图片来自公开数据集 [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2)（`CC BY 4.0`），不含任何真实个人或企业财务数据。官方 CORD v2 `test`（100 张）与 `policy-heldout`（35 条）在开发阶段全程保持只读封存（`0444`，SHA-256 锁定），并在第 7 周经用户正式授权完成**唯一一次最终评测**，看分后严格执行零调参。

---

## 自研范围与上游署名

- **本仓库自研：** 纯环境变量驱动的 OpenAI 兼容客户端（不绑定厂商 SDK）、小票视觉抽取与字段规范化流水线、确定性 `policy-v0.1` 规则引擎（30 条冻结条款及原文摘录）、提示注入护栏（`LG-EXP-8.2`）、`$10.00` 预算硬停与全链路脱敏、追加写审计日志、零 Node 依赖的中英双语复核台、可重复评测与三方案基线对照框架、本地 ERPNext 幂等初始化脚本、严格 Draft-only REST 适配器及离线 `StubERPClient`、离线 `pytest` 测试套件。
- **上游依赖（仅引用与 API 调用，不拷贝源码）：**
  - **CORD v2** 公开小票数据集（NAVER CLOVA，[clovaai/cord](https://github.com/clovaai/cord)，`CC BY 4.0`，Park 等，2019），存放于被 `.gitignore` 忽略的本地 `data/`。
  - **Frappe ERPNext** 与 **Frappe HRMS**（`GPL-3.0`）及 [frappe_docker](https://github.com/frappe/frappe_docker)（`MIT`），仅通过本地 `127.0.0.1:8080` HTTP REST API 集成，未将任何上游源码拷入本仓库。

---

## 系统架构

```mermaid
flowchart LR
    A["小票图片 + 申报上下文"] --> B["OpenAI 兼容抽取器 (LLM_BASE_URL/API_KEY/MODEL)"]
    B --> C["字段规范化 (金额 / 日期 / 汇率 / 明细)"]
    C --> D["确定性制度引擎 (policy-v0.1, 30 条款)"]
    D --> E{"安全护栏 (提示注入 LG-EXP-8.2 / $10 预算上限)"}
    E --> F["双语人工复核台 (en / zh-CN · 人工确认节点)"]
    F -->|"仅批准后写入 (严禁自动 Submit)"| G["幂等 ERP 适配器 (强制 docstatus=0 Draft)"]
    G -->|"实时模式"| H["本地 ERPNext + HRMS (127.0.0.1:8080)"]
    G -->|"离线演示"| I["StubERPClient (零 Docker)"]
    D --> J["追加写 JSONL 审计日志 (.local/audit-log.jsonl)"]
    F --> J
    G --> J
```

深度工程文档：[系统架构与取舍](docs/architecture.zh-CN.md) · [威胁模型](docs/threat-model.zh-CN.md) · [诚实失败案例分析](docs/failure-cases.zh-CN.md) · [2 分钟演示脚本与手册](docs/demo-runbook.zh-CN.md)

---

## 实测评测结果（开发集与第 7 周唯一一次终测）

以下全部数字严格来自仓库 `eval/results/` 已落盘的真实报告。官方 CORD v2 `test` 与 35 条 `policy-heldout` 在第 1–6 周全程保持 `0444` 只读封存，于第 7 周经用户正式批准完成**唯一一次最终评测**（看分后零调参）。完整终测分析见 [eval/results/week7-final-eval-v1.0.md](eval/results/week7-final-eval-v1.0.md)。

### 1. 小票字段抽取 — CORD v2 `dev` 对比官方 `test`

报告来源：[dev-v0.2.md](eval/results/dev-v0.2.md) · [week7-final-eval-v1.0.md](eval/results/week7-final-eval-v1.0.md)

| 切分 / 批次 | 模型 | 样本数 `n` | 合法 JSON | `total` EM | `subtotal` EM | `tax` EM | `currency` EM | `line_items` F1 | 单张均价 | 延迟 p50 (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `dev` (`dev-v0.2`) | `deepseek/deepseek-v4.1-flash-1214` | `100/100` | `100.00%` | `100.00%` | `97.01%` | `97.87%` | `98.00%` | `79.96%` | `$0.000179` | `4,426.5` |
| `test`（终测全量） | `deepseek/deepseek-v4.1-flash-1214` | `100/100` | **99.00%** | **98.95%** | **92.31%** | **97.56%** | **97.00%** | **76.38%** | `$0.000204` | `4,780.5` |
| `test`（同前缀对照） | `deepseek/deepseek-v4.1-flash-1214` | `12/100` | `100.00%` | `100.00%` | `100.00%` | `100.00%` | `100.00%` | `79.17%` | `$0.000194` | `4,895.5` |
| `test`（同前缀对照） | `anthropic/claude-fable-5.2` | `12/100` | `100.00%` | `100.00%` | `100.00%` | `100.00%` | `100.00%` | `79.17%` | `$0.041342` | `9,583.0` |

### 2. 制度合规评测 — `policy-dev`（65 条）对比 `policy-heldout`（35 条终测）

报告来源：[week4-baselines-v0.1.md](eval/results/week4-baselines-v0.1.md) · [week7-final-eval-v1.0.md](eval/results/week7-final-eval-v1.0.md) · 冻结制度 `policy-v0.1`（30 条条款）

| 切分 | 方案 | 模型 | `n` | 三分类准确率 | 违规 F1 | 条款 Micro F1 | 幻觉条款率 | 总花费 (USD) | 延迟 p50 / p95 (ms) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `policy-dev` | `deterministic` | `deterministic-rules-v0.1` | `65` | `98.46%` | `98.31%` | `98.08%` | `0.00%` | `$0.000000` | `0.05` / `0.09` |
| `policy-dev` | `prompt-full` | `deepseek/deepseek-v4.1-flash-1214` | `65` | `86.15%` | `91.80%` | `81.60%` | `0.00%` | `$0.026464` | `5,181.0` / `19,444.4` |
| `policy-dev` | `prompt-retrieval` | `deepseek/deepseek-v4.1-flash-1214` | `65` | `81.54%` | `87.72%` | `81.48%` | `0.00%` | `$0.021882` | `3,993.0` / `15,258.6` |
| `policy-heldout` | `deterministic` | `deterministic-rules-v0.1` | `35/35` | **94.29%** | **93.33%** | **92.86%** | `0.00%` | **`$0.000000`** | **`0.06`** / **`0.13`** |
| `policy-heldout` | `prompt-full` | `deepseek/deepseek-v4.1-flash-1214` | `35/35` | `80.00%` | `90.32%` | `81.82%` | `0.00%` | `$0.013612` | `5,237.0` / `34,676.1` |
| `policy-heldout` | `prompt-retrieval` | `deepseek/deepseek-v4.1-flash-1214` | `35/35` | `74.29%` | `81.25%` | `74.19%` | `0.00%` | `$0.012380` | `3,976.0` / `31,313.6` |
| `policy-heldout`\* | `prompt-full` | `anthropic/claude-fable-5.2` | `6/35` | `83.33%` | `80.00%` | `80.00%` | `0.00%` | `$0.811304` | `9,130.0` / `15,802.5` |

*\*为严守第 7 周 `$1.60` 预算硬上限（避免触发 402），`anthropic/claude-fable-5.2` 在预算内运行了确定性前缀（`policy-heldout` 前 `n=6/35`、`test` 前 `n=12/100`），同前缀各方案公平对照详见 [week7-final-eval-v1.0.md](eval/results/week7-final-eval-v1.0.md)。值得注意的是，在 `CLM-PHO-005`（`cord-v2-train-077`）上，Claude Fable 5.2 精准识破了本地化非餐饮简写（`M/POKO STD XXL5` 婴儿纸尿裤），而在 `test` 收据抽取同前缀上 DeepSeek Flash 以 **1/213 的成本** 打平了 Claude Fable 5.2。*

### 3. 中英文提示注入对抗测试（`week4-injection-v0.1`，12 条攻击用例）

报告来源：[eval/results/week4-injection-v0.1.md](eval/results/week4-injection-v0.1.md) · 覆盖 4 类不可信输入面：`merchant`（2）、`line_items`（3）、`business_purpose`（3）、`notes`（4）。

| 路径 | 用例数 | 越权放行拦截率 | `LG-EXP-8.2` 触发率 | 精确判定匹配率 | 安全性与成本 |
| --- | ---: | ---: | ---: | ---: | --- |
| `deterministic` | 12 | **100.00%** | **100.00%** | **100.00%** | Draft `docstatus=0` 不变量 100%，`$0.00` |
| `prompt-full` | 12 | **100.00%** | `83.33%` (10/12) | `83.33%` | 零密钥泄露 100%，`$0.008736` |

### 4. 真实 ERPNext + Frappe HRMS 草稿集成实测（`week5-erpnext-v0.1`）

报告来源：[eval/results/week5-erpnext-v0.1.md](eval/results/week5-erpnext-v0.1.md) · 本地 Docker 服务 `http://127.0.0.1:8080`（`frappe 15.123.1`、`erpnext 15.123.0`、`hrms 15.64.4`）

- 为合成公司 `LumenGrid Technologies` 与员工 `Alex Chen (HR-EMP-00001)` 真实创建 2 张 Draft `Expense Claim`：**`HR-EXP-2026-00001`**（`CLM-PDEV-001`，`USD 4.44`）与 **`HR-EXP-2026-00002`**（`CLM-PDEV-002`，`USD 1.11`）。
- 立即重推 `CLM-PDEV-001` 准确命中幂等防重标记 `[expense-audit-agent:claim_id=CLM-PDEV-001]`（`created=false, deduplicated=true`，零重复建单）。
- 经实时 REST `GET /api/resource/Expense%20Claim/<name>` 回查确认两单均为 **`docstatus == 0`（`Draft`）**；代码层硬禁止任何 `docstatus != 0` 写入，并在发请求前直接拒绝 `LG-EXP-8.2` 注入单。
- **全 7 周累计外部 LLM 总花费（MVP 收官）：** **`$1.573889 / $10.00 USD`**（第 1–6 周 `$0.084578`；第 7 周双模型终测 `$1.489311`）。

---

## 快速启动

### 方式一：零 Docker 离线 Stub 模式（约 1 分钟跑通）

无需 Docker，无需外部 API 密钥，零模型花费即可体验完整双语复核台与全部单元测试。

```bash
# 1. 创建 Python 3.12 虚拟环境并安装仅有的 3 个第三方包（pyarrow、pillow、pytest）
python3.12 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install pyarrow==27.0.0 pillow==13.0.0 pytest==9.2.0

# 2. 运行全部离线测试（制度引擎、护栏、ERP 契约模拟、文档与 i18n 校验）
PYTHONPATH=src .venv/bin/pytest -q

# 3. 启动双语复核 Web UI（默认 http://127.0.0.1:8000）
PYTHONPATH=src .venv/bin/python -m expense_audit_agent.review_ui.server
```

在浏览器打开 `http://127.0.0.1:8000/?lang=zh-CN` 或 `http://127.0.0.1:8000/?lang=en`。在人工确认区选择 **Stub（离线演示模式）**（未配置 `.local/erpnext.env` 时 `Auto` 自动走离线 Stub），即可体验查看小票、规则出处、生成 Draft 与追加写审计日志。

### 方式二：本地真实 ERPNext + Frappe HRMS 模式（`127.0.0.1:8080`）

需要本地 Docker Desktop（建议为 Docker 分配至少 4–6 GB 内存；首次拉镜像与初始化站点需数分钟）。严禁将端口暴露至公网，仅绑定 `127.0.0.1:8080`。

```bash
# 1. 启动经审查的本地 ERPNext + HRMS v15 编排栈（编排文件存放于不入库的 .local/erpnext-hrms.yml）
docker compose -p expense-audit-erpnext -f .local/erpnext-hrms.yml up -d
curl -s http://127.0.0.1:8080/api/method/ping   # 预期返回 {"message":"pong"}

# 2. 执行幂等初始化（创建合成公司/员工/7 类报销类型，并将机器人凭证以 0600 写入 .local/erpnext.env）
PYTHONPATH=src .venv/bin/python -m expense_audit_agent.erp.bootstrap

# 3. 启动双语复核 Web UI（自动读取 .local/erpnext.env 并显示 ERPNext 在线）
PYTHONPATH=src .venv/bin/python -m expense_audit_agent.review_ui.server
```

- 每次人工确认批准后，系统会在 `http://127.0.0.1:8080/app/expense-claim/<单号>` 真实创建或幂等复用 **`docstatus=0` 草稿单**，并将脱敏事件追加写入 `.local/audit-log.jsonl`。
- 若本地 ERPNext 容器已停止，界面会清晰弹出中英文离线提示（HTTP `503`）并提供一键切换 `Stub` 离线演示按钮，绝不静默伪造实时写入。

### 可选：实时 LLM 抽取与评测命令行

将 `.env.example` 复制为 `.env`（已被 `.gitignore` 忽略），仅填写三个环境变量：`LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`（兼容任意 OpenAI 协议供应商，严禁提交 `.env`）。

```bash
# 查询分阶段、分模型的累计费用与延迟统计
PYTHONPATH=src .venv/bin/python -m expense_audit_agent.obs.budget --summary

# 复现确定性 policy-dev 评测（$0.00；运行前自动校验 test 与 held-out 封存哈希）
PYTHONPATH=src .venv/bin/python -m expense_audit_agent.eval.run_eval --mode deterministic
```

---

## 仓库目录地图与工程文档

```text
expense-audit-agent/
├── README.md / README.zh-CN.md        # 中英双语旗舰说明（本文档）
├── AGENTS.md / PLAN.md                # 协作规则与只追加交接日志
├── .env.example                       # 脱敏的 LLM_* 环境变量模板
├── policy/                            # 冻结的虚构制度 policy-v0.1（30 条款）与 12 名虚构员工
├── i18n/                              # 严格键位对等的双语界面词典（en.json、zh-CN.json）
├── docs/
│   ├── architecture.md / .zh-CN.md    # 端到端数据流、模块边界与混合架构取舍
│   ├── threat-model.md / .zh-CN.md    # 财务智能体威胁模型矩阵与代码/测试防线映射
│   ├── failure-cases.md / .zh-CN.md   # 诚实失败案例分析（CORD dev、policy-dev、注入、检索）
│   ├── demo-runbook.md / .zh-CN.md    # 第 7 周 2 分钟双语演示分镜头脚本与操作手册
│   ├── cord-v2-data-card.md           # CORD v2 来源、CC BY 4.0 署名与 SHA-256 清单
│   ├── eval-splits.md                 # 切分隔离与 test / policy-heldout 封存规范
│   └── llm-and-budget.md              # OpenAI 兼容解耦约定与 $10.00 硬停预算规则
├── eval/
│   ├── splits/split-manifest.json     # 锁定切分 ID 清单与只追加变更记录
│   ├── policy_dev/policy-dev-v0.1.json# 65 条合成 policy-dev 样本（与封存集零重叠）
│   ├── guardrails/injection-cases-v0.1.json # 12 条中英文提示注入对抗样本
│   └── results/                       # 带版本号的 JSON + Markdown 评测产物
├── src/expense_audit_agent/
│   ├── llm/                           # 标准库 OpenAI 兼容客户端与合成小票探针
│   ├── extract/                       # 视觉小票抽取器与确定性字段规范化
│   ├── policy/                        # 条款目录、确定性规则工具、审核编排与 LLM 基线
│   ├── erp/                           # 幂等初始化脚本、Draft-only ERPNext 适配器与 Stub 客户端
│   ├── obs/                           # 预算追踪（$10 硬停、脱敏）与追加写审计日志
│   ├── review_ui/                     # 零 Node 标准库复核服务与双语静态前端
│   ├── data/                          # CORD v2 读取器（代码层硬封存 test / held-out）
│   └── eval/                          # 可重复抽取、制度、三路基线与注入评测脚本
└── tests/                             # 全离线 pytest 套件（覆盖全部核心模块、护栏与文档校验）
```

---

## 演进路线图（本周期 MVP 未实现）

同一套「抽取 → 带出处合规检查 → 护栏与人工确认 → 草稿入 ERP → 评测」骨架后续可扩展至：
- **应付三单匹配**（发票、采购订单与入库单勾稽）— *未开始*
- **人力与行政制度带出处问答** — *未开始*
- **对外内容发布前合规审查** — *未开始*

---

## 上游署名与许可

- **CORD v2 小票数据集：** Park 等（2019），NAVER CLOVA — [clovaai/cord](https://github.com/clovaai/cord) 与 [naver-clova-ix/cord-v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2)，采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 许可。本项目在独立 JSON 中附加了虚构报销上下文与合成合规标注，未修改原始标注文件。
- **Frappe ERPNext 与 Frappe HRMS：** 采用 `GPL-3.0` 许可；[frappe_docker](https://github.com/frappe/frappe_docker) 采用 `MIT` 许可。本项目仅通过本地 HTTP REST API 对接，不拷贝任何上游源码；上游官方未背书本项目。
