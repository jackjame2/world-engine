"""导演(最小实现)—— 见开发文档 §6.1。

一切写入只经 `commit → canon.apply`,单写者,杜绝并发踩踏。
M1 的 activate = 与玩家同场、在世、非 sealed 的 NPC;剧情推进/秘密留待 M4。
"""
from __future__ import annotations

from world_engine.director.transaction import SimpleTransaction
from world_engine.schemas.common import LifeStatus
from world_engine.schemas.events import Event


class SimpleDirector:
    def __init__(self, canon, player_id: str) -> None:
        self._canon = canon
        self._player_id = player_id

    def begin_turn(self, turn: int) -> SimpleTransaction:
        return SimpleTransaction(turn)

    def activate(self, txn: SimpleTransaction) -> list[str]:
        """本回合登场:与玩家同场、在世、非 sealed 的 NPC(M1 无随机相遇/剧情推进)。"""
        snap = self._canon.snapshot()
        player = snap.characters.get(self._player_id)
        if player is None:
            return []
        here = player.location_id
        return [
            cid
            for cid, c in snap.characters.items()
            if cid != self._player_id
            and not c.sealed
            and c.life is LifeStatus.ALIVE
            and c.location_id == here
        ]

    def commit(self, txn: SimpleTransaction) -> list[Event]:
        """★ 唯一写入口:串行落盘。"""
        events = txn.events
        if events:
            self._canon.apply(events)
        return events

    def handle_stall(self, actor_id: str, result) -> None:
        # M1:核对卡住 → 该 NPC 本回合沉默(fail-closed,绝不凑合提交)。
        # M4 由导演换一条路子。
        return None

    def reveal(self, secret_id: str) -> list[Event]:
        return []  # M4:择机揭示 sealed 秘密
