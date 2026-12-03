# 数据卡：CORD v2（Consolidated Receipt Dataset）

> **状态声明（第 1 周）：** 本文件仅完成来源、许可、署名、切分与下载步骤记录。**第 1 周不执行任何下载**；须待第 2 周获得用户书面批准后再下载。文中下载与校验命令均标注为「**未验证**」。

## 1. 基本信息

| 字段 | 内容 |
| --- | --- |
| 数据集名称与版本 | CORD v2（Consolidated Receipt Dataset, Version 2） |
| 数据类型 | 公开小票图像与 OCR／多层语义标注数据集 |
| 官方 GitHub 仓库 | [clovaai/cord](https://github.com/clovaai/cord) |
| 官方推荐 v2 托管页 | [naver-clova-ix/cord-v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2)（Hugging Face） |
| 许可证 | [CC BY 4.0](http://creativecommons.org/licenses/by/4.0/)（GitHub 许可字段 `CC-BY-4.0`，Hugging Face 页面标注 `cc-by-4.0`） |
| 许可核实状态与日期 | 已核实（2026-12-02，依据 `docs/spec.md` 第 5.1 节与附录 A 当日复核） |
| 计划本地存放路径 | `data/cord-v2/`（已在 `.gitignore` 中通过 `data/`、`cord/`、`*.parquet` 忽略，**严禁入库**） |
| 当前下载状态 | **未下载**（第 1 周禁止下载；待第 2 周用户批准后执行） |

### 关于 SROIE 的排除说明

依据 `docs/spec.md` 第 5.2 节，ICDAR 2019 SROIE 官方下载页要求注册且 2026-12-02 当日无法读取原始许可条款，第三方 Hugging Face 镜像上的 `CC-BY-4.0` 声称不足以替代官方条款。因此 **MVP 仅使用 CORD v2**，不引入 SROIE（除非用户另行在官方渠道核实许可并批准）。

---

## 2. 署名与 CC BY 4.0 使用义务

在项目 README、数据目录说明、评测报告与界面 About 中必须包含以下署名与说明：

- **署名对象：** NAVER CLOVA 与 CORD 作者（Park 等，2019），来源仓库 `https://github.com/clovaai/cord` 及数据集 `https://huggingface.co/datasets/naver-clova-ix/cord-v2`。
  - *待确认 / 待补全：* 完整论文 BibTeX 与全部合著者拼写，待第 2 周用户批准下载后对照官方仓库 README 原文核对补入，不在第 1 周凭记忆猜写。
- **许可链接：** Creative Commons Attribution 4.0 International ([CC BY 4.0](http://creativecommons.org/licenses/by/4.0/))。
- **修改声明（CC BY 4.0 要求）：** 本项目**不涂改** CORD v2 原始图像和公开 JSON 标注；我们在独立文件中通过图像 ID 关联虚构公司 `Lumen Grove Pte. Ltd.` 的报销单元数据与人工按 `policy-v0.1` 制作的合规金标准标注。
- **非背书声明：** 本项目为独立作品集项目，未获得 NAVER CLOVA 或 CORD 作者的官方认可或背书。

---

## 3. 样本构成与已知局限

- **总规模与体积：** `1,000` 条公开样本，约 `2.31 GB`（论文提到的逾 11,000 张更大数据集并未作为同等完整公开集放出；本项目仅使用此 1,000 张公开样本）。
- **版本差异：** CORD v2 相对 v1 校对过错误标注，并为 `valid_line` 增加了 `sub_group_id` 字段，是官方推荐版本。
- **语言、地区与币种：** 印尼商店与餐饮小票，币种主要为印尼盾（`IDR`）。
- **包含标注：** 小票图像、OCR 文本框及多层语义标注（如菜单明细 `menu`、小计 `sub_total`、合计 `total` 等）。
- **已知删减与局限（必须在评测报告中如实说明）：**
  1. 因印尼法律原因，论文中的部分类别未随公开集发布——尤其是 `store_info`、`payment_info`、`etc` 已从公开目标类中移除。因此商户名可能缺失或仅能从票面 OCR 文本推断，会影响商户字段准确率，亦严禁人工“编造真实店主身份或支付账号”去补全这些被删减的字段。
  2. 原始票据**不含**报销制度、员工、事由、类别、预算或是否违规标签；违规检测标注由本项目按虚构制度 `policy-v0.1` 合成并人工标定。
  3. 本项目因此**不宣称**支持中国增值税专用发票验真或银行/税务接口。

---

## 4. 官方 Train / Dev / Test 划分说明

CORD v2 官方划分共 1,000 条样本：

| 官方 Split | 样本数 | 本项目允许用途 | 本项目严格限制 |
| --- | ---: | --- | --- |
| `train` | `800` | ① 如需少量 few-shot 示例，仅可从中挑选并在 `eval/splits/split-manifest.json` 登记精确 ID；② 作为制度检查合成案件的抽样池之一 | 未登记的样本不得悄悄用作 few-shot |
| `dev`（Hugging Face 中可能名为 `validation`，下载后核实） | `100` | 字段抽取提示词、工具参数、规范化与后处理规则的**唯一调参开发集**；亦可作为制度检查合成案件的抽样池之一（与官方 `test` 严格隔离） | — |
| `test` | `100` | 仅限经用户明确批准后运行预先登记的评测脚本并查看**汇总指标** | **默认严禁打开图像、标注或逐条查看错误**；不得用于调参或制度检查开发 |

> 完整切分锁定与制度检查 held-out 封存流程见 [eval-splits.md](eval-splits.md) 与 [split-manifest.json](../eval/splits/split-manifest.json)。

---

## 5. 隐私与存储隔离检查

- 本数据集为公开基准数据集，不含用户个人数据或真实公司/店铺票据。
- `.gitignore` 已忽略 `data/`、`datasets/`、`cord/`、`raw-data/`、`receipts/`、`*.parquet`、`.local/`，避免 2.31 GB 原始数据误入 git。
- 若未来另行启动第 0 阶段真实试用，真实票据须存放于 `.local/real-trial/`，严禁与 `data/cord-v2/` 混放或混评。

---

## 6. 下载与下载后校验步骤（第 1 周禁止执行）

> **重要提醒：**
> 1. **本周（第 1 周）禁止运行以下任何命令。**
> 2. 须在第 2 周获得用户书面批准、确认本机磁盘至少有 5 GB 可用空间、并安装所需 Python 依赖后再执行。
> 3. 以下全部命令在本周均属「**未验证**」。

### 步骤 A：准备工作（第 2 周，获批后执行，未验证）

```bash
# 未验证（第 1 周未执行）
# 1. 创建隔离的本地虚拟环境（.venv 已被 .gitignore 忽略）
python3 -m venv .venv
source .venv/bin/activate

# 2. 安装 Hugging Face datasets 与图像依赖（运行前请确认版本）
pip install datasets pillow
```

### 步骤 B：下载 CORD v2 到被忽略的本地目录（第 2 周，获批后执行，未验证）

```bash
# 未验证（第 1 周未执行）
# 参考 docs/spec.md 第 5.1 节；保存到被 .gitignore 忽略的 data/cord-v2/
mkdir -p data/cord-v2
python -c "from datasets import load_dataset; ds = load_dataset('naver-clova-ix/cord-v2'); ds.save_to_disk('data/cord-v2/hf_dataset'); print({k: len(v) for k, v in ds.items()})"
```

### 步骤 C：下载后自动化核验（不打开任何 test 样本内容，未验证）

```bash
# 未验证（第 1 周未执行）
# 仅核对 split 名称与样本数量（期望 800 / 100 / 100），严禁打印 test split 的图像或 ground_truth
python -c "
from datasets import load_from_disk
ds = load_from_disk('data/cord-v2/hf_dataset')
for split_name, split_ds in ds.items():
    print(f'{split_name}: {len(split_ds)} rows, columns={split_ds.column_names}')
"
```

### 步骤 D：下载后必做收尾（第 2 周）

1. 核对官方 Hugging Face 的验证集键名（`validation` 还是 `dev`）并更新本数据卡（注明实测日期与条数）。
2. 在不打开 `test` 样本的前提下，立即按 [eval-splits.md](eval-splits.md) 完成制度检查 `policy-dev` / `policy-heldout` 的分层抽样与 SHA-256 封存。
3. 核对 `git status`（若已初始化仓库）确保 `data/cord-v2/` 中无任何文件暴露在未忽略状态。
