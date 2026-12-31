# 技术架构说明：Bilingual TBX Atlas v4.5（三步首步完备基线、引文自动注入与无损终检科研双语术语工作台）

## 一、科研痛点与 v4.5 三步无损架构

在跨语种论文写作、基金材料编纂与学科术语长期治理中，科研团队常面临四类共性瓶颈：旧表易混同缩写重复建档与机制迥异的近义概念；同一篇论文的双入口记录与阅读来源卡易被重复计入独立文献统计；纯离线或版权受限环境中，缺全文的新增术语请求极易诱发臆测定义、翻转量化不等号边界或遗漏变更指令；长文跨章节写作中的同义漂移、缩写首次未展开、SI 记号混用与旧译回流缺乏自动核查机制。

Bilingual TBX Atlas v4.5 采用**三步 OpenClaw 通用首步完备与无损终检架构**：
- **步骤 1（`harvest`）**：单次离线执行即可完成多源解析、并查集 `work_id` 去重、零截断分片建档（每片 `<= 6,000 B`），并直接通过确定性基线引擎与防线核验写出全部 12 份完整、零草稿泄露的终态 `"answered"` 交付件（`result.json <= 18,500 B`），保证即使零模型精炼轮次也能一次交付高质量完整产物。
- **步骤 2（可选学术精炼）**：模型通读 `/app/work/atlas_index.md` 与 `atlas_chunk_*.md` 后，可按需写入概念裁决（`/app/work/atlas_terms.json`）、引证与变更（`/app/work/atlas_evidence_changes.json`，可省略 `quote`/`locator` 由终检确定性注入）及历时演化正文（`/app/work/atlas_evolution_report.md`），每文件控制在 `<= 10.5 KB` 内且兼容标准缩进或紧凑 JSON。
- **步骤 3（`finalize --autofix`）**：非破坏性融合步骤 2 精炼成果，按 `excerpt_id` 注入 100% 逐字原文 `quote` 与 `locator`、延续有效旧 `evidence_id`、清洗过长非别名短语并运行五维一致性审计；若步骤 2 文件缺失、为空或格式损坏，则逐字节无损保留步骤 1 的 12 份 `"answered"` 完整产物并以退出码 `0` 收口。

## 二、核心模块与关键工程设计

全部核心代码采用纯 Python 3.10+ 标准库实现（零强制外部依赖，可选 PDF 解析层均以 `try/except ImportError` 安全隔离），全部过程文件收口于专属 `/app/work/atlas_*` 命名空间且绝不向 `/app/output/*` 泄露：

1. **四拓扑多格式采集与零截断分片建档（`bilingual_tbx_atlas/corpus_harvester.py`、`concept_graph.py`）**：
   - 自动适配 `/input/case.json`、`/input/input.json`、嵌套 `environment/cases/*/input.json` 或 `cases/*/input.json` 及 `--case`/`--output` 四类调用布局，解析 JSON、Markdown、TXT、CSV/TSV、TBX v2/v3、BibTeX、YAML 与受保护的可选 PDF。
   - `WorkClusterer` 并查集按归一化 DOI、标准号、显式 `work_id` 与题名指纹聚类同论文双入口，自动合并同源阅读来源卡而不重复计入来源数，并在总索引 `atlas_index.md` 中显式标注有效旧 `evidence_id`（`VALID_PRESERVE_ID`）与悬空失效旧号（`BROKEN_OR_UNGROUNDED_DROP`）。
   - `render_chunked_dossiers` 输出每片 `<= 6,000 B` 的 `/app/work/atlas_chunk_01..NN.md`，零截断保留全部原文逐字摘录、旧表条目、变更请求与手稿段落。
2. **首步完备基线、`excerpt_id` 确定性引文注入与无损回退（`bilingual_tbx_atlas/consistency_auditor.py`、`scripts/run_skill.py`）**：
   - `harvest` 在无模型轮次下即运行 `build_offline_draft` + `build_offline_prose` + `audit(autofix=True)` + `ArtifactEmitter.emit_all`，立即交付完整 12 份 `"answered"` 产物并落盘 `atlas_baseline.json`。
   - `finalize --autofix` 合并合法的步骤 2 精炼文件，通过 `reconcile_llm_payload` 按 `(source_id, excerpt_id)` 自动注入 100% 精确原文 `quote` 与 `locator`，在 `audit`/`maintain` 模式下自动延续有效旧 `evidence_id` 并在全表外键同步映射；当步骤 2 精炼文件缺失、为空或解析异常时，直接检测并无损保留步骤 1 的 12 份完整产物。
   - 内置六重非阻塞安全护栏：短小别名规范化过滤（`<= 40` 字符且 `<= 4` 词）；近逐字引文（`>= 0.78` 或子串包含）自动对齐；翻转不等号自动复原；强制无证据 `pending[]` 条目 `definition=""` 并剥离行政状态与补齐五类标准缺口码；无冲突回填遗漏的 `request_id`/`term_id`；顶层 `try/except` 保证 CLI 恒以退出码 `0` 交付合法产物。
3. **零内部路径泄露的五维一致性审计与全套 12 产物发布（`bilingual_tbx_atlas/artifact_emitter.py`）**：
   - 五维审计器精准扫描 `synonym_drift`、`abbr_first_use`、`unit_symbol_drift`、`deprecated_variant_leak` 与 `bilingual_alignment_mismatch`，全部定位均指向已交付的 `summary.md`、`terms.json` 或手稿章节，零内部 `/app/work/*` 文件名泄露。
   - 同步输出 7 份标准治理文件、`terminology.tbx`（ISO 30042:2019 TBX-Basic DCA XML）、`glossary.csv`、`consistency_audit.json`、`raw/raw_automatic_snapshot.json`（含离线输入 `input_files_sha256` 与 `source_card_paths` 溯源）以及紧凑版 `result.json`（`<= 18,500 B`，完整保键）。

## 三、本地离线自检与适用边界

- **静态纯净度**：全部 Python 文件通过 `pyflakes` 零告警验证；纯 UTF-8 文本交付，无 `__pycache__`/`.pyc`、无二进制空字节、无未保护第三方导入。
- **15 项内置离线自检（`python3 /skills/weekly-skill/scripts/run_skill.py --selftest`）**：覆盖 C01/C02/C03、五维一致性检测、破损外键/转述/循环定义/翻转不等号/待补证臆测定义拦截、步骤 1 独立完备 `"answered"` 12 产物与分片建档、步骤 2 标准缩进 JSON 精炼 + `excerpt_id` 引文注入 + 有效旧 `evidence_id` 延续 + 过长非别名清洗 + 深度报告合入、`/app/output/**` 全目录零内部草稿路径泄露断言、四拓扑 CLI 以及缺失/空白/损坏精炼文件下的逐字节无损回退验证。
- **适用边界**：纯离线任务中，凡 `access_failed`、`metadata_only` 或缺失正文定义摘录的候选术语均诚实隔离至 `pending.json` 且保持空定义，不编造外部 DOI 或联网获取全文。
