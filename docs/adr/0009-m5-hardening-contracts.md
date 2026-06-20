# ADR 0009:M5 加固核对的契约与设计取舍

- 状态:已接受
- 日期:2026-06-20
- 里程碑:M5(加固核对,指标驱动)

## 背景

M5 要在「多 worktree 并行、M1–M4 由别处稍后合并」的前提下,只交付**加固核对的增量**:
扩硬规则面积、软核对带 grounding + 交叉裁判、崩坏率/软核对触发率指标看板(开发文档 §7.4 / §12)。
难点:M5 依赖的 `Rule` 协议、`EpistemicStore`(认知边界)等本应由 M1 落地,但 M1 尚未存在于本树。

## 决策

### 1. 依赖**窄结构化协议**,不 import M1 的具体模块

`validator/base.py` 定义两个最小协议:
- `CanonView`:`query / character / snapshot`(真实 `MemoryCanon` 天然满足);
- `KnowsView`:`knows(holder_id, prop) -> bool`(真实 `EpistemicStore` 天然满足)。

规则只认这两件最小能力。Python `Protocol` 是结构化的——无需继承、无需 import 即满足。
于是 M5 可独立编译、独立单测,M1 合并后零改动接上。

### 2. 写动作严于纯断言(PossessionRule 的两档门槛)

- **给予/转移**(写世界):给出者必须被**证明**持有该物品(`holds == TRUE`);
  `FALSE` 与 `UNKNOWN` **都判违例**——fail-closed 针对的正是「让矛盾落进 Canon 的入口」。
- **持有断言**(纯描述,不改状态):仅当 `holds == FALSE`(可证伪)才拦;`UNKNOWN` 放行。
  避免对尚不可裁决的命题过度拦截、拖垮生成手感(§13)。

### 3. 交叉裁判缓解「谁来核对核对者」(§7.4)

`GroundedSoftChecker` 要求面板里 N 个独立裁判**一致**才放行;任一反对、彼此分歧、或调用
出错,一律判违例(fail-closed)。单个 LLM 会自说自话确认自己对;多裁判一致把「自我确认」
概率压低,任何分歧都倒向拒绝。另设一道确定性「言之有物」前置,空话不浪费 LLM 调用。

### 4. 崩坏率需要标签,故拆成两层

`ValidationMetrics` 对**无标签**的线上回合直接算「软核对触发率/拒止率」;**崩坏率**(本应拦却
放行)需要金标签,由 M6 红队语料喂入。M5 造尺子,M6 加载荷。

### 5. 默认装配自动发现 M1 规则

`build_default_pipeline()` 尝试 import M1 的 `epistemic_leak / life_status / location`,
失败则静默跳过(预期内),合并后自动接上。M5 自身的 `possession / timeline` 始终可用。

## 后果

- 好:M5 完全自洽——本 worktree 即可全量单测(47 个新测试),崩坏率回归(M6)绿;
  且对 M1 的合并**零耦合改动**。
- 取舍:`validator/base.py` 的 `Rule` 协议与 M1 计划中的同名文件**可能在合并时产生冲突**。
  缓解:本文件严格照开发文档 §7.3 写成最小规范形态,二者应近乎一致,冲突易解。
  合并归属由编排者(用户)决定。
- 取舍:窄协议放弃了对 `Canon` 全协议的静态类型保证,换取解耦。因仅用到 query/character/
  snapshot/knows 四个方法,风险可控。
