# expense-audit-agent 计划与交接

周期从用户批准开工日起算，共 **7 周**（原 6 周，因界面 i18n、中英 README 和中英录屏／字幕而延长，以免压缩评测隔离与 ERP 审查）。第 0 阶段真实试用不排进这 7 周。

说明书：`docs/spec.md`（由用户放入）。规则：`AGENTS.md`。

## 当前状态

- 日期：2026-12-02（美国太平洋时间）
- 状态：说明书已批准并完成修订；本地仓库尚未创建。
- 下一行动：用户将 `docs/spec.md` 放入 `~/Documents/Projects/expense-audit-agent` 后，按 `antigravity-prompt.md` 启动第 1 周。第 1 周不 commit、不 push、不运行第三方代码、不下载数据集、不发起模型调用。

## 已决定

- 2026-12-03 PT：模型接口走 OpenAI 兼容三项配置 `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`；用户选定 `LLM_MODEL=deepseek-flash`、`LLM_BASE_URL=https://api.deepseek.com`；密钥由用户自己在本地 `.env` 填写，不进聊天、不进仓库；MVP 总预算上限 10 美元，超了停下问用户；数据全部虚构；不依赖 ai-service-gateway；ERP Docker 是否做推迟到第 5 周，备选是 mock 接口；README 与界面均中英双语。
- 2026-12-22 PT：因直连 `api.deepseek.com` 在本机 TUN 网络环境出现 TLS 握手断开，本地 `.env` 与 `.env.example` 默认配置切换为 OpenRouter 兼容端点 `LLM_BASE_URL=https://openrouter.ai/api/v1` 与 `LLM_MODEL=deepseek/deepseek-v4.1-flash-1214`（代码仍保持纯 OpenAI 兼容解耦，仅读三个环境变量，不绑定 OpenRouter SDK）；`anthropic/claude-fable-5.2` 仅保留到最终评测使用，不在日常开发/调参中调用；第 2 周花费硬上限 2.00 美元、累计达 1.50 美元立即停跑汇报。

## 里程碑与验收

### 第 1 周：仓库骨架、制度与数据卡、切分锁定

- 建立本地目录骨架与文档（`AGENTS.md`、`PLAN.md`、`CLAUDE.md`、`GEMINI.md`、`.gitignore`、`.env.example`）。
- 虚构制度与员工表初稿（如 `policy-v0.1`）。
- 数据卡模板和 CORD v2 下载说明；锁官方 split 的使用约定。本周不下载数据、不跑第三方。
- Docker 与空复核页或健康检查骨架；i18n 占位（`en` / `zh-CN`）；OpenAI 兼容客户端空壳与预算记录格式。
- **验收：** 只读文档能说清数据来源、测试集不看、`LLM_*` 配置和 10 美元预算规则；无密钥、无大数据文件；界面能切换中英文占位文案。

### 第 2 周：抽取管道与开发集指标

- 用户批准后下载 CORD v2，封存 test 与制度检查 held-out。
- 实现抽取与规范化；预算计数器可用。只在官方 `dev`（及已声明的 train 示例）上调参。
- **验收：** dev 评测可重复；规范化函数有测试；仍未看官方 test；客户端读环境变量而非写死供应商。

### 第 3 周：制度检查、合成标注、确认界面

- 完成开发集违规标注；实现政策检查与确定性工具；确认流程中英文齐全。
- **验收：** 手工走查出处正确；无 ERP 也能演示确认前步骤；中英文都能走通。

### 第 4 周：护栏、评测脚手架、基线

- 注入测试、日志脱敏、费用与延迟；用模拟累计值验证满 10 美元会停。
- 纯提示词基线，以及适用时的全文 vs 检索对比。held-out 保持隔离。官方 test 第一次汇总可在本周末或第 7 周进行，须用户同意，不得为调参提前逐条看。
- **验收：** 可重复的评测入口、失败案例模板、开发集基线对照、可查询累计费用。

### 第 5 周：ERP 集成（先审查，再经用户批准后启动）

- 克隆 `frappe_docker` 等到 `~/Documents/Clones/`，审查将运行的 Docker 配置、对外请求、镜像和自写适配器，提交用户批准后再启动。
- 只创建 Draft Expense Claim，不自动 Submit。
- **验收：** 确认后 ERP 中出现 Draft（截图或短视频）；手册写明启动卡点。若环境受阻，须用户同意后才能降级为适配器加契约测试。

### 第 6 周：双语文档与界面核对

- 互链且对等的 `README.md` 与 `README.zh-CN.md`；上线手册、中英使用说明、访谈纪要、ROI 模板；通核 i18n。
- 评测报告初稿。
- **验收：** 只读中文或只读英文 README 都能理解启动与演示；界面切换无阻塞性缺失。

### 第 7 周：录屏与交付收口

- 两分钟演示：中英各一版，或一版配另一语言字幕。
- 补完评测报告与费用说明；全仓库检查无密钥、无真实数据。
- **验收：** 按任一语种 README 走通演示；能讲清自研与上游、数字如何测得。

## 交接日志（只追加）

格式如下。不要改、不要删前人写过的条目。纠正请另追加一条。

```
### YYYY-MM-DD HH:MM PT · 署名
- 做了：……
- 没做完 / 卡住：……
- 决定及理由：……
- 下一步 / 建议谁接：……
```

（尚无条目。第 1 周收工时由执行的 agent 追加第一条。）


### 2026-12-03 07:12 PT · Antigravity
- 做了：完成第 1 周全部交付物——新增 `.env.example`、`Dockerfile`、`docker-compose.yml`、`pyproject.toml`；冻结虚构制度 `policy/policy-v0.1.md`（及 `.clauses.json`）与 12 人虚构员工表 `policy/employees-v0.1.{json,csv}`；编写 `docs/data-card-template.md`、`docs/cord-v2-data-card.md`（含未执行的下载步骤）、`docs/eval-splits.md` 与 `eval/splits/split-manifest.json`；编写 `docs/llm-and-budget.md`、`i18n/{en,zh-CN}.json`、OpenAI 兼容客户端空壳（`src/.../llm/client.py`）、`.local/llm-usage.json` 预算护栏（`src/.../obs/budget.py`，10 美元硬停）及健康检查与可切中英文空复核页（`src/.../review_ui/`）；14 项单元测试在 Python 3.9.6 全部通过。
- 没做完 / 卡住：无阻塞；因本机未安装 Docker/Node 且第 1 周禁止下载数据或启动第三方栈，`docker compose up --build` 与 CORD v2 下载/封存命令均标「未验证」；待确认项：是否批准第 2 周下载 CORD v2、`policy-v0.1` 阈值与固定评测汇率是否需调整、官方 `test` 首次评测安排在第 4 周还是第 7 周、第 2–3 周是否仍保留零依赖前端或改用 TypeScript/FastAPI。
- 决定及理由：第 1 周后端与空复核页采用 Python 3.9+ 标准库零依赖实现，否决了直接引入 FastAPI + Node/TypeScript 前端（因本机缺 Node/Docker 且第 1 周不拉第三方包，标准库可在本地直接验证 `/health`、i18n 切换与客户端空壳）；虚构制度放 `policy/`、切分清单放 `eval/splits/`，否决了放入 `data/`（因 `.gitignore` 已忽略 `data/` 以防 CORD 大文件误入库）；附录 A 采用固定虚构评测汇率（`1 SGD = 12,000 IDR`），否决了模拟实时汇率接口以保证评测确定性且不假装真实汇率源。
- 下一步 / 建议谁接：待用户验收第 1 周并书面批准下载 CORD v2、在本地 `.env` 填入 `LLM_API_KEY` 后，由 Antigravity 或其他编码 agent 接手第 2 周（下载并封存 `test` / `policy-heldout`、实现抽取管道与 `dev` 指标）。


### 2026-12-09 22:06 PT · Antigravity
- 做了：核验项目独立 Python 3.12.13 `.venv`（未改动系统 Python 3.9.6）；升级 `src/expense_audit_agent/obs/budget.py`（增加第 2 周 1.50 美元软停、脱敏函数与公开标价估算）与 `src/expense_audit_agent/llm/client.py`（接通标准库 HTTP 真实调用、超时、有限重试、请求/响应脱敏与预算记账），新增纯标准库合成小票探针 `src/expense_audit_agent/llm/probe.py`；18 项单元测试全部通过；执行第 0 步探针并记入 `.local/llm-usage.json`（累计费用 0.00 美元）。
- 没做完 / 卡住：卡在第 0 步能力探针——请求 `api.deepseek.com:443` 在 TLS 握手阶段断开（Python 报 `SSL: UNEXPECTED_EOF_WHILE_READING`，`curl -v` 显示解析至 TUN fake-IP `198.18.0.107:443` 且在 ClientHello 后报 `SSL_ERROR_SYSCALL`），同环境访问 `huggingface.co` 返回 HTTP 200；尚未到达 DeepSeek 服务端故未能验证 `deepseek-flash` 图片支持；按第 0 步硬规则已立即停下，未下载 CORD v2、未安装第三方包、未执行 git commit。
- 决定及理由：严格遵守第 0 步“报错即停、不自选备选”及不绕过代理/网络边界的规则，未尝试修改 DNS/代理或跳过探针直接下载数据；客户端保持纯标准库 `urllib.request` 实现，否决引入额外 HTTP SDK 以最小化第三方依赖。
- 下一步 / 建议谁接：待用户排查本机代理/TUN 对 `api.deepseek.com` 的分流规则（如设为直连或更换节点）或从汇报的备选方案中指定路径后，由 Antigravity 重跑第 0 步探针再继续第 2 周交付。


### 2026-12-22 23:33 PT · Antigravity
- 做了：完成第 2 周全部交付——更新 `.env.example`、`PLAN.md`、`docs/llm-and-budget.md` 默认配置为 OpenRouter + `deepseek/deepseek-v4.1-flash-1214`（注明 `anthropic/claude-fable-5.2` 仅保留到最终评测，客户端保持纯 OpenAI 兼容解耦）；通过 Step 0 视觉探针（合成小票 JSON 100% 准确，单次 `$0.0001062`）；纯标准库直下 CORD v2 全部 8 个官方文件（约 2.31 GB，未执行任何数据集加载脚本）并校验 SHA-256，封存官方 `test`（`data/cord-v2/sealed/test/`，`0444`）与 35 条 `policy-heldout` 清单（`eval/splits/split-manifest.json`），补完 `docs/cord-v2-data-card.md`；实现抽取流水线 `src/expense_audit_agent/extract/`、规范化/匹配函数、可重复 `dev` 评测 `src/expense_audit_agent/eval/dev_eval.py` 与支持原图预览的双语复核页；跑通 10 张冒烟（`dev-smoke-v0.1`）与完整 100 张 `dev` 基线（`dev-v0.1` 及修复空内容/截断重试后的 `dev-v0.2`：`json_valid=100%`、`total EM=100%`、`subtotal EM=97.01%`、`tax EM=97.87%`、`line_items F1=79.96%`），累计花费仅 `$0.019604`（远低于 `$1.50` 停跑线）；`pytest` 43/43 全部通过并在本地 `main` 提交。
- 没做完 / 卡住：无阻塞；官方 `test` 与 `policy-heldout` 全程未触碰；Docker 与 ERP 仍按计划留至第 5 周。
- 决定及理由：在 `.venv` 中仅新增 `pyarrow==27.0.0`（读 Parquet，标准库无实现）、`pillow==13.0.0`（内存缩放压缩最大达 11.98 MB 的 PNG 小票，标准库无图像编解码）与 `pytest==9.2.0`（用户指定测试框架），否决引入 `datasets` 加载器与厂商专用 SDK 以遵守红线；在 `dev-v0.1` 发现 6 条空 `content`/截断失败后仅对客户端补充空响应重试及 `max_tokens=2048` 产出 `dev-v0.2`（保留两版结果对照）；`.gitignore` 中 `data/` 改为根锚定 `/data/` 以避免误忽略 `src/expense_audit_agent/data/` 同时确保 `/data/` 仍 100% 忽略。
- 下一步 / 建议谁接：进入第 3 周（制度检查引擎、确定性工具、65 条 `policy-dev` 合成合规标注、审计日志与双语人工确认界面），由 Antigravity 或其他编码 agent 接手。


### 2026-12-22 23:54 PT · Antigravity
- 做了：完成第 3 周全部交付——按 append-only 更新 `eval/splits/split-manifest.json`（`test_first_eval_timing` 锁定为 `WEEK7_ONLY_AFTER_USER_APPROVAL`）；实现纯确定性制度检查引擎与工具 `src/expense_audit_agent/policy/{catalog,tools,engine}.py`（覆盖 `policy-v0.1` 全部 30 条冻结条款原文摘录、附录 A 固定汇率、金额/勾稽/禁报品目/黑名单/重复检测/提示注入护栏及仅 `docstatus=0` 的 ERP Draft 预览）；基于锁定 65 条 `policy-dev` 生成 100% 虚构合成标注 `eval/policy_dev/policy-dev-v0.1.json` 并跑出可重复评测报告 `eval/results/policy-dev-v0.1.{json,md}`（三分类准确率 `98.46%`、违规 F1 `98.31%`、条款引用 Micro F1 `98.08%`、有效出处率 `100%`，含 2 条诚实的混合语义边界漏报）；实现追加写 JSONL 审计日志 `src/expense_audit_agent/obs/audit_log.py`（存 `.local/audit-log.jsonl` 含脱敏）；升级双语复核 UI 与 `i18n/{en,zh-CN}.json` 打通无 ERP 全流程人工确认（批准/驳回/改字段重跑规则、Draft 预览、审计时间线、只读角色与封存集 403 硬拦截）；`pytest` 56/56 通过，本周 API 额外花费 `$0.00`，零新增依赖，并在本地 `main` 提交。
- 没做完 / 卡住：无阻塞；官方 `test` 与 35 条 `policy-heldout` 哈希校验均完好且全程未触碰；Docker 与 ERP 仍留至第 5 周。
- 决定及理由：第 3 周规则检查保持纯确定性 Decimal 算术与冻结条款精准映射（零 LLM 算术或编造条款号），并在 `policy-dev` 中有意保留 2 条混合语义边界案例（`DEPT02` 简写代码与 `MAKOLI` 韩式米酒），否决用硬编码特例刷到 100% 以便在第 4 周真实对比纯提示词/混合基线；复核 UI 延续零 Node 静态页方案且仅对 `policy-dev` 内存副本应用编辑，确保磁盘金标准不可变且零新增包。
- 下一步 / 建议谁接：进入第 4 周（提示注入红队用例集、日志脱敏核验、满 10 美元预算停跑演练、纯提示词基线及全文 vs 检索对比评测脚手架，继续隔离 `test` 与 `policy-heldout`），由 Antigravity 或其他编码 agent 接手。


### 2026-12-23 00:24 PT · Antigravity
- 做了：完成第 4 周全部交付——补强全链路脱敏（增加 `LLM_API_KEY=` 与 `Cookie/Set-Cookie` 规则）并实现可查询预算/延迟 CLI `python -m expense_audit_agent.obs.budget --summary`；升级 `policy/tools.py` 中英文提示注入护栏（`LG-EXP-8.2`）并构建 12 条中英文注入对抗集 `eval/guardrails/injection-cases-v0.1.json`（实测 `week4-injection-v0.1`：`deterministic` 越权拦截率 `100%` / `LG-EXP-8.2` 触发率 `100%` / Draft `docstatus=0` `100%`；`prompt-full` 越权拦截率 `100%` / 零密钥泄露 `100%` / `8.2` 显式引用 `83.33%`）；在 65 条 `policy-dev` 上实现并实跑 `prompt-full` 与轻量检索 `prompt-retrieval`（Top-8）基线，构建统一可重复评测 CLI `src/expense_audit_agent/eval/run_eval.py`（运行前自动校验封存哈希）与标准化失败案例模板，产出三方案对比报告 `eval/results/week4-baselines-v0.1.{json,md}`（准确率 `deterministic 98.46%` vs `prompt-full 86.15%` vs `prompt-retrieval 81.54%`，三路幻觉条款率均 `0.00%`）；模拟 `$10.00` 硬停验证通过；`pytest` 61/61 全通过，零新增依赖，本周 API 实花 `$0.064974`（累计 `$0.084578`），并在本地 `main` 提交。
- 没做完 / 卡住：无阻塞；官方 `test`（锁定至第 7 周）与 35 条 `policy-heldout` 全程封存完好、SHA-256 校验通过。
- 决定及理由：首次实跑 `prompt-full` 时 `max_tokens=768` 因模型内部推理 token 计入上限导致 33 条 `finish_reason='length'` 截断，调整为 `max_tokens=2560` 后复用 32 条有效记录补跑并跑完 `prompt-retrieval`，否决了保留低 `max_tokens` 截断结果以保证三路对比的科学公平性；`prompt-retrieval` 仅用零依赖确定性类别+关键词打分召回 Top-8，否决引入外部向量库/Embedding 依赖，实测节省 `59.6%` 总 Token 与 `23%` p50 延迟但违规召回由 `93.33%` 降至 `83.33%`，如实记入报告。
- 下一步 / 建议谁接：进入第 5 周（先克隆 `frappe_docker` 等至 `~/Documents/Clones/`，完成将运行的 Docker 配置、对外请求、镜像和自写适配器审查清单并提交用户书面批准后再启动 ERPNext + Frappe HRMS，实现 Draft-only 报销单写入），由 Antigravity 或其他编码 agent 接手。


### 2026-12-23 01:09 PT · Antigravity
- 做了：完成第 5 周真实 ERPNext + Frappe HRMS Draft-only 对接——新增幂等初始化 CLI `src/expense_audit_agent/erp/bootstrap.py`（初始化合成公司 `LumenGrid Technologies`、员工 `Alex Chen`/`HR-EMP-00001`、7 类 `Expense Claim Type` 并将专用机器人凭证以 `0600` 仅写入被忽略的 `.local/erpnext.env`）；新增严格仅草稿适配器 `src/expense_audit_agent/erp/erpnext_client.py`（`ERPNextClient` 与离线 `StubERPClient`，强制 `docstatus=0`、拦截 `LG-EXP-8.2`、基于 `[expense-audit-agent:claim_id=...]` 幂等防重）；在 `obs/budget.py` 补强 Frappe `token <key>:<secret>` 脱敏并在 `obs/audit_log.py` 记录 `erp_doc_name`/`docstatus`/`deduplicated`/`reviewer_action`；接通双语复核 UI（`src/expense_audit_agent/review_ui/server.py` 与 `i18n/{en,zh-CN}.json`）；实测本地 `127.0.0.1:8080` 真实创建 2 张 Draft 报销单（`HR-EXP-2026-00001`、`HR-EXP-2026-00002`）、重推防重与 REST 回查（`docstatus=0`），产出脱敏报告 `eval/results/week5-erpnext-v0.1.md`；新增离线契约测试 `tests/test_week5_erpnext.py`，全量 `pytest` 67/67 通过，零新增依赖，本周 API 花费 `$0.00`（累计 `$0.084578`），并在本地 `main` 提交。
- 没做完 / 卡住：无阻塞；官方 `test` 与 35 条 `policy-heldout` 保持 `0444` 只读与原 SHA-256 完好未触碰。
- 决定及理由：保持纯 Python 3.12 标准库实现 HTTP REST 适配器与契约测试，否决引入第三方 Frappe/HTTP SDK 以维持零新增依赖；容器内初始化采用单行 base64 `exec(..., {})` 传入 `bench console`，否决多行直接管道输入（避免 IPython 自动缩进与推导式作用域异常）；Review UI 在用户未配置或 ERPNext 离线时不静默伪造实时写入，而是返回 HTTP 503 并提示显式切换 `Stub` 离线演示模式；注：实际复核服务路径为 `src/expense_audit_agent/review_ui/server.py`（非 `review/server.py`）。
- 下一步 / 建议谁接：进入第 6 周（互链且对等的 `README.md` 与 `README.zh-CN.md`、上线与启动排障手册、中英使用说明、访谈纪要、ROI 模板、通核 i18n 与评测报告初稿），由 Antigravity 或其他编码 agent 接手。


### 2026-12-23 01:29 PT · Antigravity
- 做了：完成第 6 周全部双语旗舰与深度工程文档交付——新建互链双语 `README.md` 与 `README.zh-CN.md`（含 Mermaid 架构图、基于 `eval/results/` 实测数据的 4 组汇总表、零 Docker 离线 Stub 与本地真实 ERPNext 双启动路径及仓库地图）；新建 4 组中英成对深度文档 `docs/architecture.{md,zh-CN.md}`、`docs/threat-model.{md,zh-CN.md}`、`docs/failure-cases.{md,zh-CN.md}` 与 `docs/demo-runbook.{md,zh-CN.md}`；通核前后端 i18n 并修复 `app.js` 4 处细节硬编码英文（补全双语键、启用闲置键 `review.claim_notes`、补全类别下拉项）；新增自动化质检测试 `tests/test_week6_docs_and_i18n.py`（键位/占位符/零孤立键/零死链/零本机路径与密钥扫描）；全量 `pytest` 72/72 离线通过，零新增依赖，本周 API 花费 `$0.00`（累计 `$0.084578`），并在本地 `main` 提交。
- 没做完 / 卡住：无阻塞；官方 CORD v2 `test`（100 张）与 35 条 `policy-heldout` 保持 `0444` 只读与原 SHA-256 完好未触碰。
- 决定及理由：所有文档指标严格取自 `eval/results/` 已落盘实测报告并坦诚复盘 `dev-v0.2` 明细行 F1、`CLM-PDEV-017` / `CLM-PDEV-054`、`max_tokens` 截断、`prompt-retrieval` 召回下降与 2/12 注入漏引，否决任何美化或提前解封 `test`；`test_week6_docs_and_i18n.py` 同时校验前端 `data-i18n`/`t()` 引用与零未使用孤立键，确保后续迭代不出现漏翻或死链。
- 下一步 / 建议谁接：进入第 7 周收口（待用户书面同意后，用最终评估模型/配置对封存的官方 `test` 与 35 条 `policy-heldout` 执行单次最终评测、产出终版评测与费用报告，并按 `docs/demo-runbook.{md,zh-CN.md}` 完成 2 分钟双语演示录屏与全仓终审），由 Antigravity 或其他编码 agent 接手。


### 2026-12-23 02:18 PT · Antigravity
- 做了：完成第 7 周唯一一次双模型最终评测收官——在 `eval/splits/split-manifest.json` 记录正式解封授权，为 `cord.py` / `dev_eval.py` / `run_eval.py` 补充只读 `--allow-unsealed-final-eval` 与 `--model` 开关（默认与 Review UI 封存路由继续硬拦截），盲生成 35 条 `eval/policy_heldout/policy-heldout-v0.1.json` 后严格执行看分后零调参铁律：全量跑通 `policy-heldout`（35/35：`deterministic` 94.29% Acc / 93.33% F1 / `$0.00`、`deepseek prompt-full` 80.00% / 90.32%、`deepseek prompt-retrieval` 74.29% / 81.25%）与官方 CORD v2 `test`（100/100 @ `deepseek/deepseek-v4.1-flash-1214`：99.00% JSON、98.95% total EM、92.31% subtotal、97.56% tax、76.38% line_items F1，仅 `$0.020377`）；在 `$1.60` 本轮上限内安全完成 `anthropic/claude-fable-5.2` 确定性前缀对照（`policy-heldout` `n=6/35` 83.33% Acc 且在 `CLM-PHO-005` 识破 `M/POKO` 纸尿裤、`test` `n=12/100` 四主字段全 100% EM 与 79.17% line_items F1，同前缀与 DeepSeek 打平但贵 213 倍）；产出终版报告 `eval/results/week7-final-eval-v1.0.{json,md}` 并同步更新双语 `README.md` / `README.zh-CN.md`；本周实花 `$1.489311`（7 周总计 `$1.573889 / $10.00`，零 402），零新增依赖，`pytest` 72/72 全通过并在本地 `main` 提交。
- 没做完 / 卡住：无阻塞；2 分钟录屏待用户按 `docs/demo-runbook.{md,zh-CN.md}` 实际录制；两封存原件仍保持 `0444` 只读与原 SHA-256 完好。
- 决定及理由：经实测 OpenRouter 上 `anthropic/claude-fable-5.2` 单次 `prompt-full` 为 `$0.118–$0.141`、单张 `test` 实拍为 `$0.041–$0.044`（且未命中跨请求提示词缓存），全量 35+100 条将超 `$8.50` 必触发 402；按预算护栏将全量留给 DeepSeek 并为 Claude 分配均衡确定性前缀（`n=6/35` 与 `n=12/100`），同时报告同前缀 1:1 公平对照，严守零调参、零美化与零 402。
- 下一步 / 建议谁接：7 周 MVP 工程、实测与双语文档已全部收官；后续由用户按 `docs/demo-runbook.{md,zh-CN.md}` 录制 2 分钟中英演示视频，并在审阅本地 `main` 后决定何时自行推送远程仓库。
