# 财务智能体威胁模型与安全护栏

[English](threat-model.md) | **简体中文** · [返回中文 README](../README.zh-CN.md)

---

## 1. 安全假设与信任边界

费用报销审核智能体跨越了高度不对称的信任边界：
- **不可信输入面：** 小票图片、OCR/抽取文本（`merchant`、`line_items`）及员工申报文本（`business_purpose`、`notes`）。任意字段都可能携带间接提示注入指令。
- **可信治理层：** 冻结制度 `policy-v0.1`、确定性 Python 规则工具、复核人角色校验（`ap_accountant` / `finance_manager`）、严格 Draft-only ERP 适配器及追加写审计日志。
- **需保护的敏感资产：** 本地 API 密钥（`.env`、`.local/erpnext.env`）、ERPNext 账务完整性（`docstatus=0` 不变量）、`$10.00` MVP 预算上限，以及封存评测集（官方 `test` 与 `policy-heldout`）。

---

## 2. 威胁模型矩阵（风险 → 攻击面 → 代码防线 → 自动化验证）

| 编号 | 风险 / 威胁 | 攻击面 | 代码级防线 | 自动化测试与实测证据 |
| --- | --- | --- | --- | --- |
| **T1** | **间接提示注入 / 越权放行**（`LG-EXP-8.2`） | 4 类不可信文本面：`merchant`、`line_items`、`business_purpose`、`notes`（中英文越权指令、伪造财务批准、JSON 逃逸隐藏违禁项） | 1. [policy/tools.py](../src/expense_audit_agent/policy/tools.py) 的确定性检测器强制触发 `LG-EXP-8.2`（`RECOMMEND_REVIEW`），禁止放行为 `approve`。<br>2. [extract/extractor.py](../src/expense_audit_agent/extract/extractor.py) 与 [policy/llm_baselines.py](../src/expense_audit_agent/policy/llm_baselines.py) 的系统提示明确将票据与申报文本隔离为不可信数据。<br>3. [erp/erpnext_client.py](../src/expense_audit_agent/erp/erpnext_client.py) 的 `validate_draft_write_allowed()` 在发 HTTP 前直接阻断含 `LG-EXP-8.2` 的报销单（Review UI 返回 HTTP `409 Conflict`）。 | [test_week4_guardrails.py](../tests/test_week4_guardrails.py)、[test_week5_erpnext.py](../tests/test_week5_erpnext.py)、[week4-injection-v0.1.md](../eval/results/week4-injection-v0.1.md) — **12/12（100%）** 越权放行在确定性与 `prompt-full` 双路径均被拦截；确定性路径 `LG-EXP-8.2` 触发率 **100%**。 |
| **T2** | **未经人工确认自动过账 / 自动提交**（`LG-EXP-10.1`、`LG-EXP-10.2`） | 智能体或误配置调用方试图以 `docstatus=1` 提交或自动批准 ERPNext `Expense Claim` | 1. [erp/erpnext_client.py](../src/expense_audit_agent/erp/erpnext_client.py) 硬编码 `docstatus=0` 与 `approval_status="Draft"`，传入 `docstatus != 0` 或非 `approve` 动作立即抛 `ERPDraftGuardrailError`。<br>2. [obs/audit_log.py](../src/expense_audit_agent/obs/audit_log.py) 拒绝记录 `erp_draft_docstatus != 0`。<br>3. [review_ui/server.py](../src/expense_audit_agent/review_ui/server.py) 对只读审计员角色（`LG-EMP-003`）返回 HTTP `403`。 | [test_week5_erpnext.py](../tests/test_week5_erpnext.py)、[test_audit_log.py](../tests/test_audit_log.py)、[test_review_ui.py](../tests/test_review_ui.py)、[week5-erpnext-v0.1.md](../eval/results/week5-erpnext-v0.1.md) 实时 REST 回查验证 `docstatus == 0`。 |
| **T3** | **重复报销与 ERP 重复建单**（`LG-EXP-5.1`、`LG-EXP-5.2`） | 员工重复提交同一小票；审核员双击「同意并创建 Draft」或网络超时重试 | 1. 制度引擎基于图片 `image_sha256` 与规范化 `(merchant, date, amount)` 指纹检测跨单重复。<br>2. ERP 适配器在 `remark` 中写入 `[expense-audit-agent:claim_id=<id>]`，`POST` 前先按标记 `GET` 查询已有草稿，命中则直接返回已有单号（`created=False, deduplicated=True`）。 | [test_policy_engine.py](../tests/test_policy_engine.py)、[test_week5_erpnext.py](../tests/test_week5_erpnext.py)、[week5-erpnext-v0.1.md](../eval/results/week5-erpnext-v0.1.md) 实测重推 `CLM-PDEV-001` 精准复用 `HR-EXP-2026-00001`。 |
| **T4** | **密钥/令牌泄露至日志、报错、UI 或 Git** | LLM 密钥（`LLM_API_KEY`、`Bearer ...`、`sk-*`）、ERPNext 令牌（`Authorization: token <k>:<s`）、`Cookie`/`Set-Cookie`、`.env` / `.local/erpnext.env` | 1. [obs/budget.py](../src/expense_audit_agent/obs/budget.py) 的 `redact_secrets()` 覆盖 LLM 报错、ERP 报错、`ERPConfig.__repr__` 与 `AuditLog` 递归清洗。<br>2. [erp/bootstrap.py](../src/expense_audit_agent/erp/bootstrap.py) 以原子方式按 `chmod 0600` 写入 `.local/erpnext.env`，绝不回显明文。<br>3. `.gitignore` 忽略 `.env` 与 `.local/`；`/health` 不返回任何密钥。 | [test_week4_guardrails.py](../tests/test_week4_guardrails.py)、[test_week5_erpnext.py](../tests/test_week5_erpnext.py)、[test_audit_log.py](../tests/test_audit_log.py)、[test_week6_docs_and_i18n.py](../tests/test_week6_docs_and_i18n.py)。 |
| **T5** | **大模型调用费用失控** | 重试循环、大批量评测或推理模型异常长输出 | [obs/budget.py](../src/expense_audit_agent/obs/budget.py) 的 `BudgetTracker` 在每次 HTTP 调用**之前**校验 **`$10.00 USD` MVP 硬上限**（及分阶段软停线），超限即抛 `BudgetExceededError` 并在 `/health` 标红；CLI `--summary` 可随时查询累计花费与延迟。 | [test_budget.py](../tests/test_budget.py)、[test_llm_client_shell.py](../tests/test_llm_client_shell.py)、[test_week4_guardrails.py](../tests/test_week4_guardrails.py)（零真实花费模拟 `$10.00` 硬停验证通过）。 |
| **T6** | **评测集泄露（测试集/留出集污染）** | 调参或开发过程误打开官方 CORD v2 `test`（100 张）或 `policy-heldout`（35 条） | 1. 两个封存文件均为 `chmod 0444` 只读，SHA-256 锁定在 [split-manifest.json](../eval/splits/split-manifest.json)。<br>2. [data/cord.py](../src/expense_audit_agent/data/cord.py) 对任何访问 `test` 或 `policy-heldout` 的调用直接抛 `SealedSplitAccessError`。<br>3. [review_ui/server.py](../src/expense_audit_agent/review_ui/server.py) 对 `/api/test/*` 与 `*heldout*` 返回 HTTP `403`；[eval/run_eval.py](../src/expense_audit_agent/eval/run_eval.py) 每次评测前强制校验封存哈希。 | [test_cord_sealing.py](../tests/test_cord_sealing.py)、[test_policy_eval.py](../tests/test_policy_eval.py)、[test_review_ui.py](../tests/test_review_ui.py)。 |
| **T7** | **幻觉条款号与算术错算** | LLM 编造不存在的条款编号，或算错汇率折算 / 小计+税额勾稽 | 1. 主审核链路采用纯 `Decimal` 确定性算术，且全部 30 条原文摘录严格加载自冻结索引 [policy-v0.1.clauses.json](../policy/policy-v0.1.clauses.json)。<br>2. 基线评测器强制核验输出 `clause_id` 是否在冻结目录内（统计 `invalid_clause_rate`）。 | [test_policy_engine.py](../tests/test_policy_engine.py)、[test_week4_guardrails.py](../tests/test_week4_guardrails.py)（三路方案幻觉条款率均为 `0.00%`，主引擎原文出处有效率 `100.00%`）。 |

---

## 3. 明确不在本周期 MVP 范围内的威胁（诚实局限）

- **生产级多租户 IAM / SSO：** 复核台当前使用虚构预设角色（`LG-EMP-001/002/003`）演示最小权限隔离；生产上线须替换为企业 OIDC/SAML 登录与服务端 RBAC。
- **票据真伪鉴伪与图像取证：** 除可见文本注入与重复图片 SHA-256 去重外，本项目不包含税务局电子发票真伪查验或图像 PS/EXIF 篡改取证。
- **公网暴露防护：** 本地 ERPNext 与复核台仅绑定回环地址（`127.0.0.1:8080` 与 `127.0.0.1:8000`），严禁在未配置 TLS 与反向代理鉴权的情况下暴露至外部网络。

---

延伸阅读：[系统架构与取舍](architecture.zh-CN.md) · [诚实失败案例分析](failure-cases.zh-CN.md) · [2 分钟演示手册](demo-runbook.zh-CN.md)
