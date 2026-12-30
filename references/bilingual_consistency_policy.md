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

## 3. 非破坏性增量合并、`--autofix` 边界与产物契约

- **首轮完整落盘 + 逐项隔离回滚**：步骤 1（`harvest`）即确定性落盘全部 12 份通过核验的交付件及压缩版 `result.json`（`<= 18,500 B`）；步骤 4（`finalize --autofix`）对可选轻量增量 `/app/work/agent_overlay.json`（`<= 2,500 B`）执行逐项不变量校验，仅合并通过检查的改进项，对翻转不等号、循环定义或向无证据待补证项写入推测定义的违规单项自动孤立回滚至步骤 1 基线，绝不破坏其余已核验词条。
- **磁盘完整 + `result.json` 严格控长**：磁盘落盘 7 份标准文件（`terms.json`、`pending.json`、`sources.json`、`evidence.json`、`changes.json`、`run-log.json`、`summary.md`）+ 4 份增强产物（`terminology.tbx`、`glossary.csv`、`consistency_audit.json`、`raw/raw_automatic_snapshot.json`）；`result.json` 始终以无多余空格压缩 JSON 输出，严格控长在 `<= 18,500 B` 内并 100% 展平锚点与 `output_contract` 全部根键。
