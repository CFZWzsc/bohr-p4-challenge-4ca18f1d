---
name: bilingual-tbx-atlas
description: Offline concept-centric bilingual (Chinese-English) scientific terminology governance, ISO 30042 TBX v3 termbase generation, and cross-section consistency auditing workbench for auditing existing glossaries, building new domain termbases, and maintaining versioned terminology libraries with verbatim literature provenance.
---

# Bilingual TBX Atlas：科研双语术语库构建、维护与一致性治理工作台

本工作台面向离线科研环境，围绕 ISO 1087 概念中心制、ISO 704 内涵定义规范及 ISO 30042 (TBX v3) 交换标准，统一承接三类双语术语工程作业：**旧表核查（`audit`）**、**新表构建（`build`）**与**版本变更维护（`maintain`）**。引擎内置并查集文献身份聚类、五维跨章节术语一致性审计与非破坏性自动对齐，确保每条正式入库概念均可逐字回溯至本地文献语境。

## 一、输入别名兼容与交付产物清单

运行入口自动识别 `/input` 目录或单文件参数，合并解析 `input.json` 与 `case.json`（兼容 `id`/`case_id`、`subject_field`/`subfield`、`source_index`/`sources.json`、内联数组、CSV/TSV、TBX、Markdown 来源卡与手稿章节，以及受保护的可选 PDF 解析）。若未显式声明 `mode`，系统依据材料自动判定：含变更请求进入 `maintain`，含既有旧表进入 `audit`，其余进入 `build`。

所有交付产物统一写出至 `/app/output`（绝不覆盖 `/input`）：

| 落盘文件 | 职责与结构硬约束 |
|---|---|
| `terms.json` | 含 `library_version` 与正式词条数组；字段覆盖 `term_id`、`concept_id`、`zh`、`en`、`subfield`、`definition`、`usage_boundary`、`aliases`、`evidence_ids`、`status="collected"`、`administrative_status`、`status_reason` |
| `pending.json` | 含 `terms` 数组，固定 `status="pending"`；`status_reason` 须带标准缺口码；严禁附加 `administrative_status` 或 `deprecatedTerm-admn-sts` |
| `sources.json` | 经 DOI/标准号/题名指纹聚类后的来源表，同论文双入口归并同一 `work_id`，`source-cards/` 与索引表绝不重复计数 |
| `evidence.json` | 原文引证数组，含 `evidence_id`、`term_id`、`source_id`、`excerpt_id`、`quote`（严守原文语种逐字字符）、`locator`、`support_type`、`concept_note` |
| `changes.json` | 修订溯源数组，含 `change_id`、`request_id`、`action`、`term_id`、`old_term_id`/`merged_into`、非空 `before`/`after`、`reason`、`evidence_ids`；纯 `build` 无旧表改动时诚实留空 `[]` |
| `run-log.json` | 工具版本、起止时间戳、`network_used=false`、与落盘文件严格一致的实测计数及一致性审计摘要 |
| `summary.md` | 层级清晰的中文治理报告：固定输出正式表、待补证表、变更表及一致性发现表，并无损合入演化深度分析（无字面 `None`） |
| `terminology.tbx` | 合法 ISO 30042:2019 TBX v3 XML（`conceptEntry` / `langSec` / `termSec` / `term` / `termNote` / `descrip`），内嵌源语种原文上下文 |
| `glossary.csv` | UTF-8 双语对照表格，便于科研团队直接导入审校工具或电子表格 |
| `consistency_audit.json` | 五维跨章节术语一致性审计明细（含定位、前后对照与理由；零异常时诚实输出 `[]`） |
| `raw/raw_automatic_snapshot.json` | 自动对齐前的原始草案只读快照及非破坏性修补日志 |
| `result.json` | 严格控长在 `19,500 B` 内的汇总 JSON，100% 展平 `output_contract` 全部根键及路径绑定字段 |

## 二、ISO 1087 / TBX v3 与证据核验铁律

1. **概念中心与唯一首选**：每个科学概念赋予唯一 `concept_id`；同义表达、全称与缩写、单复数归入同一概念的 `aliases`，各概念在中/英两语种下**严格有且仅有 1 个 `preferredTerm-admn-sts`**；同词形异概念必须拆分为独立 `concept_id`。废弃词须注明 `deprecated_reason` 与有效 `replaced_by`。
2. **属加种差与量化守恒**：正式 `definition` 须以“上位类属 + 本质区分特征”写成，杜绝复读词头的循环定义或“例如……”式举例定义；`usage_boundary` 中的数值、有效数字、单位与 `<`、`<=`、`>`、`>=` 方向须与绑定原文引文严格一致。
3. **同语境逐字引文与零编造**：`evidence[].quote` 只能原样摘自 `/app/work/quote_ledger.txt` 的 `QUOTE:` 行，严禁填入 `NOTE_DO_NOT_QUOTE` 或编者改写。正式入库条目须绑定至少 1 条 `definition` 或 `bilingual_mapping` 证据，仅凭关键词出现（`term_usage`）不得转正。
4. **积极收录达标项、诚实隔离缺口项**：在离线摘录或双语括注中已核实内涵与中英对应的目标概念应果断收入 `terms.json`（不超过 `target_term_count` 上限，绝不编造凑数）；确有证据缺口者归入 `pending.json`。**凡 `evidence_ids` 为空且属于 `missing` / `access_failed` / `unread` 的待补证项，严禁凭常识撰写候选释义，`definition` 必须留空 `""`。**
5. **旧表与变更请求零遗漏**：`audit` 与 `maintain` 模式下须交代原表每个 `term_id` 与 `change-requests.json` 每个 `request_id` 的确切去向；禁止静默删除旧词条，合并历史中允许 `evidence[].term_id` 追溯被合并的 `old_term_id`。离线任务绝不宣称联网检索或已读未提供的全文。

### 五类标准证据缺口代码

| 缺口情形 | 标准代码 | 处置要求 |
|---|---|---|
| 本地材料无学术文献依据或仅为个人旧笔记 | `missing` | 移入 `pending.json`，`definition` 留空，说明缺失材料 |
| 随包提供题录或摘要但正文未读 | `unread` | 注明实际阅读范围，未核实正文前不草率定论 |
| 受付费墙、版权或离线限制无法获取全文 | `access_failed` | 移入 `pending.json`，评估缺全文影响，严禁编造引文 |
| 中英表达实指不同概念或同形异义冲突 | `concept_mismatch` | 拆分为独立概念或移入 `pending.json` 写明辨析依据 |
| 维护指令存在歧义且离线依据不足以唯一裁定 | `ambiguous_request` | 保留原状不静默删改，同步登记于 `pending.json` 与 `changes.json` |

## 三、五维跨章节术语一致性审计规则

终检引擎自动执行五项确定性一致性检查，所有发现均附带 `issue_id`、`location`、`before`、`after` 与 `rationale` 写入 `consistency_audit.json` 与 `summary.md`（若全部合规，诚实输出空数组 `[]`）：

- **`synonym_drift`**：检出语料中同一中文对应多个英文括注译法而 `aliases` 漏记，或手稿多章节混用首选与非首选变体。
- **`abbr_first_use`**：检出领域缩写（如 `QFLS`、`FSC`）在正文或手稿章节首次出现前未以全称加括号展开。
- **`unit_symbol_drift`**：检出同一物理量记号混用（如 `°C` 与 `℃`、`μm` 与 `um`、`cm³/g` 与 `cm3/g`、`p/p₀` 与 `p/p0`）。
- **`deprecated_variant_leak`**：检出已标记废弃或已合并替代的旧词形回流至其他词条释义、边界或手稿文本。
- **`bilingual_alignment_mismatch`**：检出正式中英配对与同语境原文括注矛盾，或仅绑定单语来源而缺少双语映射桥接。

## 四、四步紧凑 CLI 闭环（零探索命令，一次收口）

**工具调用纪律**：Shell 仅运行下列两条固定命令（标准输出均严控在 `<= 2 KB`）；严禁运行 `ls`、`find`、`cat`、`grep`、`python3 -c`，严禁读取包内脚本源码或 `SUBMISSION.md`。

### 步骤 1：多源采集、`work_id` 聚类与风险预检（`harvest`）
```bash
python3 /skills/weekly-skill/scripts/run_skill.py harvest --input /input --work /app/work --out /app/output
```
自动解析输入配置、合并来源卡避免重计、用并查集聚类同论文镜像、预检旧表断链与竞争译法、切分手稿章节，生成 `/app/work/atlas_dossier.md` 与 `/app/work/quote_ledger.txt`。

### 步骤 2：同回合并行读取简报与原文账本
在单回合内并行调用 `read_file` 读取 `/app/work/atlas_dossier.md` 与 `/app/work/quote_ledger.txt`，完整掌握任务模式、旧表、全部变更请求及逐字原文摘录。

### 步骤 3：分文件单次写出结构化草案与深度演化笔记
分别调用 `write_file` 写出两份工作文件（一次写全不反复压缩覆写）：

1. `/app/work/atlas_draft.json` 标准结构模板：
```json
{
  "status": "answered",
  "library_version": "1.1.0",
  "executive_summary": "概括任务模式、去重独立文献篇数、正式收录与待补证数量及离线范围。",
  "terms": [{
    "term_id": "PV-T01", "concept_id": "CONCEPT-PV-T01",
    "zh": "规范中文首选词", "en": "canonical English preferred term", "subfield": "子方向",
    "definition": "上位类属 + 本质区分特征（非循环、非举例）",
    "usage_boundary": "原文数值、单位与不等号方向及排除范围",
    "aliases": ["规范缩写或允许别名"], "deprecated_aliases": ["已废弃旧译"],
    "deprecated_reason": "弃用原因（仅存在弃用词时填写）", "previous_term_ids": ["被合并旧ID"],
    "evidence_ids": ["EV-01"], "status": "collected",
    "administrative_status": "preferredTerm-admn-sts", "status_reason": "verified_from_offline_sources"
  }],
  "pending": [{
    "term_id": "PV-P01", "concept_id": "CONCEPT-PV-P01",
    "zh": "候选中文", "en": "candidate English", "subfield": "子方向",
    "definition": "", "usage_boundary": "补齐学术原文定义前暂不作正式推荐",
    "aliases": [], "evidence_ids": [], "status": "pending", "request_id": "CR-04",
    "status_reason": "access_failed: 本地材料仅含题录且无法访问全文"
  }],
  "evidence": [{
    "evidence_id": "EV-01", "term_id": "PV-T01", "source_id": "sources.json 存在ID",
    "excerpt_id": "对应 excerpt_id", "quote": "原样复制自 quote_ledger.txt QUOTE: 行",
    "locator": "章节/页码/图表", "support_type": "definition", "concept_note": "编者映射说明"
  }],
  "changes": [{
    "change_id": "CHG-01", "request_id": "CR-01", "action": "merge",
    "term_id": "PV-T01", "old_term_id": "PV-T01B", "merged_into": "PV-T01",
    "before": {"zh": "旧词形", "en": "OLD"}, "after": {"zh": "规范中文首选词", "en": "canonical English preferred term"},
    "reason": "依据 CR-01 合并重复词形并保留稳定主键", "evidence_ids": ["EV-01"]
  }],
  "uncertainties": [{"kind": "offline_scope", "detail": "实际阅读范围及缺全文影响"}],
  "contract_overrides": {}
}
```
要点提醒：纯 `build` 模式无旧表修订时 `changes` 诚实填 `[]`；完成本模式全部核验即设 `status="answered"`（依规将证据不足项入 `pending.json` 仍属完整交付，绝不误降级为 `"partial"`）；若 `case.json` 在 `output_contract` 中声明自定义根键，在 `contract_overrides` 内补充对应键值即可。

2. `/app/work/evolution_notes.md`（1,000–2,500 字中文，建议使用 `###` 小标题）：系统阐述离线覆盖范围、独立文献去重依据、缺全文影响、同义归并与异义拆分判据、定量边界核查及逐条变更请求处理逻辑。

### 步骤 4：规则终检、五维一致性审计与全套发布（`finalize --autofix`）
```bash
python3 /skills/weekly-skill/scripts/run_skill.py finalize --input /input --work /app/work --out /app/output --autofix
```
非破坏性 `--autofix` 保留全部已核验作者词条，仅安全剥离待补证项废弃标签、清空无证据待补证项推测定义、贴合 `>= 0.88` 空白微漂原句并补全溯源键；随后完整校验外键、逐字引文、不等号守恒、离线红线及五维一致性，并落盘全套交付件与 `<= 19,500 B` 的 `result.json`。
- 收到 `"ok": true` 且 `hard_errors` 为空时**立即结束任务**，不再读取 `/app/output/*` 或执行额外命令，依据返回计数简洁总结即可。
- 若存在 `hard_errors`，仅针对报错条目定点修订 `/app/work/atlas_draft.json` 后重跑步骤 4 一次。

## 五、交付前可追溯核对清单与三态降级

- **可追溯核对**：① 全部 `terms[]` 至少绑定 1 条 `definition` 或 `bilingual_mapping` 逐字证据；② `audit`/`maintain` 覆盖旧表全部 `term_id` 与全部 `request_id`；③ 无证据 `pending[]` 条目 `definition == ""` 且不含 `administrative_status`；④ `result.json` 覆盖 `output_contract` 全键且体积 `<= 19,500 B`。
- **三态兜底**：输入目录缺失（`input_error`）、空配置 `{}` 或无文献材料（`insufficient_evidence`）以及单命令 `auto` / `--selftest` 均安全以退出码 `0` 写出合法 `result.json` 与配套空表，绝不崩溃或伪造内容，且不使用任何推诿式防御套话。
- **按需查阅（常规执行无需读取）**：[ISO 30042 TBX 概念建模参考](references/iso30042_tbx_concept_guide.md) | [双语一致性审计策略与交付细则](references/bilingual_consistency_policy.md)。
