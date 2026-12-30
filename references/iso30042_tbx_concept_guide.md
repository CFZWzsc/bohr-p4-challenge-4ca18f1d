# ISO 1087 / ISO 704 / ISO 30042 (TBX v3) 概念中心术语建模参考

## 1. 概念中心制（Onomasiological Architecture）

依据 ISO 1087:2019，专业术语库以“单一科学概念”而非“字面词形”为组织单元：

- **概念唯一主键（`concept_id`）**：每一项独立的物理、化学、生物或工程概念建立唯一 `conceptEntry`。
- **同义归并**：同一概念的全称、缩写、单复数或地区习惯译法全部归入同一 `conceptEntry`，首选规范表达写入 `zh`/`en`，其余合法变体写入 `aliases`。
- **同形异义拆分**：若相同词形在不同实验语境中指代不同机制或测量对象，必须拆分为两个独立的 `concept_id` 并明确差异化使用边界，禁止强行合并。

## 2. ISO 704 属加种差内涵定义与数值守恒

- **结构要求**：正式词条的 `definition` 须清晰陈述“上位类属（genus）+ 本质区分特征（differentia）”。
- **禁止项**：禁止以被定义词复读自身（如“X 是指 X 现象”），禁止用“例如 / e.g. / such as”等举例句冒充内涵定义。
- **边界守恒**：`usage_boundary` 中的物理量数值、有效数字、SI 单位及 `<`、`<=`、`>`、`>=` 不等号方向必须与绑定原文摘录严格一致，严禁翻转不等号或凭空虚构范围。

## 3. ISO 30042:2019 (TBX v3) XML 映射与行政状态机

本工具自动将正式词条导出为符合 `urn:iso:std:iso:30042:ed-2`（TBX-Basic DCA）的 `terminology.tbx`，并兼容读取既有 TBX v2/v3 文件：

| 层次 | ISO 30042:2019 (TBX v3) 元素 | TBX v2 对应旧元素 | 语义与约束 |
|---|---|---|---|
| 根元素 | `<tbx type="TBX-Basic" style="dca" xml:lang="zh">` | `<martif>` / `<tbx>` | 声明标准命名空间与默认语种 |
| 概念层 | `<conceptEntry id="CONCEPT-...">` | `<termEntry>` | 挂接 `<descrip type="subjectField">`、`<descrip type="definition">` 与 `<note type="usageBoundary">` |
| 语种层 | `<langSec xml:lang="zh\|en">` | `<langSet>` | 隔离中英文表述空间 |
| 术语层 | `<termSec>` | `<tig>` | 挂接 `<term>`、`<termNote type="administrativeStatus">`、原文上下文 `<descrip type="context">` 与出处 `<descrip type="source">` |

### 行政状态取值红线

| 术语角色 | `administrativeStatus` 取值 | 硬性规则 |
|---|---|---|
| 语种首选词 | `preferredTerm-admn-sts` | 每个概念在 `zh` 和 `en` 下**严格唯一（至多且必有 1 个）** |
| 允许别名/缩写 | `admittedTerm-admn-sts` | 自动由 `aliases` 按语种导出 |
| 弃用旧译/误译 | `deprecatedTerm-admn-sts` | 必须附带 `deprecated_reason`（导出为 `<note type="deprecationRationale">`），若有替代词须指向有效 `term_id` |
| 待补证候选 (`pending.json`) | **严禁挂接行政状态** | 仅记录 `status="pending"` 与标准缺口码；无证据条目 `definition` 必须留空 `""` |
