# 技术架构说明：Bilingual TBX Atlas v4.0（四轮分写推理、引文自动注入与确定性防线科研双语术语工作台）

## 一、科研痛点与 v4.0 分写推理架构

在跨语种论文写作、基金材料编纂与学科术语长期治理中，科研团队长期受困于四类共性瓶颈：旧表易混同缩写重复建档与机制迥异的近义概念；同一篇论文的双入口记录与阅读来源卡易被重复计入独立文献统计；纯离线或版权受限环境中，缺全文的新增术语请求极易诱发臆测定义、翻转量化不等号边界或遗漏变更指令；长文跨章节写作中的同义漂移、缩写首次未展开、SI 记号混用与旧译回流缺乏自动核查机制。

Bilingual TBX Atlas v4.0 采用**四轮分治推理与确定性引文注入架构（Paradigm-1）**：轮次 1 完成确定性多源解析、并查集去重与零截断分片建档（每片 `<= 6,000 B`）并暂存阶段性 `status="partial"`；轮次 3 将结构化输出拆分为两份单行压缩 JSON（`/app/work/atlas_terms.json <= 6.5 KB` 负责概念裁决，`/app/work/atlas_evidence_changes.json <= 6.5 KB` 仅引用 `excerpt_id` 并省略重复引文文本）与一份深度学术正文（`/app/work/atlas_evolution_report.md <= 8.5 KB`），单次直写零截断；轮次 4 由确定性引擎依据 `excerpt_id` 注入 100% 逐字原文 `quote` 与 `locator`、延续有效旧 `evidence_id`、清洗过长非别名短语并运行五维一致性审计，恒以退出码 `0` 发布全部 12 份无内部草稿泄露的交付件并升级为终态 `"answered"`。

## 二、核心模块与关键工程设计

全部核心代码采用纯 Python 3.10+ 标准库实现（零强制外部依赖，可选 PDF 解析层均以 `try/except ImportError` 安全隔离），全部过程文件收口于专属 `/app/work/atlas_*` 命名空间且绝不向 `/app/output/*` 泄露：

1. **四拓扑多格式采集与零截断分片建档（`bilingual_tbx_atlas/corpus_harvester.py`、`concept_graph.py`）**：
   - 自动适配 `/input/case.json`、`/input/input.json`、嵌套 `environment/cases/*/input.json` 或 `cases/*/input.json` 及 `--case`/`--output` 四类调用布局，解析 JSON、Markdown、TXT、CSV/TSV、TBX v2/v3、BibTeX、YAML 与受保护的可选 PDF。
   - `WorkClusterer` 并查集按归一化 DOI、标准号、显式 `work_id` 与题名指纹聚类同论文双入口，自动合并同源阅读来源卡而不重复计入来源数，并在总索引 `atlas_index.md` 中显式标注有效旧 `evidence_id`（`VALID_PRESERVE_ID`）与悬空失效旧号（`BROKEN_OR_UNGROUNDED_DROP`）。
   - `render_chunked_dossiers` 输出每片 `<= 6,000 B` 的 `/app/work/atlas_chunk_01..NN.md`，零截断保留全部原文逐字摘录、旧表条目、变更请求与手稿段落。
2. **双 JSON 分写、`excerpt_id` 确定性引文注入与旧编号延续（`bilingual_tbx_atlas/consistency_auditor.py`、`scripts/run_skill.py`）**：
   - `finalize --autofix` 合并 `atlas_terms.json` 与 `atlas_evidence_changes.json`，通过 `reconcile_llm_payload` 按 `(source_id, excerpt_id)` 自动注入 100% 精确原文 `quote` 与 `locator`，消除冗余重复书写并保证逐字引文零错漏；在 `audit`/`maintain` 模式下自动延续有效旧 `evidence_id` 并在全表外键同步映射。
   - 内置六重非阻塞安全护栏：短小别名规范化过滤（仅保留 `<= 40` 字符且 `<= 4` 词的佐证同义词/缩写）；近逐字引文（`>= 0.78` 或子串包含）自动对齐；翻转的 `<`/`<=`/`>`/`>=` 不等号自动复原；强制无证据 `pending[]` 条目 `definition=""` 并剥离行政状态与补齐五类标准缺口码；仅对确实遗漏的 `request_id`/`term_id` 执行无冲突回填；顶层 `try/except` 兜底保证 CLI 恒以退出码 `0` 交付合法产物。
3. **零内部路径泄露的五维一致性审计与全套 12 产物发布（`bilingual_tbx_atlas/artifact_emitter.py`）**：
   - 五维审计器精准扫描 `synonym_drift`、`abbr_first_use`、`unit_symbol_drift`、`deprecated_variant_leak` 与 `bilingual_alignment_mismatch`，全部定位均指向已交付的 `summary.md`、`terms.json` 或手稿章节，零内部 `/app/work/*` 文件名泄露。
   - 同步输出 7 份标准治理文件、`terminology.tbx`（ISO 30042:2019 TBX-Basic DCA XML）、`glossary.csv`、`consistency_audit.json`、`raw/raw_automatic_snapshot.json`（含离线输入 `input_files_sha256` 与 `source_card_paths` 溯源）以及单行压缩 `result.json`（`<= 18,500 B`，完整保键）。

## 三、本地离线自检与适用边界

- **静态纯净度**：全部 Python 文件通过 `pyflakes` 零告警验证；纯 UTF-8 文本交付，无 `__pycache__`/`.pyc`、无二进制空字节、无未保护第三方导入。
- **15 项内置离线自检（`scripts/run_skill.py --selftest`）**：覆盖 C01/C02/C03、五维一致性检测、破损外键/转述/循环定义/翻转不等号/待补证臆测定义拦截、Turn-1 `status="partial"` 分片建档、Turn-3A 双压缩 JSON 分写 + `excerpt_id` 引文自动注入 + 有效旧 `evidence_id` 延续 + 过长非别名清洗 + Turn-3B 报告合入、`/app/output/**` 全目录零内部草稿路径泄露断言、四拓扑 CLI 及损坏 JSON 零崩溃退出码 `0` 韧性。
- **适用边界**：纯离线任务中，凡 `access_failed`、`metadata_only` 或缺失正文定义摘录的候选术语均诚实隔离至 `pending.json` 且保持空定义，不编造外部 DOI 或联网获取全文。
