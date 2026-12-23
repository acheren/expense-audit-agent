# 数据卡：CORD v2（Consolidated Receipt Dataset）

> **状态声明（第 2 周已下载并封存）：** 已在用户批准后，于 `2026-12-22 PT` 通过纯标准库 HTTP 直接下载官方原始 Parquet 与元数据文件至被 `.gitignore` 忽略的 `data/cord-v2/`（**未执行任何数据集加载脚本或 `datasets` 第三方代码**），逐文件完成官方 LFS SHA-256 校验，并已立即封存官方 `test`（`chmod 0444`）及制度检查 `policy-heldout`（35 条，独立哈希封存）。

## 1. 基本信息

| 字段 | 内容 |
| --- | --- |
| 数据集名称与版本 | CORD v2（Consolidated Receipt Dataset, Version 2） |
| 数据类型 | 公开小票图像与 OCR／多层语义标注数据集 |
| 官方 GitHub 仓库 | [clovaai/cord](https://github.com/clovaai/cord) |
| 官方推荐 v2 托管页 | [naver-clova-ix/cord-v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2)（Hugging Face） |
| 许可证 | [CC BY 4.0](http://creativecommons.org/licenses/by/4.0/)（GitHub 许可字段 `CC-BY-4.0`，Hugging Face 页面标注 `cc-by-4.0`） |
| 许可核实状态与日期 | 已核实（2026-12-02，依据 `docs/spec.md` 第 5.1 节与附录 A 当日复核） |
| 本地存放路径 | `data/cord-v2/raw/`（`train` / `validation`）与 `data/cord-v2/sealed/test/`（`test`，只读 `0444`）；整体已被 `.gitignore` 忽略（`data/`、`*.parquet`），**严禁入库** |
| 当前下载状态 | **已下载并校验（2026-12-22 PT）** — 共 8 个文件，总计约 2.31 GB，Parquet 字段 `["image", "ground_truth"]` |

### 关于 SROIE 的排除说明

依据 `docs/spec.md` 第 5.2 节，ICDAR 2019 SROIE 官方下载页要求注册且 2026-12-02 当日无法读取原始许可条款，第三方 Hugging Face 镜像上的 `CC-BY-4.0` 声称不足以替代官方条款。因此 **MVP 仅使用 CORD v2**，不引入 SROIE（除非用户另行在官方渠道核实许可并批准）。

---

## 2. 署名与 CC BY 4.0 使用义务

在项目 README、数据目录说明、评测报告与界面 About 中必须包含以下署名与说明：

- **署名对象：** NAVER CLOVA 与 CORD 作者（Seunghyun Park, Seung Shin, Bado Lee, Junyeop Lee, Jaeheung Surh, Minjoon Seo, Hwalsuk Lee, 2019），官方仓库 `https://github.com/clovaai/cord` 及 Hugging Face 数据集 `https://huggingface.co/datasets/naver-clova-ix/cord-v2`。
- **官方 BibTeX（已核对）：**
  ```bibtex
  @article{park2019cord,
    title={CORD: A Consolidated Receipt Dataset for Post-OCR Parsing},
    author={Park, Seunghyun and Shin, Seung and Lee, Bado and Lee, Junyeop and Surh, Jaeheung and Seo, Minjoon and Lee, Hwalsuk},
    booktitle={Document Intelligence Workshop at Neural Information Processing Systems},
    year={2019}
  }
  ```
- **许可链接：** Creative Commons Attribution 4.0 International ([CC BY 4.0](http://creativecommons.org/licenses/by/4.0/))。
- **修改声明（CC BY 4.0 要求）：** 本项目**不涂改** CORD v2 原始图像和公开 JSON 标注；我们在独立文件中通过样本 ID 关联虚构公司 `Lumen Grove Pte. Ltd.` 的报销元数据与人工按 `policy-v0.1` 制作的合规金标准标注。
- **非背书声明：** 本项目为独立作品集项目，未获得 NAVER CLOVA 或 CORD 作者的官方认可或背书。

---

## 3. 实测样本构成与已知局限

- **总规模与实测分布：** `1,000` 条公开样本（`train: 800`、`validation(dev): 100`、`test: 100`），原始 Parquet 总计 `2,307,286,272` 字节（约 `2.31 GB`）。
- **实测 `dev` 图像与标注覆盖（仅检查 `dev`，未读取 `test` 任何行）：**
  - 图片格式：`100/100` 为 `image/png`，文件体积最小 `303 KB`、中位 `1,605 KB`、最大 `11,981 KB`。送往视觉模型前在内存中对超大图像做等比缩放与 JPEG 压缩（不改动本地原始文件）。
  - `gt_parse` 字段覆盖：`total` `98/100`、`subtotal` `67/100`、`tax` `47/100`、`line_items`（`menu`）`100/100`。
- **已知删减与局限（必须在评测报告中如实说明）：**
  1. 因印尼法律原因，论文中的 `store_info`、`payment_info`、`etc` 已从公开目标类中移除。因此 `merchant` 与 `date` 在 CORD v2 `gt_parse` 中**无金标准标注**；评测报告中对这两个字段只如实报告非空抽取率，不编造准确率，亦严禁伪造店主身份或支付账号。
  2. 原始票据**不含**报销制度、员工、事由、类别、预算或是否违规标签；违规检测标注由本项目按虚构制度 `policy-v0.1` 合成并人工标定。
  3. 币种为印尼盾（`IDR`），本项目**不宣称**支持中国增值税专用发票验真或银行/税务接口。

---

## 4. 已下载文件、官方来源 URL 与 SHA-256 校验清单

> 完整机器可读清单同步保存在 [eval/splits/split-manifest.json](../eval/splits/split-manifest.json)。所有 Parquet 文件的 SHA-256 均已与 Hugging Face 官方 LFS OID 比对一致；`test` 仅读取 Parquet Footer 元数据校验行数（`100`），**零行内容读取**。

| Split | 原始文件（Hugging Face `naver-clova-ix/cord-v2`） | 行数 | 字节数 | SHA-256 | 状态 |
| --- | --- | ---: | ---: | --- | --- |
| `meta` | [`README.md`](https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/main/README.md) | — | 27 | `835f3f7d88a86e05a882c6a6b6333da6ab874776385f85473798769d767c2fca` | 已校验 |
| `meta` | [`dataset_infos.json`](https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/main/dataset_infos.json) | — | 1,048 | `f6bf08c14985d5dfd9d26f7dcbfbe1f662891c6dadc284ecd3dc57716a49e7da` | 已校验 |
| `train` | [`data/train-00000-of-00004-b4aaeceff1d90ecb.parquet`](https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/main/data/train-00000-of-00004-b4aaeceff1d90ecb.parquet) | 200 | 490,224,630 | `da3994eee1bf9bd3c57f0d53a72c3a6812c8696c5ba26245987949ddf73483cc` | 已校验 |
| `train` | [`data/train-00001-of-00004-7dbbe248962764c5.parquet`](https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/main/data/train-00001-of-00004-7dbbe248962764c5.parquet) | 200 | 441,418,432 | `cce4def16a0d6a6c75f80be712f7494c56c318a8829b712f5c62650155c9e58e` | 已校验 |
| `train` | [`data/train-00002-of-00004-688fe1305a55e5cc.parquet`](https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/main/data/train-00002-of-00004-688fe1305a55e5cc.parquet) | 200 | 443,802,181 | `591e2db8fe8b1d364b054f46e8c375b7f00e72578914ba46a573b6858162cab2` | 已校验 |
| `train` | [`data/train-00003-of-00004-2d0cd200555ed7fd.parquet`](https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/main/data/train-00003-of-00004-2d0cd200555ed7fd.parquet) | 200 | 455,555,434 | `1ffd9de8d6fbcee7630fd4cdfedff05b9b7fabc0fae4fc17557c5fe7cf178748` | 已校验 |
| `dev` (`validation`) | [`data/validation-00000-of-00001-cc3c5779fe22e8ca.parquet`](https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/main/data/validation-00000-of-00001-cc3c5779fe22e8ca.parquet) | 100 | 242,080,800 | `0d0f6dac11fdcc549de2746aa9f53136a3bc22a2a1aff2b0b847f7622ad60c15` | 已校验（本周唯一调参集） |
| `test` | [`data/test-00000-of-00001-9c204eb3f4e11791.parquet`](https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/main/data/test-00000-of-00001-9c204eb3f4e11791.parquet) | 100 | 234,202,795 | `51c65f1788faff392abe2a0b55b023eb23e9be551c509138eaa3a832514224e7` | **已封存（`0444`，代码禁读）** |

---

## 5. 官方划分与封存执行结果

- **官方 `test`（100 条）：** 存放于 `data/cord-v2/sealed/test/test-00000-of-00001-9c204eb3f4e11791.parquet`（只读权限 `0444`）；`CordDatasetLoader` 与复核 UI 路由在代码层硬拦截任何对 `test` 的读取（抛出 `SealedSplitAccessError` / 返回 HTTP 403）。
- **制度检查 `policy-heldout`（35 条）：** 仅从 `train` + `dev` 以固定种子 `20261203` 确定性抽取（与 `policy-dev` 65 条完全互斥、与官方 `test` 零重叠），清单写入 `eval/splits/split-manifest.json`，本地只读封存文件位于 `.local/sealed/policy-heldout-gold.json`（SHA-256 `4d294ea1ad83ee35bae547d50020c21770e5b215d43f0fa770515a23a9d24cf4`）。
- **可复现的直下与校验命令（已于 2026-12-22 验证通过，不执行任何第三方数据集加载脚本）：**
  ```bash
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src .venv/bin/python -m expense_audit_agent.data.cord
  ```
