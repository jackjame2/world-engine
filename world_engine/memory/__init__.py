"""记忆与遗忘子系统(支柱二)—— 见开发文档 §5。

角色要像人:重要角色记得住重要事,龙套忘掉鸡毛蒜皮。但**遗忘不是删除**
(tombstone,§5.2),而且**重要不重要不是当时定死的**(回溯重评,§5.3)。

本子系统完全自洽:只依赖 `schemas/` 与本包定义的窄端口 `KnowledgeBackend`,
**不**绑定 M2 的具体 `epistemics` 实现 —— 因此可在 M1/M2 落地之前独立成型、
独立单测(决策见 docs/adr/0005)。
"""
from world_engine.memory.base import KnowledgeBackend, MemoryManager
from world_engine.memory.consolidation import MemoryConsolidator
from world_engine.memory.inmemory import InMemoryKnowledgeBackend
from world_engine.memory.policy import MemoryPolicy, clamp01

__all__ = [
    "KnowledgeBackend",
    "MemoryManager",
    "MemoryConsolidator",
    "InMemoryKnowledgeBackend",
    "MemoryPolicy",
    "clamp01",
]
