"""Event:账本原子,append-only —— 见开发文档 §3.3。"""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from world_engine.schemas.common import new_id


class EventKind(str, Enum):
    """事件类型。

    `spawn_*` 让"世界的初始构造"也成为账本上的事件,从而
    `WorldState` 可以**纯粹**地由账本回放重建(开发文档 §3.1 / §10.2)。
    """

    SPAWN_LOCATION = "spawn_location"
    SPAWN_CHARACTER = "spawn_character"
    SPAWN_ITEM = "spawn_item"
    # 导演/作者:把已登场的角色或地点从世界中移除(沙盒编辑;账本回放一致)。
    # append-only:移除也是一条事件,replay 时折叠掉对应实体,世界仍可纯由账本重建。
    DESPAWN_CHARACTER = "despawn_character"
    DESPAWN_LOCATION = "despawn_location"
    MOVE = "move"
    SPEAK = "speak"
    GIVE = "give"
    KILL = "kill"
    PERCEIVE = "perceive"
    # M4 导演:把一条命题作为事实写进 Canon(可 sealed)。见开发文档 §6.3。
    ASSERT_FACT = "assert_fact"
    # M4 导演:把一条 sealed 事实揭示成公开事实(reveal)。见开发文档 §6.3。
    REVEAL_FACT = "reveal_fact"


class Event(BaseModel):
    """账本原子:发生过的一件事。append-only —— 只追加,不修改、不删除。"""

    id: str = Field(default_factory=lambda: new_id("evt"))
    turn: int
    kind: str  # 取 EventKind 之一,但保留 str 以便扩展自定义事件
    actor_id: str | None = None
    participants: list[str] = Field(default_factory=list)
    location_id: str | None = None
    payload: dict = Field(default_factory=dict)  # kind 相关数据
    witnesses: list[str] = Field(default_factory=list)  # 谁"感知到"了 —— 驱动知识传播
    sealed: bool = False
