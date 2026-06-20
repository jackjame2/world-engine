"""单写者事务(最小版)—— 见开发文档 §6.1。"""
from __future__ import annotations

from world_engine.schemas.events import Event


class SimpleTransaction:
    """暂存本回合改动,串行落盘前的缓冲。M1 不做冲突检测(单 NPC)。"""

    def __init__(self, turn: int) -> None:
        self.turn = turn
        self._staged: list[Event] = []

    def stage(self, events: list[Event]) -> None:
        self._staged.extend(events)

    def conflicts(self) -> list[str]:
        return []  # M1:单 NPC,暂无冲突;M4 多 NPC 时实现

    @property
    def events(self) -> list[Event]:
        return list(self._staged)
