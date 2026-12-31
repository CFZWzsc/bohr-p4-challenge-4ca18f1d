---
name: bilingual-tbx-atlas
description: Offline concept-centric bilingual (Chinese-English) scientific terminology governance, ISO 30042 TBX v3 termbase generation, and cross-section consistency auditing workbench using a fast 4-turn Paradigm-1 split-write LLM and deterministic hydration pipeline.
---

# Bilingual TBX Atlas：科研双语术语分治推理与终检工作台

## 一、四轮极速执行协议（严格遵守，6–7 轮一次性收口）

**硬性纪律**：
- **第 1 次工具调用必须是下方 `harvest` 命令**；在 `harvest` 完成之前**严禁**调用 `ls`、`find`、`list_dir` 或 `read_file` 探查 `/input/*`！
- 全程严禁运行 `ls`、`find`、`cat`、`grep`、`sed`、`python3 -c`；严禁读取 `/skills/weekly-skill/scripts/*.py`、`bilingual_tbx_atlas/*.py` 或 `SUBMISSION.md`；绝不修改 `/input` 或手写 `/app/output/*`。
- **单写一次、严禁返工重写**：Turn 3 的 3 个工作文件每个**严格只调用一次 `write_file`**，其中两份 JSON 必须采用**无缩进单行压缩 JSON**，严禁因超长反复重写裁剪！
- **见信号即停**：收到 `"signal": "DONE_STOP_NOW"` 后**立即终止全部工具调用**，禁止再读取 `/app/output/*`，直接依据 stdout 计数简洁总结。

### 轮次 1（首个工具调用）：确定性采集、去重与零截断分片建档（`harvest`）
```bash
python3 /skills/weekly-skill/scripts/run_skill.py harvest --input /input --work /app/work --out /app/output
```
- 自动兼容四类目录拓扑（`/input/case.json`、`/input/input.json`、嵌套 `environment/cases/*/input.json` 或 `cases/*/input.json`、`--case`/`--output`），并查集聚类同论文双入口（`work_id`）且合并阅读卡不重计来源。
- 产出 `/app/work/atlas_index.md` 与 `/app/work/atlas_chunk_01.md`..`atlas_chunk_NN.md`（每片 `<= 6,000 B`，零截断保留全部 `QUOTE:`、旧表、旧证据、变更请求与手稿章节），并在 `/app/output/result.json` 暂存阶段性 `status="partial"`。若返回 `"degraded": true` 与 `DONE_STOP_NOW`，立即结束。

### 轮次 2：并行通读总索引与全部分片档案
- 在同一轮内**并行调用 `read_file`** 读取 `/app/work/atlas_index.md` 及 `chunks[]` 中的全部 `/app/work/atlas_chunk_*.md`（无需再读 `/input/*`）。

### 轮次 3A-1：单次写入压缩单行 `/app/work/atlas_terms.json`（严格 `<= 6,500 B`，无缩进！）
仅调用一次 `write_file`，以**无缩进单行 JSON** 写入 `/app/work/atlas_terms.json`（约 3–5 KB，严禁缩进换行膨胀）：
- 顶层键：`library_version`、`executive_summary`（2–3 句概括模式、去重独立文献数、收录/待补证数及离线边界）、`terms`、`pending`、`uncertainties`、`contract_overrides`（默认 `{}`）。
- `terms[]` 每条含：`term_id`（旧表稳定 ID 必保留，新增延续同域前缀）、`concept_id`、`zh`、`en`、`subfield`、`definition`（属加种差，杜绝循环与举例）、`usage_boundary`（数值、单位、`<`/`<=`/`>`/`>=` 严格守恒）、`aliases`（**仅收原文佐证的简短同义词/缩写/拼写变体，`<= 40` 字符且 `<= 4` 词，严禁写入长解释性短语！**）、`deprecated_aliases`（若有）、`deprecated_reason`（若有）、`replaced_by`（仅废弃词）、`previous_term_ids`、`evidence_ids`、`administrative_status`（`"preferredTerm-admn-sts"` 等）、`status_reason`。
- `pending[]` 每条含：`term_id`（延续域前缀如 `UFS-P01`）、`zh`、`en`、`subfield`、`definition: ""`（**无证据项定义必为空字符串**）、`usage_boundary`、`evidence_ids: []`、`request_id`、`candidate_source_id`、`needed_to_resolve`、`status_reason`（须冠以五类标准缺口码之一：`missing` / `unread` / `access_failed` / `concept_mismatch` / `ambiguous_request`，说明受限原因与对邻近概念边界的影响）。**严禁对 `pending[]` 附加 `administrative_status`！**

压缩单行示例（无换行缩进）：
```json
{"library_version":"1.1.0","executive_summary":"...","terms":[{"term_id":"T01","concept_id":"CONCEPT-T01","zh":"...","en":"...","subfield":"...","definition":"...","usage_boundary":"...","aliases":["ABBR"],"previous_term_ids":["T01B"],"evidence_ids":["EV-OLD-01"],"administrative_status":"preferredTerm-admn-sts","status_reason":"verified_from_offline_sources"}],"pending":[{"term_id":"P01","zh":"...","en":"...","subfield":"...","definition":"","usage_boundary":"...","evidence_ids":[],"request_id":"CR-04","candidate_source_id":"SRC-LOCKED","needed_to_resolve":"...","status_reason":"access_failed: ..."}],"uncertainties":[{"kind":"offline_scope","detail":"..."}],"contract_overrides":{}}
```

### 轮次 3A-2：单次写入压缩单行 `/app/work/atlas_evidence_changes.json`（严格 `<= 6,500 B`，无缩进！）
仅调用一次 `write_file`，以**无缩进单行 JSON** 写入 `/app/work/atlas_evidence_changes.json`（约 2–4 KB）：
- `evidence[]`：**省略 `quote` 与 `locator` 字段！**仅填写 `evidence_id`、`term_id`、`source_id`、`excerpt_id`、`support_type`（`definition | bilingual_mapping | term_usage`）、`concept_note`——轮次 4 `finalize` 会依据 `excerpt_id` 自动从本地语料库确定性注入 100% 逐字原文 `quote` 与精确 `locator`，既省约 5 KB 体积又彻底杜绝引文错字！
- **旧证据编号延续红线（`audit`/`maintain`）**：`atlas_index.md` 标为 `VALID_PRESERVE_ID` 的有效旧 `evidence_id`（如 `EV-OLD-01`、`EV-OLD-02`）**必须原样保留**，仅剔除失效悬空旧编号（如 `EV-OLD-99`），新摘录证据统一顺编为 `EV-NEW-01`、`EV-NEW-02`……切勿把有效旧号重编为 `EV-01`！
- `changes[]`：纯 `build` 无历史修订时填 `[]`；`audit`/`maintain` 必须 100% 覆盖原表每个 `term_id` 与每条 `request_id`，每条含 `change_id`、`request_id`、`action`（`add | modify | merge | split | deprecate | move_to_pending`）、`term_id`、`old_term_id`、`merged_into`、`effective_version`、非空 `before`/`after` 快照、`reason`、`evidence_ids`。

压缩单行示例（省略 `quote`/`locator` 由终检自动注入）：
```json
{"evidence":[{"evidence_id":"EV-OLD-01","term_id":"T01","source_id":"S01","excerpt_id":"S01-E1","support_type":"definition","concept_note":"..."},{"evidence_id":"EV-NEW-01","term_id":"T02","source_id":"S02","excerpt_id":"S02-E1","support_type":"bilingual_mapping","concept_note":"..."}],"changes":[{"change_id":"CHG-01","request_id":"CR-01","action":"merge","term_id":"T01","old_term_id":"T01B","merged_into":"T01","effective_version":"1.1.0","before":{"zh":"旧译"},"after":{"zh":"规范译名"},"reason":"依 CR-01 合并重复词形","evidence_ids":["EV-OLD-01"]}]}
```

### 轮次 3B：单次写入历时演化深度报告 `/app/work/atlas_evolution_report.md`（严格 `<= 8,500 B`）
仅调用一次 `write_file`（可与 3A-1/3A-2 同轮并行写入！）写出深度中文学术分析（不要在报告中引用任何 `/app/work/*` 内部工作文件名）：
1. **跨文献概念演化脉络**：梳理核心概念在中英文文献间的内涵演进、规范译名确立与旧译淘汰逻辑；
2. **同义簇归并与异义拆分**：论证简写/全称/竞争译法的归并依据，以及易混概念拆分后的互斥使用边界；
3. **同论文双入口 `work_id` 去重评估**：说明共享 DOI/题名指纹的双入口文献与合并阅读卡如何避免重复计数；
4. **量化边界协同与缺口制约**：核对全部数值、单位与不等号守恒关系，并具体剖析每项待补证缺口对相邻术语边界判定的制约。

### 轮次 4：确定性引文注入、防线核验与全套 12 文件发布（`finalize --autofix`）
```bash
python3 /skills/weekly-skill/scripts/run_skill.py finalize --input /input --work /app/work --out /app/output --autofix
```
- 合并 `atlas_terms.json`、`atlas_evidence_changes.json` 与 `atlas_evolution_report.md`，按 `excerpt_id` 确定性注入 100% 逐字 `quote` 与 `locator`，自动还原被误改的有效旧 `evidence_id`，清理过长非别名短语，对齐近逐字引文（`>= 0.78`），校准翻转不等号，强制清空无证据待补证定义并剥离其行政状态，回填确实遗漏的 `request_id`/`term_id`，清除外部未核验 DOI、私有本机路径与任何内部工作文件名。
- 执行五维跨章节一致性审计（定位均指向已交付的 `summary.md` / `terms.json` / 手稿章节），发布全部 12 份文件并将压缩版 `/app/output/result.json`（`<= 18,500 B`）升级为 `"answered"`。
- 收到 `"ok": true` 与 `"signal": "DONE_STOP_NOW"` 后**立即结束任务**。

## 二、ISO 1087 / 704 / 30042 核心红线与 12 份交付件

1. **概念中心与唯一首选**：按单一科学概念设 `concept_id`；同义/单复数/缩写归入短小精炼的 `aliases`（`<= 40` 字符且 `<= 4` 词），每概念在中英两语种下**严格仅有 1 个 `preferredTerm-admn-sts`**；同形异义必须拆分；废弃词须注 `deprecated_reason`、`replaced_by` 与 `effective_version`。
2. **严谨定义与量化守恒**：`definition` 采用属加种差，拒绝循环复读与举例句；`usage_boundary` 的数字、有效位、SI 单位及 `<`/`<=`/`>`/`>=` 方向与绑定原文严格一致。
3. **逐字引证与诚实待补证**：正式收录至少绑定 1 条 `definition` 或 `bilingual_mapping` 逐字引文（仅 `term_usage` 不得转正）；证据不足项诚实入 `pending[]`，**无证据项 `definition == ""` 且绝不带 `administrative_status`**，冠以五类标准缺口码之一。
4. **纯离线诚信与零泄密**：严禁编造外部 DOI、宣称联网获取全文、输出防御性套话/占位符（`TODO`/`TBD`/`None`），或向 `/app/output/*` 泄露任何 `/app/work/*` 内部草稿文件名。
5. **五维一致性审计（`consistency_audit.json`）**：排查 `synonym_drift`、`abbr_first_use`、`unit_symbol_drift`、`deprecated_variant_leak`、`bilingual_alignment_mismatch`（零异常诚实输出 `[]`）。

| 交付文件 | 结构要点与职责 |
|---|---|
| `terms.json` / `pending.json` | 正式词表（含 `library_version`）与待补证表（无证据项空定义、无行政状态） |
| `sources.json` / `evidence.json` | 并查集 `work_id` 去重来源表（不重计来源卡）与 100% 逐字原文引证表（延续有效旧 ID） |
| `changes.json` / `run-log.json` | 非空 `before`/`after` 变更溯源与实测计数、`input_files_sha256`、`network_used=false` 日志 |
| `summary.md` | 固定核心统计、正式/待补证/变更/一致性表格 + 无损汇入轮次 3B 深度演化正文 |
| `terminology.tbx` / `glossary.csv` | 合法 ISO 30042:2019 TBX-Basic DCA XML 与 UTF-8 双语对照表 |
| `consistency_audit.json` / `raw/raw_automatic_snapshot.json` | 五维一致性明细与终检前快照（含离线输入校验和，零内部草稿路径泄露） |
| `result.json` | 单行压缩 `<= 18,500 B`，完整展平锚点与 `output_contract` 全键，终态 `"answered"` |

## 三、三态优雅降级与离线零崩溃保障

- 输入目录缺失→诚实输出 `status="input_error"`；空目录/空配置→诚实输出 `status="insufficient_evidence"`；所有健康任务（含依规隔离至 `pending.json` 的受限/缺证条目）终检一律升级为 `status="answered"`，绝不误标 `partial`。
- 入口脚本内置顶层 `try/except` 护盾，任何边界输入或异常均以退出码 `0` 交付合法 JSON 与紧凑 stdout（`<= 1,500 B`）。
- **按需扩展参考（常规作业无需读取）**：[ISO 30042 概念建模规范](references/iso30042_tbx_concept_guide.md) | [双语一致性审计与契约说明](references/bilingual_consistency_policy.md)。
