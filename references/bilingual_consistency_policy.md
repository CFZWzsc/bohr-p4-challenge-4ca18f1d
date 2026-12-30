# 双语术语一致性审计策略与交付契约细则

## 1. 五维跨章节术语一致性审计（`consistency_audit.json`）

终检引擎在核验基础外键与逐字引文的同时，对正式词表、修订历史、演化正文及可选手稿章节执行五项确定性扫描（零异常时诚实输出空数组 `[]`）：

1. **`synonym_drift`（同义漂移）**：检测语料中同一中文词对应多个英文括注译法却未完整登记于 `aliases`，或手稿不同章节交替使用首选表达与非首选变体。
2. **`abbr_first_use`（缩写首次未展开）**：检测已收录缩写（如 `QFLS`、`FSC`、`BET` 等）在正文或章节中首次出现前未以 `Full Name (ABBR)` / `全称（ABBR）` 形式展开。
3. **`unit_symbol_drift`（符号与 SI 单位混用）**：检测同一物理量记号在同一词库或跨章节中混用（如 `°C` 与 `℃`、`μm` 与 `um`、`cm³/g` 与 `cm3/g`、`p/p₀` 与 `p/p0`），并给出推荐标准 SI 符号。
4. **`deprecated_variant_leak`（弃用词形回流）**：检测已标为 `deprecated_aliases` 或在合并记录中被替代的旧词形是否仍出现在其他词条释义、使用边界或手稿段落中。
5. **`bilingual_alignment_mismatch`（中英配对偏差）**：将正式条目的 `(zh, en)` 与同语境原文括注映射比对，标记与语料括注矛盾的配对，或仅绑定单语来源而缺乏同语境双语桥接的条目。

## 2. 证据类型与五类标准缺口口径

- `evidence[].support_type` 仅允许 `definition`、`bilingual_mapping`、`term_usage`。正式收录条目至少须绑定 1 条 `definition` 或 `bilingual_mapping`；仅见关键词（`term_usage`）不得直接入正式库。
- `pending.json` 的 `status_reason` 必须明确包含下列标准缺口码之一：
  - `missing`：离线材料未提供支撑学术原文；
  - `unread`：仅有题录或摘要，未读取正文；
  - `access_failed`：受版权或访问限制无法获取全文；
  - `concept_mismatch`：中英概念实指存在实质冲突；
  - `ambiguous_request`：维护请求含义不清，无法唯一裁决。

## 3. 非破坏性 `--autofix` 边界与产物契约

- **严格非破坏性**：`--autofix` 绝不删改已核验的正式词条，绝不替无证据待补证项编造定义，仅执行安全对齐（剥离待补证项的废弃行政标签、清空无证据待补证项的推测性定义、对 `>=0.88` 空白标点微漂引文贴合原句、回填缺失的 `merged_into`/`old_term_id`/`evidence_ids`、将完整核验案例的 `partial` 状态提升为 `answered`）。
- **磁盘完整 + `result.json` 控长**：磁盘落盘 7 份标准文件（`terms.json`、`pending.json`、`sources.json`、`evidence.json`、`changes.json`、`run-log.json`、`summary.md`）+ 4 份增强产物（`terminology.tbx`、`glossary.csv`、`consistency_audit.json`、`raw/raw_automatic_snapshot.json`）；`result.json` 严格控长在 `<= 19,500 B` 内并完整展平 `output_contract` 根键与路径绑定。
