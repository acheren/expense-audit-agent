# Antigravity 第 1 周开工命令

把下面整段作为给 Antigravity 的第一条任务（不要改范围）。在用户把说明书放到项目里的 `docs/spec.md` 之后再发出。

---

请只做 expense-audit-agent 的第 1 周任务，不要提前做第 2–7 周，也不要开始「第 0 阶段真实试用」。

工作目录：`~/Documents/Projects/expense-audit-agent`（若目录不存在可以创建）。先只在本地放文件。

开工前先完整阅读：

- `AGENTS.md`
- `PLAN.md`（含里程碑和交接日志格式）
- `docs/spec.md`（项目说明书，由用户放入；以这一份为准）

本周要做的事：

1. 建立项目骨架和文档：确保 `AGENTS.md`、`PLAN.md`、`CLAUDE.md`、`GEMINI.md`、`.gitignore` 就位；新增不含密钥的 `.env.example`，列出 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`。
2. 写虚构的《Lumen Grove 差旅与费用报销制度》和员工表初稿，条款编号冻结为某一版（例如 `policy-v0.1`）。全部数据必须是虚构的，不得使用真实公司、真实员工或真实票据。
3. 准备数据卡模板，以及 CORD v2 的来源、许可（CC BY 4.0）、署名和官方 train/dev/test 划分说明。写下下载步骤，但本周不要下载数据集。
4. 锁定字段抽取对官方 split 的使用约定（dev 调参，test 默认不看）。制度检查 held-out 的封存方法写清楚；清单可在下载后再填。
5. 为本系统写 Docker 骨架，以及一个健康检查或空的复核页。加上 i18n 目录（至少 `en` 与 `zh-CN`），让界面能切换几句占位文案。实现 OpenAI 兼容客户端的空壳（只读上述三个环境变量，本周不要发起真实模型调用）。约定累计预算的本地记录格式（例如 `.local/llm-usage.json`，该目录须被忽略），并写明 MVP 总预算上限是 10 美元。

硬性限制：

- 不 `git commit`，不 `git push`，不创建远程仓库。
- 不运行第三方代码，不克隆或启动 ERPNext／HRMS／LiteLLM 等，不 `docker compose up` 第三方镜像，不下载 CORD 或其他数据，不注册任何服务，不读取或不打印 `.env`、密钥、token、cookie。
- 模型调用不绑定 OpenRouter，不依赖 `ai-service-gateway`。
- 不确定的事写「待确认」，没跑过的命令标「未验证」。不要猜。

收工前必须在 `PLAN.md` 的「交接日志」末尾追加一条（只追加，不改前人条目），格式为：

```
### YYYY-MM-DD HH:MM PT · Antigravity
- 做了：……
- 没做完 / 卡住：……
- 决定及理由：……
- 下一步 / 建议谁接：……
```

追加后，用一段短中文清单向用户汇报：新建或改动了哪些文件、验收是否达到第 1 周标准、有什么待确认事项。
