"""Director / Transaction 协议 —— 见开发文档 §6.1。

单写者(single-writer):一切写入只经 ``Director.commit → Canon.apply`` 串行落盘,
杜绝多 NPC 并发踩踏。即便只有一个 NPC 也走这条路 —— 这样加多 NPC 时不用改架构。
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from world_engine.schemas.events import Event
from world_engine.schemas.generation import ValidationResult


@runtime_checkable
class Transaction(Protocol):
    """一次回合的写入暂存区。多个写者(玩家 + 各 NPC)把意图 stage 进来,
    由导演在 commit 时统一串行落盘。"""

    def stage(self, events: list[Event]) -> None:
        """暂存一批事件(尚未落盘)。按 stage 顺序排队(FIFO)。"""
        ...

    def conflicts(self) -> list[str]:
        """暂存事件之间的写-写冲突检测,返回人类可读的冲突描述列表。"""
        ...


@runtime_checkable
class Director(Protocol):
    """玩家看不见的编排者:事务 / 推进 / 秘密。"""

    def begin_turn(self, turn: int) -> Transaction:
        """开一个新回合的事务。"""
        ...

    def activate(self, txn: Transaction) -> list[str]:
        """本回合谁登场(剧情推进)。可能向 ``txn`` 暂存"把 NPC 带上场"的事件,
        返回本回合在场的角色 id 列表。"""
        ...

    def commit(self, txn: Transaction) -> list[Event]:
        """★ 串行落盘(唯一写入口)。冲突按 fail-closed 决议,返回真正落盘的事件。"""
        ...

    def handle_stall(self, actor_id: str, result: ValidationResult) -> None:
        """核对卡住(STALL)时换路子:撤下该角色的暂存,记录以便导演改安排。"""
        ...

    def reveal(self, secret_id: str) -> list[Event]:
        """择机把一条 sealed 秘密揭示成正常事件(从此走标准认知传播)。"""
        ...
