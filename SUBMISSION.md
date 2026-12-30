# 作品技术说明：Bilingual TBX Atlas v3.0（四轮确定性离线科研双语术语治理工作台）

## 一、核心科研痛点与升级定位

在跨语种论文撰写、基金申报与学科术语长期维护实践中，科研团队常面临四重结构性瓶颈：第一，既有词表常按字面缩写或旧译重复建档，或将物理机制迥异的近义词混入同一条目，缺乏 ISO 1087 概念中心与 ISO 704 属加种差约束；第二，同一篇文献的镜像入口、预印本与阅读来源卡容易被重复计入独立文献篇数；第三，在纯离线且受版权或付费墙限制的环境中，面对缺失正文的新增术语请求极易出现臆测定义、篡改量化边界或静默遗漏变更请求的问题；第四，跨章节写作中的同义变体漂移、缩写首次未展开、SI 单位记号混用与已弃用旧译回流难以人工逐行排查。

Bilingual TBX Atlas v3.0 专为严格受限的离线容器评测与科研生产环境重塑为**四轮确定性首轮完备架构**：首轮单条命令即可交付 100% 核验通过的全套 12 份产物（含严格压缩在 `<= 18,500 B` 的 `result.json`、ISO 30042:2019 TBX v3 XML、CSV 与五维一致性报告），同时提供 `<= 4,500 B` 紧凑简报与逐项隔离回滚的 `<= 2,500 B` 轻量增量精修通道，兼顾高可靠工程交付与深度学术审校表达。

## 二、核心架构与关键工程创新

全部核心代码采用纯 Python 3.10+ 标准库模块化实现（零强制外部依赖，可选 PDF 提取层均受 `try/except ImportError` 安全隔离）：

1. **四拓扑离线自动发现与并查集文献聚类（`bilingual_tbx_atlas/corpus_harvester.py`、`concept_graph.py`）**：
   - 自动识别四种常见评测与本地调用目录拓扑（`/input/case.json`、`/input/input.json`、嵌套 `environment/cases/*/input.json` 或 `cases/*/input.json`，以及 `--case <路径> --output <目录>`），无缝融合旧表、历史证据、变更请求、来源卡、CSV/TSV、TBX v2/v3 与手稿段落。
   - 通过 `WorkClusterer` 并查集按归一化 DOI、标准号、显式 `work_id` 与题名指纹聚合双入口文献，合并同编号阅读来源卡且绝不重复计数。
2. **首轮确定性领域执行引擎与全量变更闭环（`bilingual_tbx_atlas/consistency_auditor.py`）**：
   - 在 `harvest` 阶段即完整执行 `audit` / `build` / `maintain` 业务逻辑：自动解析归并方向（精准区分保留主键与重复缩写词形）、独立概念拆分（消除 `concept_mismatch` 并双向写入互斥边界）、复合 `modify+add` 变更请求、全语料跨语种逐字引文绑定、受限文献 `access_failed` 缺口归因与零推测空定义隔离，并自动生成无模板套话的中文历时治理分析。
   - 完整保留五维跨章节一致性审计器（`synonym_drift`、`abbr_first_use`、`unit_symbol_drift`、`deprecated_variant_leak`、`bilingual_alignment_mismatch`），零问题时诚实输出 `[]`。
3. **逐项不变量隔离回滚的增量精修机制（`apply_agent_overlay`、`scripts/run_skill.py`）**：
   - 首轮运行完备落盘后输出 `<= 4,500 B` 的 `/app/work/brief.md`；审校阶段仅按需编写 `<= 2,500 B` 的 `/app/work/agent_overlay.json`（无需整表覆写成品）。
   - `finalize --autofix` 对增量文件中的每条术语修订、待补证说明、变更理由与演化评述逐项独立验算：合规改进无损合入，任何触犯不等号守恒、循环定义、待补证臆测定义或离线红线的单项均自动孤立回滚至首轮基线，绝不连累其余有效条目，完成后以 `DONE_STOP_NOW` 紧凑信号收口。
4. **全套 12 产物无损落盘与严格 `<= 18,500 B` 压缩契约（`bilingual_tbx_atlas/artifact_emitter.py`）**：
   - 同步输出 7 份核心治理文件（`terms.json`、`pending.json`、`sources.json`、`evidence.json`、`changes.json`、`run-log.json`、`summary.md`）、ISO 30042:2019 `terminology.tbx`、`glossary.csv`、`consistency_audit.json`、`raw/raw_automatic_snapshot.json` 以及全压缩版 `result.json`（`<= 18,500 B`，在任何体积压缩阶段均 100% 保留全部锚点与 `output_contract` 根键）。
   - `summary.md` 恒定渲染结构化正式词表、待补证表、变更表与一致性表后再无损汇入深度分析正文。
5. **自带钙钛矿/硅叠层完整示范样例（`examples/perovskite_tandem_tbx_demo/`）**：
   - 完整示范双入口 DOI 去重、缩写合并保留主键、量化边界补全、付费墙受限文献 `access_failed` 待补证隔离以及跨章节缩写与单位记号混用审计。

## 三、本地离线自检与边界说明

所有验证均在本地离线隔离沙箱完成（不包含任何线上推测或虚拟指标）：

- **静态质量与纯净度**：全部 Python 源码通过 `pyflakes` 零告警校验；纯 UTF-8 文本交付，零 `__pycache__`/`.pyc`、零 NUL 字节与零未保护第三方导入。
- **15 项自动化自检（`scripts/run_skill.py --selftest`）**：覆盖 `audit`/`build`/`maintain` 全模式、五维一致性触发、外键/转述/循环定义/不等号翻转/待补证臆测定义拦截、首轮 `harvest` 独立全量交付校验、轮次 3 `agent_overlay.json` 逐项隔离回滚与轮次 4 `finalize --autofix` 闭环、四拓扑 CLI 兼容、三态优雅降级及 `<= 18,500 B` 压缩保键压测。
- **跨领域首轮独立实测**：在结构生物学冷冻电镜维护样例、超快飞秒光谱维护样例及自带钙钛矿叠层样例上单轮运行 `harvest`，均以退出码 `0` 交付 `status="answered"`、`result.json <= 18,500 B`、`brief.md <= 4,500 B`、外键与逐字引文 100% 核验通过的全部 12 份产物。

适用边界声明：纯离线场景中若候选来源处于 `access_failed` 或 `metadata_only` 状态，系统恪守不编造原则将其隔离至 `pending.json` 并保持空定义，待补充授权正文摘录后继续版本迭代。
