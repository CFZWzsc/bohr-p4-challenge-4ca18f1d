# 双语术语一致性审计策略与交付契约细则

## 1. 五维跨章节术语一致性审计（`consistency_audit.json`）

终检引擎在核验基础外键、量化守恒与逐字引文的同时，对正式词表、修订历史、交付正文（`summary.md`）及可选手稿章节执行五项确定性扫描（零异常时诚实输出空数组 `[]`，且所有定位均指向真实交付件或输入手稿章节，绝不出现内部工作文件名）：

1. **`synonym_drift`（同义漂移）**：检测语料中同一中文词对应多个英文括注译法却未完整登记于 `aliases`，或手稿不同章节交替使用首选表达与非首选变体。
2. **`abbr_first_use`（缩写首次未展开）**：检测已收录缩写（如 `QFLS`、`FSC`、`BET` 等）在手稿章节中首次出现前未以 `Full Name (ABBR)` / `全称（ABBR）` 形式展开。
3. **`unit_symbol_drift`（符号与 SI 单位混用）**：检测同一物理量记号在同一词库或跨章节中混用（如 `°C` 与 `℃`、`μm` 与 `um`、`cm³/g` 与 `cm3/g`、`p/p₀` 与 `p/p0`），并给出推荐标准 SI 符号。
4. **`deprecated_variant_leak`（弃用词形回流）**：检测已标为 `deprecated_aliases` 或在合并记录中被替代的旧词形是否仍出现在其他词条释义、使用边界或手稿段落中。
5. **`bilingual_alignment_mismatch`（中英配对偏差）**：将正式条目的 `(zh, en)` 与同语境原文括注映射比对，标记与语料括注矛盾的配对，或仅绑定单语来源而缺乏同语境双语桥接的条目。

## 2. 证据类型、旧 ID 延续与五类标准缺口口径

- `evidence[].support_type` 仅允许 `definition`、`bilingual_mapping`、`term_usage`。正式收录条目至少须绑定 1 条 `definition` 或 `bilingual_mapping`；仅见关键词（`term_usage`）不得直接入正式库。
- `audit`/`maintain` 模式下须保留 `existing-evidence.json` 中的有效旧 `evidence_id`（如 `EV-OLD-01`），仅剔除悬空失效旧编号，新增证据按 `EV-NEW-01`、`EV-NEW-02` 顺编。
- `pending.json` 的 `status_reason` 必须明确包含五类标准缺口码之一：`missing`、`unread`、`access_failed`、`concept_mismatch`、`ambiguous_request`，且无证据条目 `definition` 必为空 `""` 并严禁附加 `administrative_status`。

## 3. Paradigm-1 分写推理、`excerpt_id` 引文注入与产物契约

- **分片建档 + 双压缩 JSON 分写 + 确定性注入终检**：轮次 1（`harvest`）输出零截断分片档案（`/app/work/atlas_index.md` 与 `/app/work/atlas_chunk_01..NN.md`，每片 `<= 6,000 B`）及阶段性 `status="partial"`；轮次 3A 拆分为两份单行压缩 JSON：`/app/work/atlas_terms.json`（`<= 6.5 KB`）与 `/app/work/atlas_evidence_changes.json`（`<= 6.5 KB`，省略 `quote`/`locator` 由终检器按 `excerpt_id` 自动注入 100% 逐字原文），轮次 3B 产出 `/app/work/atlas_evolution_report.md`（`<= 8.5 KB`）；轮次 4（`finalize --autofix`）保留模型主干成果并自动注入引文、延续有效旧 `evidence_id`、清洗过长非别名短语、对齐近逐字引文、修复翻转不等号并回填漏记变更请求，恒以退出码 `0` 升级至终态 `status="answered"`。
- **磁盘完整 + 零草稿泄露 + `result.json` 控长**：磁盘落盘 12 份标准产物（含 `raw/raw_automatic_snapshot.json` 与 `run-log.json` 中的离线输入 `input_files_sha256` 及 `source_card_paths` 溯源），所有交付件严禁泄露任何 `/app/work/*` 内部文件名；`result.json` 始终单行压缩 `<= 18,500 B` 且 100% 保留锚点与 `output_contract` 全键。
