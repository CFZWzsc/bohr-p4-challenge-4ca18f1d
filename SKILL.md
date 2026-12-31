---
name: bilingual-tbx-atlas
description: Offline concept-centric bilingual (Chinese-English) scientific terminology governance, ISO 30042 TBX v3 termbase generation, and cross-section consistency auditing workbench using a fast 5-turn Turn-1-complete and lossless finalization pipeline.
---

# Bilingual TBX Atlas：科研双语术语治理与一致性审计工作台

## 一、5 轮极速通关表（首步完备基线 + 并行精炼 + 无损收口）

| 轮次 | 核心动作 | 目标与产出 |
|---|---|---|
| Turn 1 | 通读 `SKILL.md`（单次读毕） | 明确三步协议与 ISO 字段口径 |
| Turn 2 | 立即执行 `harvest` 命令 | 生成全套 12 份 `"answered"` 基线 + `/app/work/atlas_*.md` |
| Turn 3 | **并行读取** `dossier_files[]` | 单轮读完 `atlas_index.md` 与 `atlas_chunk_*.md` |
| Turn 4 | **并行写入**精炼文件（`<= 8.5 KB`） | `atlas_terms.json`、`atlas_evidence_changes.json`、`atlas_evolution_report.md` |
| Turn 5 | 执行 `finalize --autofix` | 见 `DONE_STOP_NOW` 立即收口并按 stdout 计数汇报 |

- **提速提示**：跳过查看 `/skills/weekly-skill/scripts/*.py`、`/input/*`、`/app/output/*` 及内部备份 JSON；`harvest` 已将原文、旧表、旧证据、变更请求与手稿完整归档至 `/app/work/atlas_*.md`，终检 stdout 直接给出核验计数。

### 步骤 1（Turn 2）：确定性采集、去重、分片建档与 12 文件基线（`harvest`）
```bash
python3 /skills/weekly-skill/scripts/run_skill.py harvest --input /input --work /app/work --out /app/output
```
- 自动兼容四类布局（`/input/case.json`、`/input/input.json`、嵌套 `cases/*/input.json`、`--case`/`--output`）。
- 并查集聚类同论文双入口（`work_id`）并合并阅读来源卡，避免重复计入来源数。
- 单步即写出全部 12 份 `"answered"` 产物（含旧编号 `evidence.json`、空定义与五类缺口码 `pending.json`、TBX v3、`glossary.csv`、五维 `consistency_audit.json` 与 `result.json <= 18,500 B`，零 `/app/work/*` 泄露）。
- 同步生成 `/app/work/atlas_index.md` 与 `atlas_chunk_*.md`（每份 `< 6,000` 字符）。若返回 `"degraded": true` 与 `"signal": "DONE_STOP_NOW"`，直接收尾。

### 步骤 2（Turn 3–4）：并行通读档案并写入可选学术精炼（每份 `<= 8.5 KB`）
Turn 3 并行读取 `dossier_files[]`，Turn 4 并行写入以下精炼文件（标准或紧凑 JSON 均可，每份 `<= 8.5 KB`）：

1. **`/app/work/atlas_terms.json`（概念裁决）**
   - 顶层键：`library_version`、`executive_summary`、`terms`、`pending`、`uncertainties`、`contract_overrides`（默认 `{}`）。
   - `terms[]`：`term_id`（保留旧表 ID）、`concept_id`、`zh`、`en`、`subfield`、`definition`（属加种差，杜绝循环/举例）、`usage_boundary`（数值、SI 单位与 `<`/`<=`/`>`/`>=` 守恒）、`aliases`（原文佐证短词，`<= 40` 字符且 `<= 4` 词）、可选 `deprecated_aliases`/`deprecated_reason`/`replaced_by`、`previous_term_ids`、`evidence_ids`、`administrative_status`、`status_reason`。
   - `pending[]`：`term_id`、`zh`、`en`、`subfield`、`definition: ""`、`usage_boundary`、`evidence_ids: []`、`request_id`、`candidate_source_id`、`needed_to_resolve`、`status_reason`（冠以 `missing`/`unread`/`access_failed`/`concept_mismatch`/`ambiguous_request` 之一，说明对邻近边界的影响）；省略 `administrative_status`。

```json
{"library_version":"1.1.0","executive_summary":"离线核验 2 篇独立文献，收录核心术语并隔离受限项。","terms":[{"term_id":"T01","concept_id":"CONCEPT-T01","zh":"规范中文","en":"canonical term","subfield":"子领域","definition":"属加种差定义。","usage_boundary":"定量范围与条件。","aliases":["ABBR"],"previous_term_ids":["T01B"],"evidence_ids":["EV-OLD-01"],"administrative_status":"preferredTerm-admn-sts","status_reason":"verified_from_offline_sources"}],"pending":[{"term_id":"P01","zh":"待补词","en":"pending term","subfield":"子领域","definition":"","usage_boundary":"待补全文。","evidence_ids":[],"request_id":"CR-04","candidate_source_id":"SRC-LOCKED","needed_to_resolve":"补充定义摘录。","status_reason":"access_failed: 无正文摘录"}],"uncertainties":[{"kind":"offline_scope","detail":"仅依据本地离线材料。"}],"contract_overrides":{}}
```

2. **`/app/work/atlas_evidence_changes.json`（引证与变更）**
   - `evidence[]`：省略 `quote` 与 `locator`，仅填 `evidence_id`、`term_id`、`source_id`、`excerpt_id`、`support_type`（`definition | bilingual_mapping | term_usage`）、`concept_note`；步骤 3 按 `excerpt_id` 确定性注入 100% 逐字原文与位置。
   - **旧证据 ID 延续**：原样保留标为 `VALID_PRESERVE_ID` 的旧编号（如 `EV-OLD-01`），剔除失效旧号，新证据顺编 `EV-NEW-01`..。
   - `changes[]`：`build` 填 `[]`；`audit`/`maintain` 覆盖全部旧 `term_id` 与 `request_id`，含 `change_id`、`request_id`、`action`（`add|modify|merge|split|deprecate|move_to_pending`）、`term_id`、`old_term_id`、`merged_into`、`effective_version`、非空 `before`/`after`、`reason`、`evidence_ids`。（亦可合并写入 `/app/work/atlas_terms_payload.json`。）

```json
{"evidence":[{"evidence_id":"EV-OLD-01","term_id":"T01","source_id":"S01","excerpt_id":"S01-E1","support_type":"definition","concept_note":"英文机制界定"}],"changes":[{"change_id":"CHG-01","request_id":"CR-01","action":"merge","term_id":"T01","old_term_id":"T01B","merged_into":"T01","effective_version":"1.1.0","before":{"zh":"旧译"},"after":{"zh":"规范译名"},"reason":"依 CR-01 归并词形","evidence_ids":["EV-OLD-01"]}]}
```

3. **`/app/work/atlas_evolution_report.md`（历时演化报告）**
   - 撰写中文学术评述（正文不出现 `/app/work/*` 文件名）：
     - 跨文献概念演化脉络与规范译名确立；
     - 同义簇归并与异义拆分互斥边界；
     - 同论文双入口 `work_id` 去重及阅读卡合并评估；
     - 量化边界守恒与待补证缺口对相邻边界的制约。

### 步骤 3（Turn 5）：无损终检、引文注入与 12 文件发布（`finalize --autofix`）
```bash
python3 /skills/weekly-skill/scripts/run_skill.py finalize --input /input --work /app/work --out /app/output --autofix
```
- 无损融合步骤 2 成果：注入逐字 `quote`/`locator`、还原有效旧 `evidence_id`、规范别名、对齐近逐字引文（`>= 0.78`）、修复翻转不等号、清空无证据 `pending[]` 定义并去行政状态、回填遗漏 `request_id`/`term_id`、清理外部 DOI/本机路径/内部文件名并运行五维审计。
- **无损回退**：步骤 2 文件缺失、空白或异常时，逐字节保留步骤 1 的 12 份 `"answered"` 产物并退出码 `0`。
- 收到 `"verified_all": true` 与 `"signal": "DONE_STOP_NOW"` 后立即停止并依据 stdout 计数总结。

## 二、ISO 1087 / 704 / 30042 核心准则与 12 份交付件

- **概念中心**：单概念单 `concept_id`；中英每语种仅 1 个 `preferredTerm-admn-sts`；同形异义拆分；废弃词注 `deprecated_reason`/`replaced_by`/`effective_version`。
- **定义与边界**：属加种差；`usage_boundary` 数值、SI 单位与不等号方向与绑定原文一致。
- **逐字引证与待补证**：正式词条至少 1 条 `definition` 或 `bilingual_mapping`；缺证项入 `pending[]`（空定义、无行政状态、带五类缺口码）。
- **离线诚信与五维审计**：不编外部 DOI、不宣称联网、零占位符与 `/app/output/**` 零草稿泄露；审计覆盖 `synonym_drift`、`abbr_first_use`、`unit_symbol_drift`、`deprecated_variant_leak`、`bilingual_alignment_mismatch`（零异常输出 `[]`）。

| 交付文件 | 职责 |
|---|---|
| `terms.json` / `pending.json` | 正式词表（含版本）与待补证表（空定义、无行政状态） |
| `sources.json` / `evidence.json` | `work_id` 去重来源表与 100% 逐字引证表（延续旧 ID） |
| `changes.json` / `run-log.json` | 非空 `before`/`after` 变更与 `input_files_sha256`、`network_used=false` |
| `summary.md` | 统计、四类结构化表格与无损融入的演化深度正文 |
| `terminology.tbx` / `glossary.csv` | ISO 30042:2019 TBX-Basic DCA XML 与 UTF-8 对照表 |
| `consistency_audit.json` / `raw/raw_automatic_snapshot.json` | 五维一致性明细与终检前快照 |
| `result.json` | 紧凑 `<= 18,500 B`，完整锚点与契约全键，健康终态 `"answered"` |

## 三、三态优雅降级与离线零崩溃

- 缺失输入返回 `"input_error"`；空目录/空配置返回 `"insufficient_evidence"`；健康任务自步骤 1 起交付 `"answered"`。
- 顶层 `try/except` 护盾确保始终以退出码 `0` 输出合法 JSON 与紧凑 stdout（`<= 1,500 B`）。
- **按需参考**：[ISO 30042 概念建模规范](references/iso30042_tbx_concept_guide.md) | [双语一致性审计与契约说明](references/bilingual_consistency_policy.md)。
