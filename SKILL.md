---
name: bilingual-tbx-atlas
description: Offline concept-centric bilingual (Chinese-English) scientific terminology governance, ISO 30042 TBX v3 termbase generation, and cross-section consistency auditing workbench with Turn-1 deterministic full-artifact delivery and optional tiny overlay refinement.
---

# Bilingual TBX Atlas：科研双语术语库构建、维护与一致性治理工作台

本工作台面向纯离线容器环境，遵循 ISO 1087 概念中心制、ISO 704 属加种差定义与 ISO 30042 (TBX v3) 交换规范，以**四轮确定性闭环**承接旧表核查（`audit`）、新表构建（`build`）与版本变更维护（`maintain`）。引擎内置并查集 `work_id` 文献聚类、五维跨章节一致性审计与逐项隔离回滚机制，首轮即交付全套通过核验的机读产物与报告。

## 一、四拓扑输入兼容与全套交付产物

入口脚本自动适配四类目录布局（`/input/case.json`、`/input/input.json`、嵌套 `environment/cases/*/input.json` 或 `cases/*/input.json`，以及 `--case <路径> --output <目录>`），合并解析旧表、旧证据、变更请求、来源卡、CSV/TSV、TBX、手稿章节与受保护的可选 PDF。未声明 `mode` 时按“含变更请求→`maintain`、含旧表→`audit`、其余→`build`”自动判定。

步骤 1（`harvest`）立即将以下 12 份交付件落盘至 `/app/output`（绝不修改 `/input`）：

| 落盘文件 | 结构硬约束与治理职责 |
|---|---|
| `terms.json` | 含 `library_version` 与正式词条数组；每条覆盖 `term_id`、`concept_id`、`zh`、`en`、`subfield`、`definition`、`usage_boundary`、`aliases`、`evidence_ids`、`status="collected"`、`administrative_status`、`status_reason` |
| `pending.json` | 含 `terms` 数组，固定 `status="pending"`；`status_reason` 须带标准缺口码；无证据待补证项 `definition` 必为空 `""`，且严禁附加 `administrative_status` |
| `sources.json` | 并查集按 DOI/标准号/题名指纹聚类后的来源表，同论文双入口归并同一 `work_id`，来源卡绝不重计 |
| `evidence.json` | 原文引证数组，含 `evidence_id`、`term_id`、`source_id`、`excerpt_id`、`quote`（原文逐字字符）、`locator`、`support_type`、`concept_note` |
| `changes.json` | 修订溯源数组，含 `change_id`、`request_id`、`action`、`term_id`、`old_term_id`/`merged_into`、非空 `before`/`after`、`reason`、`evidence_ids`；纯 `build` 无修订时诚实输出 `[]` |
| `run-log.json` | 版本号、起止时间戳、`network_used=false`、与磁盘文件严格对齐的实测计数及一致性审计摘要 |
| `summary.md` | 层级清晰的中文报告：固定渲染正式表、待补证表、变更表、一致性发现表与历时深度分析（无字面 `None`） |
| `terminology.tbx` | 合法 ISO 30042:2019 TBX v3 XML（`conceptEntry`/`langSec`/`termSec`/`termNote`/`descrip`），内嵌源语种原文语境 |
| `glossary.csv` | UTF-8 双语对照表，覆盖正式词条与待补证候选，支持直接导入电子表格审校 |
| `consistency_audit.json` | 五维跨章节术语一致性审计明细（含位置、前后对照与理由；零异常时诚实输出 `[]`） |
| `raw/raw_automatic_snapshot.json` | 审校与自动对齐前的基线快照及增量合并/回滚日志 |
| `result.json` | 紧凑压缩（`separators=(",",":")`）且严格控长在 `<= 18,500 B` 的总控 JSON，完整展平锚点与 `output_contract` 全部根键 |

## 二、ISO 1087 / TBX v3 术语核验红线与五维一致性审计

1. **概念中心与唯一首选**：按概念设唯一 `concept_id`；同义词/缩写/单复数归入 `aliases`，每概念在中英两语种下**严格仅有 1 个 `preferredTerm-admn-sts`**；同形异义必须拆分独立概念；废弃词须写明 `deprecated_reason` 与有效替代。
2. **属加种差与量化守恒**：正式 `definition` 须采用“上位类属 + 本质特征”，杜绝循环复读或举例句；`usage_boundary` 中的数值、单位与 `<`/`<=`/`>`/`>=` 方向必须与绑定原文摘录完全一致。
3. **逐字引文与诚实缺口**：`evidence[].quote` 仅取本地原文逐字句，正式入库须至少绑定 1 条 `definition` 或 `bilingual_mapping`（仅 `term_usage` 不得转正）；证据不足项诚实入 `pending.json`，带五类标准缺口码之一：`missing`（无学术原文）、`unread`（仅摘要未读正文）、`access_failed`（全文受限不可得）、`concept_mismatch`（中英实指异概念）、`ambiguous_request`（变更指令有歧义）。
4. **旧表与变更零漏处理**：`audit`/`maintain` 须交代原表每个 `term_id` 与每个 `request_id` 的去向，禁止静默删除；离线任务绝不宣称联网获取全文；已核验完成（含依规入 `pending.json` 的缺口项）即输出 `status="answered"`，绝不误降级为 `partial`。
5. **五维跨章节一致性检查**：自动扫描 `synonym_drift`（同义漂移与漏记竞争译法）、`abbr_first_use`（缩写首次未展开）、`unit_symbol_drift`（SI 记号如 `°C`/`℃`、`μm`/`um` 混用）、`deprecated_variant_leak`（弃用词形回流）与 `bilingual_alignment_mismatch`（中英括注偏差或单语孤立），零异常诚实输出 `[]`。

## 三、四轮 Harbor-Strict 紧凑执行闭环

**调用纪律**：Shell 仅运行下列两条固定命令（标准输出均严格 `<= 1,500 B`）；严禁运行 `ls`/`find`/`cat`/`grep`/`python3 -c`，严禁读取包内源码或 `SUBMISSION.md`。

### 轮次 1：一步完整采集、核验与全套落盘（`harvest`）
```bash
python3 /skills/weekly-skill/scripts/run_skill.py harvest --input /input --work /app/work --out /app/output
```
本命令确定性完成全部解析、`work_id` 聚类、合并/拆分/补证裁定、ISO 核验与五维一致性审计，**当场落盘完整且已核验的压缩版 `/app/output/result.json`（`<= 18,500 B`）及全部 11 份配套文件**，同时输出紧凑审校简报 `/app/work/brief.md`（`<= 4,500 B`）。若返回 `"degraded": true` 与 `DONE_STOP_NOW`，立即收尾。

### 轮次 2：单文件读取紧凑简报
仅调用一次 `read_file` 读取 `/app/work/brief.md`（`<= 4.5 KB`），核对模式、去重文献数、正式词条、待补证项、变更请求覆盖率及一致性发现。

### 轮次 3：可选轻量增量精修（`/app/work/agent_overlay.json`，严控 `<= 2,500 B`）
轮次 1 已落盘全套完整交付件；若需进一步打磨术语释义、使用边界、变更理由或补充跨文献演化评述，仅用单次 `write_file` 写出轻量增量文件 `/app/work/agent_overlay.json`（严控 `<= 2,500 B`，无需覆写任何 `/app/output/*` 成品）：
```json
{
  "executive_summary": "可选：精炼后的中文总述（省略则沿用轮次 1 结果）",
  "evolution_notes": "可选：300-800 字深度历时演化、双入口去重与概念边界辨析",
  "term_refinements": {
    "TERM-ID": {"definition": "更精准的属加种差定义", "usage_boundary": "严格守恒的量化适用边界", "aliases": ["合法别名"]}
  },
  "pending_refinements": {
    "PEND-ID": {"status_reason": "access_failed: 细化缺全文对边界判定的影响"}
  },
  "change_refinements": {
    "CHG-ID": {"reason": "补充变更溯源依据"}
  },
  "uncertainties_extra": ["可选补充的离线边界说明"],
  "contract_overrides": {}
}
```
若轮次 1 结果已满足全部要求，可直接跳过轮次 3 进入轮次 4（或直接按轮次 1 实测计数收尾）。

### 轮次 4：非破坏性增量合并、逐项回滚守卫与终检发布（`finalize --autofix`）
```bash
python3 /skills/weekly-skill/scripts/run_skill.py finalize --input /input --work /app/work --out /app/output --autofix
```
引擎以轮次 1 核验基线为底，逐项检验 `agent_overlay.json`（并兼容独立 `evolution_notes.md`）：通过全部 ISO/不等号/防推测/外键不变量的增量项无损合入，任何违规单项自动孤立回滚至轮次 1 基线且绝不破坏其余有效条目；随后重算五维一致性，重新写出保留全部结构化表格的 `summary.md`、全部配套文件及压缩版 `/app/output/result.json`（`<= 18,500 B`）。
- 收到 `"signal": "DONE_STOP_NOW"` 且 `"ok": true` 后**立即结束任务**，不再读取 `/app/output/*` 或执行额外命令，仅据返回计数简洁总结即可。

## 四、交付前核对清单、三态降级与按需参考

| 核对维度 | 必检通过标准 |
|---|---|
| 引证与外键 | 全部 `terms[]` 至少绑定 1 条 `definition`/`bilingual_mapping` 逐字引文，100% 跨表外键有效 |
| 覆盖与诚实 | `audit`/`maintain` 覆盖旧表全部 `term_id` 与全部 `request_id`；无证据 `pending[]` 条目 `definition == ""` |
| 契约与控长 | `result.json` 紧凑压缩 `<= 18,500 B`，完整展平锚点与 `output_contract` 全键，11 份配套文件齐备 |
| 一致与降级 | 五维一致性审计落盘（零异常诚实输出 `[]`）；缺失路径→`input_error`，空配置→`insufficient_evidence` |

- **三态保障**：单命令 `auto`、`--selftest` 及缺失/空输入均以退出码 `0` 交付合法 `result.json` 与配套空表，零崩溃、零编造、零推诿套话。
- **按需查阅（常规作业无需读取）**：[ISO 30042 概念建模参考](references/iso30042_tbx_concept_guide.md) | [双语一致性策略与契约细则](references/bilingual_consistency_policy.md)。
