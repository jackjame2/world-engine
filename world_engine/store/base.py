"""Ledger 协议 —— 见开发文档 §10.2。"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from world_engine.schemas.events import Event
from world_engine.schemas.world import WorldState


@runtime_checkable
class Ledger(Protocol):
    def append(self, events: list[Event]) -> None: ...

    def replay(self, upto_turn: int | None = None) -> WorldState: ...

    def events_touching(self, entity_id: str) -> list[Event]:
        """供回溯重评(开发文档 §5.3):取出所有涉及某实体的事件。"""
        ...

    def all_events(self) -> list[Event]:
        """读出整条账本(只读副本)。"""
        ...
