"""Canon 协议 —— 见开发文档 §3.5。"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from world_engine.schemas.common import TruthValue
from world_engine.schemas.entities import Character
from world_engine.schemas.events import Event
from world_engine.schemas.facts import Proposition
from world_engine.schemas.world import WorldState


@runtime_checkable
class Canon(Protocol):
    """事实权威。读多写一:查询自由,写入唯一(经导演事务)。"""

    def character(self, cid: str) -> Character: ...

    def query(self, prop: Proposition) -> TruthValue:
        """真 / 假 / 未知 —— 三值。"未知"绝不等同"为假"。"""
        ...

    def apply(self, events: list[Event]) -> None:
        """**唯一**写入口,且只允许导演的事务调用(开发文档 §6.1)。"""
        ...

    def snapshot(self) -> WorldState:
        """当前状态(含 sealed)。返回独立拷贝,外部改动不污染权威。"""
        ...
