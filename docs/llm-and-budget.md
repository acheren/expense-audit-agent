# OpenAI 兼容模型接入与 MVP 预算记录规范

> 本文件依据 `docs/spec.md` 第 4.4、6.4 节与 `AGENTS.md` 第 12 条编写。第 2 周已接通标准库 HTTP 真实调用、超时、有限重试、请求/响应日志脱敏与自动预算记账。

---

## 1. OpenAI 兼容层配置（仅三个环境变量）

所有模型调用（抽取、制度检查、基线、评测）统一走 `src/expense_audit_agent/llm/client.py` 中的 `OpenAICompatibleClient`：

| 环境变量 | 说明 | `.env.example` 默认值 | 是否含密钥 |
| --- | --- | --- | --- |
| `LLM_BASE_URL` | OpenAI 兼容接口地址（可指向任意兼容供应商或路由） | `https://openrouter.ai/api/v1` | 否 |
| `LLM_API_KEY` | 模型调用密钥（仅由用户本地填写在被 `.gitignore` 忽略的 `.env` 中） | *(留空)* | **是（严禁入库/打印）** |
| `LLM_MODEL` | 模型标识（注：`anthropic/claude-fable-5.2` 仅保留到最终评测） | `deepseek/deepseek-v4.1-flash-1214` | 否 |

### 强制约束

1. **只读上述三个环境变量：** 代码不写死供应商域名或模型名，不绑定 OpenRouter 或任何厂商专用 SDK，不依赖 `ai-service-gateway`；换供应商只需改这三个环境变量。
2. **密钥零泄露：**
   - `.env` 已被 `.gitignore` 忽略；仅 `.env.example` 入库且 `LLM_API_KEY` 留空。
   - 代码不会读取、打印 `.env` 文件，也不会在日志、`/health`、审计记录或用量文件中输出 `LLM_API_KEY` 或 `Authorization` 头。
3. **预算分级护栏：** MVP 总预算硬上限 `USD 10.00`；第 2 周硬上限 `USD 2.00`、累计达到 `USD 1.50` 时立即停跑汇报。若响应 `usage.cost` 返回提供商账单金额则直接采用（`provider_bill`），否则按公开标价保守估算。

---

## 2. MVP 预算上限（10 美元硬停规则）

- **总预算上限：** **`USD 10.00`**（开发、调参、评测与演示全阶段累计）。
- **硬停机制：** 每次准备发起计费调用前，客户端必须检查本地累计用量文件 `.local/llm-usage.json`：
  - 若 `total_cost_usd >= 10.00`（或已标记停止），`BudgetTracker.assert_within_budget()` 抛出 `BudgetExceededError` 并**立即阻止新的计费调用**；
  - 在复核界面与日志中给出明确提示，并**询问用户**是否上调预算或更换更低成本配置；
  - 严禁未经用户明确同意继续产生模型费用。
- **费用口径：** 按提供商公开标价或实际账单累计，每条记录须注明 `cost_source` 与 `pricing_reference_date`；无账单时按公开标价估算并标注为 `estimated_unreconciled`。

---

## 3. 本地累计用量记录格式（`.local/llm-usage.json`）

- **存放路径：** `.local/llm-usage.json`
- **Git 隔离：** `.gitignore` 已包含 `.local/`，确保本地用量日志永不提交至仓库。
- **禁止写入字段：** 严禁写入 `LLM_API_KEY`、HTTP `Authorization` 头、Cookie、`.env` 内容或未脱敏的票据/个人数据。

### JSON Schema（`schema_version: "llm-usage-v1"`）

```json
{
  "schema_version": "llm-usage-v1",
  "currency": "USD",
  "budget_limit_usd": 10.0,
  "total_cost_usd": 0.0,
  "total_prompt_tokens": 0,
  "total_completion_tokens": 0,
  "total_calls": 0,
  "pricing_note": "Cumulative MVP spend across dev, tuning, eval, and demo. Hard stop at USD 10.00.",
  "updated_at": "2026-12-03T00:00:00-08:00",
  "entries": [
    {
      "timestamp": "2026-12-03T10:00:00-08:00",
      "claim_id": "CLM-DEMO-0001",
      "stage": "extract",
      "model": "deepseek-flash",
      "base_url_host": "api.deepseek.com",
      "prompt_tokens": 520,
      "completion_tokens": 180,
      "cost_usd": 0.0012,
      "cost_source": "estimated_unreconciled",
      "pricing_reference_date": "2026-12-03",
      "latency_ms": 840,
      "retries": 0,
      "success": true
    }
  ]
}
```

### 字段说明（每条 `entries[]` 记录）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `timestamp` | `string` (ISO-8601 带时区) | 调用完成时间 |
| `claim_id` | `string` | 案件编号（或评测批次 ID） |
| `stage` | `string` | `extract` / `policy` / `baseline` / `eval` / `other` |
| `model` | `string` | 本次实际请求的 `LLM_MODEL` |
| `base_url_host` | `string` | 仅记录脱敏后的主机名（不含路径参数或凭据） |
| `prompt_tokens` | `integer` | 输入 token 数（`>= 0`） |
| `completion_tokens` | `integer` | 输出 token 数（`>= 0`） |
| `cost_usd` | `number` | 本次估算或账单费用（美元，`>= 0`） |
| `cost_source` | `string` | `provider_bill` / `provider_public_pricing` / `estimated_unreconciled` |
| `pricing_reference_date` | `string` (`YYYY-MM-DD`) | 价格表或账单参考日期 |
| `latency_ms` | `integer` | 请求端到端耗时（毫秒） |
| `retries` | `integer` | 重试次数 |
| `success` | `boolean` | 本次调用是否成功 |

---

## 4. 第 1 周本地与 Docker 启动说明

### 本地运行（仅需 Python 3.9+ 标准库）

```bash
PYTHONPATH=src python3 -m expense_audit_agent.review_ui.server
# 访问 http://127.0.0.1:8000/ 与 http://127.0.0.1:8000/health
```

### Docker 骨架（未验证）

> **注意：** 本机当前未安装 Docker，且第 1 周不运行第三方镜像；以下命令标注为「**未验证**」。

```bash
# 未验证（第 1 周未运行 Docker）
cp .env.example .env
docker compose up --build
```
