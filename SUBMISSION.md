# 作品说明：Bilingual TBX Atlas（科研双语术语库构建、维护与一致性治理工作台）

## 场景定位与解决的真实痛点

科研团队在撰写跨语种论文、整理评审回复与长期迭代学科词表时，普遍遇到五类顽疾：其一，旧词库按字面词形罗列，同一概念的不同缩写、繁简写法被拆成多条，而同形异义概念却被误合；其二，同一篇论文的预印本、镜像链接与来源阅读卡常被重复计为多篇独立文献；其三，维护阶段面对缺失全文或受限外链的新增请求时，人工或模型容易凭背景知识臆测定义甚至静默丢弃请求；其四，跨章节写作中频繁发生同义词形漂移、缩写首次出现未展开、SI 单位记号混用（如 `°C` 与 `℃`、`μm` 与 `um`）及已废弃旧译回流；其五，缺少符合国际交换标准的机读术语产出，难以直接复用到后续审校与协作流程。

Bilingual TBX Atlas 面向纯离线容器环境，完整支持旧表核查（`audit`）、多文献新建（`build`）与版本变更维护（`maintain`）三类业务闭环，严格坚守不联网取全文、不编造凑数、不篡改原文量化边界与不静默删改旧条目的底线。

## 架构设计与关键技术突破

本作品采用纯 Python 3.10+ 标准库模块化架构（零强制第三方依赖，可选 PDF 提取全部受 `try/except ImportError` 保护），由说明入口、两份单跳参考规范、五个高内聚核心模块、轻量命令行封装与独立的光伏叠层示范样例组成：

1. **高信噪比执行手册与参考体系**：
   - `SKILL.md` 明确输入别名映射、全套交付产物契约、ISO 1087/704/30042 术语学红线、五维一致性检查规则与四步紧凑 CLI 闭环，控制单轮工具开销且无冗余探索指令。
   - `references/iso30042_tbx_concept_guide.md` 与 `references/bilingual_consistency_policy.md` 提供单跳标准速查，将概念中心原则、TBX v3 元素结构、标准缺口码与非破坏性自动修补策略清晰解耦。
2. **并查集文献聚类与多格式离线采集（`bilingual_tbx_atlas/concept_graph.py`、`corpus_harvester.py`）**：
   - 统一解析 `input.json`、`case.json`、旧表、原证据、变更请求、来源卡、CSV/TSV、TBX XML、BibTeX 与手稿章节，合并同 `source_id` 来源卡避免重复计数。
   - 采用并查集（`WorkClusterer`）基于归一化 DOI、标准号、显式 `work_id` 及题名指纹将同论文镜像稳定聚合为唯一 `work_id`，输出紧凑的 `/app/work/atlas_dossier.md` 与严格区分 `QUOTE:` / `NOTE_DO_NOT_QUOTE` 的 `/app/work/quote_ledger.txt`。
3. **ISO 30042 治理终检与五维跨章节一致性审计（`bilingual_tbx_atlas/consistency_auditor.py`）**：
   - 强制校验概念唯一性、每概念每语种唯一 `preferredTerm-admn-sts`、属加种差防循环定义、100% 跨表外键（兼容合并历史 `old_term_id` 追溯）与全语料逐字引文匹配、不等号方向守恒、旧表与变更请求零漏处理及离线诚实守卫。
   - 新增五维确定性跨章节一致性审计器，精准定位同义漂移（`synonym_drift`）、缩写首次未展开（`abbr_first_use`）、SI 符号混用（`unit_symbol_drift`）、废弃词回流（`deprecated_variant_leak`）及中英括注偏差（`bilingual_alignment_mismatch`），零异常时诚实输出 `[]`。
   - 非破坏性 `--autofix` 严格保留作者已核验内容，仅安全剥离待补证项废弃标签、清空无证据待补证项的推测性定义、贴合高相似空白微漂原句并防止健康案例被错误降级为 `partial`。
4. **全套无损落盘与紧凑契约发布（`bilingual_tbx_atlas/artifact_emitter.py`、`scripts/run_skill.py`）**：
   - 同步输出 7 份核心交付件（`terms.json`、`pending.json`、`sources.json`、`evidence.json`、`changes.json`、`run-log.json`、`summary.md`），并保证 `summary.md` 始终渲染结构化术语/待补证/变更/一致性表格后再合入深度演化正文；同步生成合法 ISO 30042:2019 `terminology.tbx`（带原文上下文与出处）、`glossary.csv`、`consistency_audit.json`、`raw/raw_automatic_snapshot.json` 以及严格控制在 `19,500 B` 内且 100% 展平 `output_contract` 根键的 `result.json`。
5. **全新光伏叠层离线示范样例（`examples/perovskite_tandem_tbx_demo/`）**：
   - 完整演示钙钛矿/硅叠层太阳电池光伏表征 `maintain` 场景，涵盖双入口 DOI 归并、来源卡不重计、重复词形合并保 ID、定量边界补全、受限全文 `access_failed` 路由待补证，以及含跨章节缩写/单位漂移的手稿一致性审计。

## 本地离线验证记录

所有验证均在本地离线沙箱完成（不包含任何线上平台预测或虚构分数）：

- **静态代码检查**：全部 7 个 Python 文件通过 `pyflakes` 零告警检查，无未保护第三方依赖导入，无字节码残留与 NUL 二进制文件。
- **12 项内建自动化自检（`scripts/run_skill.py --selftest`）**：12/12 全部通过，完整覆盖 `C01` 旧表审计、`C02` 建表与并查集去重、`C03` 变更维护与合并历史外键、五维一致性审计器触发、外键断链/转述与注释冒充引文/漏处理变更请求/循环与举例定义/不等号翻转与联网宣称/待补证项推测定义拦截、三态优雅降级及 19.5 KB `result.json` 体积压测。
- **跨领域与三态实测**：分别在自带钙钛矿叠层样例、外部结构生物学冷冻电镜样例、缺失目录与空配置 `{}` 上执行三态验证，均以退出码 `0` 交付结构合法且外键自洽的全部文件，终端输出严格控制在 `2 KB` 内。

已知适用边界：在纯离线环境下，对于 `access_failed` 或 `metadata_only` 文献所涉新术语，系统诚实路由至 `pending.json` 并留空定义，待人工获取原文后再开展后续版本维护。
