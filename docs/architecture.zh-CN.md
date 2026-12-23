# 系统架构与工程取舍

[English](architecture.md) | **简体中文** · [返回中文 README](../README.zh-CN.md)

---

## 1. 端到端数据流

`expense-audit-agent` 在架构上明确拆分**感知抽取**（视觉大模型）与**财务算术、制度裁决及账务对接**（确定性 Python 工具 + 显式人工确认）：

```mermaid
flowchart TD
    S1["1. 小票图片与申报上下文 (CORD v2 dev / policy-dev)"] --> S2["2. 视觉字段抽取 (src/.../extract/extractor.py)"]
    S2 --> S3["3. 确定性字段规范化 (src/.../extract/normalize.py)"]
    S3 --> S4["4. 确定性制度引擎 (src/.../policy/engine.py + tools.py)"]
    S4 --> S5["5. 原文条款绑定 (policy/policy-v0.1.clauses.json, 30 条款)"]
    S5 --> S6["6. 双语人工复核台 (src/.../review_ui/server.py)"]
    S6 -->|"修订字段并重跑规则"| S4
    S6 -->|"驳回 (必填审计理由)"| S8["8. 追加写审计日志 (.local/audit-log.jsonl)"]
    S6 -->|"批准 (仅限应付会计/财务经理)"| S7["7. 幂等 Draft-Only ERP 适配器 (docstatus=0)"]
    S7 --> S8
    S7 -->|"实时模式"| S9["本地 ERPNext + Frappe HRMS (127.0.0.1:8080)"]
    S7 -->|"离线演示"| S10["StubERPClient (零 Docker)"]
```

---

## 2. 模块边界与职责

| 分层 | 代码路径 | 单一职责 | 核心不变量 |
| --- | --- | --- | --- |
| **模型传输层** | [llm/client.py](../src/expense_audit_agent/llm/client.py) | 标准库 `urllib` 实现的 OpenAI 兼容客户端 | 仅读 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`；有限重试；Base64 与密钥脱敏 |
| **抽取与规范化** | [extract/extractor.py](../src/expense_audit_agent/extract/extractor.py)、[extract/normalize.py](../src/expense_audit_agent/extract/normalize.py) | 小票图片 → 校验 JSON → `Decimal` 金额、ISO 日期、标准币种 | 超大 PNG 内存压缩；拒绝无法解析总额或结构残缺的输出 |
| **制度引擎与工具** | [policy/catalog.py](../src/expense_audit_agent/policy/catalog.py)、[policy/tools.py](../src/expense_audit_agent/policy/tools.py)、[policy/engine.py](../src/expense_audit_agent/policy/engine.py) | 覆盖 [policy-v0.1.md](../policy/policy-v0.1.md) 全部 30 条冻结条款的确定性合规检查 | 全程 `Decimal` 精确算术；附录 A 固定汇率；每条告警强制绑定 `clause_id` 与原文摘录 |
| **LLM 基线对照** | [policy/llm_baselines.py](../src/expense_audit_agent/policy/llm_baselines.py) | `prompt-full` 与 Top-8 `prompt-retrieval` 横向基线 | 同一 `policy-v0.1` 结构化协议；显式度量非法/幻觉条款率 |
| **ERP 对接层** | [erp/bootstrap.py](../src/expense_audit_agent/erp/bootstrap.py)、[erp/erpnext_client.py](../src/expense_audit_agent/erp/erpnext_client.py) | 本地 ERPNext 幂等初始化 + `ERPNextClient` 与 `StubERPClient` | 硬编码 `docstatus=0` 与 `approval_status="Draft"`；拦截 `LG-EXP-8.2`；通过 `[expense-audit-agent:claim_id=...]` 幂等防重 |
| **可观测与审计** | [obs/budget.py](../src/expense_audit_agent/obs/budget.py)、[obs/audit_log.py](../src/expense_audit_agent/obs/audit_log.py) | 本地 `$10.00` 预算硬停、全链路脱敏、追加写 JSONL 日志 | 拒绝含密钥字面量或敏感键；抹除 `Bearer`、`token <key>:<secret>`、`sk-*`、`Cookie` |
| **双语复核台** | [review_ui/server.py](../src/expense_audit_agent/review_ui/server.py)、[review_ui/i18n.py](../src/expense_audit_agent/review_ui/i18n.py) | 零 Node 依赖的 Python HTTP 复核工作区（`en` / `zh-CN`） | 对封存 `test` / `policy-heldout` 返回 HTTP `403`；强制校验审核人角色（`LG-EXP-10.1`） |
| **数据封存与评测** | [data/cord.py](../src/expense_audit_agent/data/cord.py)、[eval/run_eval.py](../src/expense_audit_agent/eval/run_eval.py) | CORD v2 Parquet 读取器 + 统一评测入口 | 每次运行前强制校验封存 `test` 与 `policy-heldout` 的 `0444` 权限与 SHA-256 |

---

## 3. 核心架构取舍

### 3.1 为何采用「确定性引擎为主 + LLM 语义兜底为辅」

第 4 周在 65 条锁定 `policy-dev` 上的三路实测对照（[week4-baselines-v0.1.md](../eval/results/week4-baselines-v0.1.md)）证明：把金额勾稽、限额换算和多条款规则全部丢给大模型，不仅准确率明显下降，延迟还暴增约 10 万倍：

| 对比维度 | `deterministic` (`deterministic-rules-v0.1`) | `prompt-full` | `prompt-retrieval` (Top-8) |
| --- | ---: | ---: | ---: |
| 三分类准确率 | **98.46%** (`64/65`) | `86.15%` (`56/65`) | `81.54%` (`53/65`) |
| 违规（`reject`）F1 | **98.31%** | `91.80%` | `87.72%` |
| 条款引用 Micro F1 | **98.08%** (P=100%, R=96.23%) | `81.60%` (P=70.83%, R=96.23%) | `81.48%` (P=80.00%, R=83.02%) |
| 合法 JSON 率 | **100.00%** | `96.92%`（2 条因推理超长截断） | `96.92%`（2 条因推理超长截断） |
| 65 单运行花费 | **`$0.000000`** | `$0.026464` | `$0.021882` |
| 延迟 p50 / p95 | **`0.05 ms` / `0.09 ms`** | `5,181 ms` / `19,444 ms` | `3,993 ms` / `15,259 ms` |

**为什么不能完全放弃 LLM 语义层？** 以 **`CLM-PDEV-017`**（`cord-v2-train-087`）为例：商户是日杂零售店 `Toko Serba Demo`，唯一小票明细是极简 POS 编码 `DEPT02`，但员工将其申报为 `LOCAL_TRANSPORT`（市内交通）。
- `deterministic` **发生漏报（`approve`, `[]`）**，因为 `DEPT02` 未命中任何静态餐饮/零售关键词表。
- `prompt-full` 与 `prompt-retrieval` **双双识别出语义矛盾**，准确引用了 `LG-EXP-2.4` 并给出 `flag` 人工复核建议（理由指出“零售店商户与极简品名 `DEPT02` 无法佐证市内交通申报类别”）。

**架构结论：** 所有算术、固定汇率折算、报销时间窗、重复指纹、受限商户与提示注入模式筛查留在确定性 Python 工具层（零成本、亚毫秒、100% 可复现）；可选的 LLM 语义兜底层**仅作用于确定性层放行的模糊 `approve` 样本**，且只能向上升级为 `RECOMMEND_REVIEW` 存疑提示，绝不允许推翻确定性 `reject` 或绕过人工确认写 ERP。

### 3.2 制度全文提示 vs. 轻量条款检索

在 `policy-v0.1`（30 条条款）规模下，`prompt-retrieval`（Top-8 确定性关键词+类别打分）节省了 **59.6%** 总 Token（`524,125` → `211,690`）、降低了 **22.9%** p50 延迟，并把条款引用精确率从 `70.83%` 提升至 `80.00%`；但跨类别通用条款（如周末报销说明 `LG-EXP-4.3`、申报高于小票 `LG-EXP-6.2`）落出 Top-8 时导致违规召回下降 **10.00 个百分点**（`93.33%` → `83.33%`）。因此，当制度篇幅小于约 40 条且调用 LLM 时，全文送入比朴素 Top-K 检索更稳健。

### 3.3 极简依赖与清晰的许可隔离边界

- **`.venv` 仅含 3 个直接依赖：** `pyarrow==27.0.0`（读取 Parquet）、`pillow==13.0.0`（大图内存缩放压缩）、`pytest==9.2.0`（测试框架）。HTTP 服务、LLM 客户端、ERP REST 客户端与前端均用 Python 3.12 标准库 + 原生 HTML/CSS/JS，零 Node 工具链、零厂商 SDK 绑定。
- **清晰的 ERP 隔离：** Frappe ERPNext 与 HRMS（`GPL-3.0`）运行在独立本地 Docker 容器中，不拷入本仓库源码，仅走本地 `127.0.0.1:8080` HTTP REST 接口；同接口的 `StubERPClient` 保证即使关闭 Docker，全量测试与演示依然 100% 离线可用。

---

延伸阅读：[威胁模型](threat-model.zh-CN.md) · [诚实失败案例分析](failure-cases.zh-CN.md) · [2 分钟演示手册](demo-runbook.zh-CN.md)
