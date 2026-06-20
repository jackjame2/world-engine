# ADR 0008:单写者事务的写-写冲突模型(写入格 + FIFO 决议)

- 状态:已接受
- 日期:2026-06-20
- 里程碑:M4(导演)

## 背景

开发文档 §6.1 要求一切写入只经 `Director.commit → Canon.apply` **串行落盘**(单写者),
且 `Transaction.conflicts()` 要做"暂存间的冲突检测"。多个 NPC 同回合提交意图,可能彼此
矛盾(同一角色被安排去两个地方、同一物品给两个人……)。问题:**冲突如何定义、如何决议**,
才能既守住 §1.3 fail-closed("绝不放一条矛盾过关"),又不越权去做 validator(§7)的语义核对?

## 决策

把冲突限定为**写-写矛盾**,用"写入格"抽象 + FIFO 决议。

- **写入格(write cell)**= `(谓词, 主体[, ...])`。每个状态写入事件映射到一个格与一个值:
  - MOVE → `(("location", actor), to)`;GIVE → `(("holds", item), 新持有者)`;
    KILL → `(("status", target), "dead")`;ASSERT_FACT → `(("fact", subj, pred), obj)`;
    REVEAL_FACT → `(("reveal", fid), True)`;SPAWN_* → `(("exists", id), id)`。
  - SPEAK / PERCEIVE 不写状态 → 无格 → 永远不冲突。
  - 粒度刻意做到"实体 × 谓词":不同角色各自的位置是不同格 —— 两个 NPC 同去广场**不**冲突;
    同一角色被安排去两地才冲突。
- **决议**:同一格只保留**第一个**写者(FIFO,先到先得)。后到者:
  - 值相同 → 幂等重复,丢弃(避免重复账本事件,如两人同杀一人);
  - 值不同 → 写-写冲突,丢弃(fail-closed:绝不让两笔矛盾同时落进 Canon)。
- `conflicts()` 只把"值不同"报成冲突;丢弃记录写进 `StoryDirector.dropped_log` 备审计。

**职责边界**:本层只判"写-写矛盾"。语义违例 —— 死者行动、给出没有的东西、认知泄密 ——
是 §7 validator(M1/M2)的事,导演**不越权重做**(也避免与并行开发的 M1 冲突)。

## 后果

- 好:冲突检测是**确定性集合运算**(命中同格即冲突),可单测、可复现,无需 LLM "感觉"。
  与 §4.5"把模糊判断降维成集合运算"的精神一致。
- 好:单写者 + FIFO 决议保证 Canon 永远收不到自相矛盾的写入对;账本/Canon lock-step
  落盘,replay==state 不变量在多写者下仍成立。
- 取舍:FIFO 是简单且确定的优先级;"按重要性/导演意图排序"留待后续(可在 commit 前对
  暂存重排,不改本模型)。"acting-while-dead" 等跨格语义留给 validator,不在事务层兜底。
- 边界:写入格按当前事件契约硬编码;新增改状态的事件类型时需同步扩 `write_cell`。

## 评审澄清(M4 多智能体评审)

- **单写者是"模块内强约束 + 全局约定"**:在 `director/` 内部,`Canon.apply` 只经
  `commit → _apply_committed` 触达,秘密也只走注入的 committer,无旁路。但 `MemoryCanon.apply`
  本身仍是公开方法 —— M0 的 `bootstrap` 装配阶段就合法直调它。因此"只许导演事务写"在
  M4 是**约定**,不是类型级强制;真正的写令牌封装留待 engine/cli(M1+)落地时一并收口。
- **依赖方向**:`director/` 直接 import 了 `llm` 与 `store`(账本 lock-step 落盘),严格说
  比 §2.3 依赖表里 `director → canon, generation` 多了两条边。这既非环也非反向依赖
  (无人依赖 `director`),且是自包含 M4 的必然(generation 尚不存在)。注:§2.1/§1.3 的
  架构图本就画了 `DIR ⇢ LLM` 直连,与 §2.3 表略有出入;待 generation/engine 落地时再统一,
  并决定账本接线是否上移到 engine。
