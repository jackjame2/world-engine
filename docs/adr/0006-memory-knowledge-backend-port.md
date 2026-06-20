# ADR 0006:记忆子系统经窄端口依赖知识层(KnowledgeBackend)

> 注:本 ADR 原编号 0005,因与并行落地的 M1「LLM 接入策略」ADR 0005 撞号,合并时改为 0006。

- 状态:已接受
- 日期:2026-06-20
- 里程碑:M3(记忆与遗忘)

## 背景

开发文档的依赖方向是 `memory → epistemics`(§2.3):记忆/遗忘作用在**逐角色的
知识条目 `Knowledge`** 上 —— 衰减 salience、产生遗忘候选、盖章 tombstone、回溯重评
回灌(§5)。而 `Knowledge` 由 `epistemics.propagate` 在回合里产出(M2)。

落地时遇到一个时序问题:**M3 要先于 M2 写**(本次任务的约束),且 M1/M2 由另一路
并行开发。若 `memory` 直接 `import` 某个具体的 `epistemics` 实现,会导致:
1. M3 无法独立编译/单测(强依赖尚不存在的 M2);
2. 与他人并行开发的 M2 在 `epistemics/` 命名空间上**抢地盘**,合并必冲突 ——
   违背"可选择性合并"的要求。

## 决策

让 `memory` **只依赖 `schemas/` 与它自己定义的一个窄端口** `KnowledgeBackend`
(`memory/base.py`),而非任何具体 `epistemics` 实现:

```python
class KnowledgeBackend(Protocol):
    def active_knowledge(self) -> list[Knowledge]: ...   # 未盖章的知识(实时引用)
    def get(self, kid) -> Knowledge | None: ...          # 区分 tombstone 与"从未知道"
    def forget(self, kid, turn, reason) -> None: ...     # 盖章,不删除(与 EpistemicStore.forget 同签名)
    def memory_profile(self, holder_id) -> MemoryProfile: ...  # 分层记忆依据
```

- 端口刻意只暴露**记忆真正用到的那一小片**操作。
- `forget(kid, turn, reason)` 与开发文档 §4.2 的 `EpistemicStore.forget` **同签名**,
  便于 M2 直接满足。
- M3 自带一个内存参考实现 `InMemoryKnowledgeBackend`(`memory/inmemory.py`),
  用于独立演示与单测。它**不**占用 `epistemics/` 命名空间。

## 后果

- 好:M3 **完全自洽**,可在 M1/M2 落地前独立成型、独立单测(50 测试全绿),
  且改动局限在 `world_engine/memory/` + `tests/test_memory.py` + 文档,
  与他人并行的 M1/M2(`epistemics/`、`engine/loop.py`、`validator/`、`generation/`)
  **零文件重叠** → 真正可选择性合并。
- 好:符合依赖倒置 —— `memory` 依赖抽象端口而非具体存储,未来换 SQLite/KV 后端不影响。
- 取舍:M2 的 `EpistemicStore` 需满足或经薄适配层接上此端口。两者签名已尽量对齐
  (`forget` 同签名;`active_knowledge`/`memory_profile` 是 EpistemicStore 的自然扩展),
  适配成本低。集成步骤记录在 `docs/progress/M3.md` 的"与 M1/M2 的接线"一节。
- 取舍:遗忘候选的"宽限窗口"进度(`_candidates`)是 `MemoryConsolidator` 的**进程内
  状态**,未写回 `Knowledge` schema(避免与 M2 完整知识模型抢字段)。跨存档持久化
  留待持久化加固阶段;M3 范围内(进程内回合循环)足够。
