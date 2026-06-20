"""InMemoryKnowledgeBackend —— `KnowledgeBackend` 端口的内存参考实现。

它**不**占用 `epistemics` 命名空间:生产环境由 M2 的 `EpistemicStore` 适配此端口
(决策见 docs/adr/0006)。这里只实现 memory 真正用到的那一小片操作,用于 M3 的
独立演示与单测。`dict` 的插入序在 CPython 3.7+ 是稳定的,满足端口"顺序确定"的要求。
"""
from __future__ import annotations

from world_engine.schemas.entities import MemoryProfile
from world_engine.schemas.facts import Proposition
from world_engine.schemas.knowledge import Knowledge, KnowledgeStatus


class InMemoryKnowledgeBackend:
    """知识层端口的最小内存实现。条目即对象,记忆就地改写其 salience 等字段。"""

    def __init__(self) -> None:
        self._store: dict[str, Knowledge] = {}
        self._profiles: dict[str, MemoryProfile] = {}

    # ------------------------------------------------------------------ 装配辅助(非端口)
    def register_profile(self, holder_id: str, profile: MemoryProfile) -> None:
        """登记某角色的记忆参数(主角/龙套分层)。未登记者取 MemoryProfile 默认。"""
        self._profiles[holder_id] = profile

    def add(self, knowledge: Knowledge) -> Knowledge:
        """加入一条知识条目,返回该对象(实时引用)。"""
        self._store[knowledge.id] = knowledge
        return knowledge

    def add_knowledge(
        self,
        holder_id: str,
        proposition: Proposition,
        *,
        acquired_turn: int,
        source_event_id: str | None = None,
        salience: float = 0.5,
        status: KnowledgeStatus = KnowledgeStatus.KNOWN,
    ) -> Knowledge:
        """便捷构造并加入一条知识(供演示/测试)。"""
        k = Knowledge(
            holder_id=holder_id,
            proposition=proposition,
            source_event_id=source_event_id,
            acquired_turn=acquired_turn,
            last_accessed_turn=acquired_turn,
            salience=salience,
            status=status,
        )
        return self.add(k)

    def all_knowledge(self) -> list[Knowledge]:
        """所有条目(含被盖章遗忘的)—— 供检视/测试区分 tombstone 与"从未知道"。"""
        return list(self._store.values())

    # ------------------------------------------------------------------ KnowledgeBackend 端口
    def active_knowledge(self) -> list[Knowledge]:
        return [k for k in self._store.values() if k.status is not KnowledgeStatus.FORGOTTEN]

    def get(self, kid: str) -> Knowledge | None:
        return self._store.get(kid)

    def forget(self, kid: str, turn: int, reason: str) -> None:
        k = self._store.get(kid)
        if k is None:
            return
        # 盖章,不删除:条目仍在,只是被盖了"忘了"的章(开发文档 §5.2)
        k.status = KnowledgeStatus.FORGOTTEN
        k.forgotten_turn = turn
        k.forget_reason = reason

    def memory_profile(self, holder_id: str) -> MemoryProfile:
        return self._profiles.get(holder_id, MemoryProfile())
