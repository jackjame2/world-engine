"""Knowledge / KnowledgeStatus —— 见开发文档 §4.1。

知识是**逐角色**的:同一条命题,A 知道、B 不知道、C 信了个假的。
false_belief 是一等公民:角色可以真心相信一件假事(被骗/误会)。

注:完整知识模型在 M2 才做扎实;此处先把数据结构定义完整,
M0 暂不产生 Knowledge 实例。
"""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from world_engine.schemas.common import new_id
from world_engine.schemas.facts import Proposition


class KnowledgeStatus(str, Enum):
    KNOWN = "known"
    FORGOTTEN = "forgotten"  # 盖章遗忘(tombstone),不是删除
    FALSE = "false_belief"  # 持有一条与 Canon 矛盾的命题(被骗/误解)


class Knowledge(BaseModel):
    id: str = Field(default_factory=lambda: new_id("kno"))
    holder_id: str  # 哪个角色知道
    proposition: Proposition  # 知道的内容(引用事实/事件)
    confidence: float = 1.0
    status: KnowledgeStatus = KnowledgeStatus.KNOWN
    source_event_id: str | None = None
    acquired_turn: int
    last_accessed_turn: int
    salience: float = 0.5  # 重要性,可变(开发文档 §5)
    forgotten_turn: int | None = None  # tombstone:何时忘的
    forget_reason: str | None = None  # tombstone:为何忘
