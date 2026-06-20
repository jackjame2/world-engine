"""记忆子系统的协议 —— 见开发文档 §5.5。

`memory` 依赖 `epistemics`(知识层),但**不**绑定具体实现:它只要求知识层
满足这里的窄接口 `KnowledgeBackend`(记忆/遗忘真正用到的那一小片)。
M2 的 `EpistemicStore` 实现该端口(或经薄适配层接上)即可,从而 M3
可以在 M1/M2 落地之前独立成型、独立单测(这正是"可选择性合并"的前提)。
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from world_engine.schemas.entities import MemoryProfile
from world_engine.schemas.events import Event
from world_engine.schemas.knowledge import Knowledge


@runtime_checkable
class KnowledgeBackend(Protocol):
    """memory 面向知识层的窄端口 —— 只暴露记忆/遗忘真正需要的操作。

    设计取舍见 docs/adr/0006;M2 的 `EpistemicStore` 将满足/适配此端口。
    """

    def active_knowledge(self) -> list[Knowledge]:
        """所有"未盖章"的知识(status != FORGOTTEN),含 false_belief。

        返回**实时引用**:记忆按开发文档 §5.2 的惯例就地改写 `salience` 等字段
        (条目即对象),顺序须稳定以保证确定性。
        """
        ...

    def get(self, kid: str) -> Knowledge | None:
        """按 id 取知识;不存在返回 None —— 区别于"被盖章遗忘"(开发文档 §5.2 的 A/B 两态)。"""
        ...

    def forget(self, kid: str, turn: int, reason: str) -> None:
        """盖章遗忘(tombstone):标记 FORGOTTEN + 记录时间/原因,**不删除**条目。

        与 `EpistemicStore.forget` 同签名(开发文档 §4.2 / §5.2)。
        """
        ...

    def memory_profile(self, holder_id: str) -> MemoryProfile:
        """某角色的记忆参数(主角/龙套分层的依据,开发文档 §5.4)。"""
        ...


@runtime_checkable
class MemoryManager(Protocol):
    """记忆与遗忘的回合间后台任务 —— 见开发文档 §5.5 / §8.4。

    三个钩子由 `engine` 在回合之间调用,**不阻塞玩家**:
    `on_commit` 紧随提交+知识传播之后,`reevaluate`/`consolidate` 在回合收尾时跑。
    """

    def on_commit(self, events: list[Event]) -> None:
        """新知识初始打分(由事件类型 + 角色 MemoryProfile 决定,开发文档 §5.1)。"""
        ...

    def consolidate(self, turn: int) -> None:
        """衰减 salience → 产生遗忘候选 → 到期盖章(延迟遗忘,开发文档 §5.3)。"""
        ...

    def reevaluate(self, turn: int, touched: list[str]) -> None:
        """回溯重评:后续剧情触及的旧实体 → 回灌 salience,救回被低估的旧知识(开发文档 §5.3)。"""
        ...
