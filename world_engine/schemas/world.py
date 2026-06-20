"""WorldState + 纯粹的账本折叠逻辑 —— 见开发文档 §3.1 / §10。

为什么折叠逻辑放在 schemas(叶子层)?
  Canon 需要它做增量维护;Store.replay 需要它从账本重建。
  若放进 canon,则 store→canon 会**反向依赖**,破坏 §2.3 的有向无环。
  折叠逻辑只依赖 schemas 自身的数据模型,放在这里既纯粹又不违反分层。
  (决策见 docs/adr/0004。)

核心不变量:对同一串事件,
  ``WorldState.replay(events)`` 必须等价于
  逐个 ``state.apply_event(e)``。
这正是 M0 冒烟测试要钉死的东西。
"""
from __future__ import annotations

import copy

from pydantic import BaseModel, Field

from world_engine.schemas.common import LifeStatus
from world_engine.schemas.entities import Character, Item, Location
from world_engine.schemas.events import Event, EventKind


class WorldState(BaseModel):
    """账本回放出来的"此刻世界长什么样"。

    持有全量真相(含 sealed)。投影给具体角色的过滤是 epistemics 的事。
    """

    turn: int = 0
    characters: dict[str, Character] = Field(default_factory=dict)
    locations: dict[str, Location] = Field(default_factory=dict)
    items: dict[str, Item] = Field(default_factory=dict)

    # ---- 折叠:把事件应用到状态上 ------------------------------------------

    def apply_event(self, event: Event) -> None:
        """把单个事件**就地**应用到当前状态。未知 kind 安全地忽略状态变更。"""
        self.turn = max(self.turn, event.turn)
        kind = event.kind

        if kind == EventKind.SPAWN_LOCATION:
            loc = Location.model_validate(event.payload)
            self.locations[loc.id] = loc

        elif kind == EventKind.SPAWN_CHARACTER:
            ch = Character.model_validate(event.payload)
            self.characters[ch.id] = ch

        elif kind == EventKind.SPAWN_ITEM:
            it = Item.model_validate(event.payload)
            self.items[it.id] = it
            # 若物品初始就在某角色手上,补全其 inventory
            if it.holder_id and it.holder_id in self.characters:
                inv = self.characters[it.holder_id].inventory
                if it.id not in inv:
                    inv.append(it.id)

        elif kind == EventKind.MOVE:
            ch = self.characters.get(event.actor_id)
            to = event.payload.get("to")
            if ch is not None and to is not None:
                ch.location_id = to

        elif kind == EventKind.GIVE:
            item_id = event.payload.get("item")
            to = event.payload.get("to")
            it = self.items.get(item_id)
            receiver = self.characters.get(to)
            # 仅当"给出者确实持有该物品"且"接收者存在且非 sealed"时才转移。
            # 权威以 item.holder_id 为准(开发文档 §3.4「不能给出自己没有的东西」)。
            # 拒绝转给 sealed 接收者:否则物品流向会泄露隐藏实体的存在(评审 Law3 缝隙)。
            # 无效 GIVE(非持有者 / 接收者不存在或 sealed)保持原状 —— reducer 不臆造结果。
            if (
                it is not None
                and receiver is not None
                and not receiver.sealed
                and it.holder_id == event.actor_id
            ):
                prior = self.characters.get(it.holder_id)  # 真正的前持有者
                if prior is not None and item_id in prior.inventory:
                    prior.inventory.remove(item_id)
                if item_id not in receiver.inventory:
                    receiver.inventory.append(item_id)
                it.holder_id = receiver.id
                it.location_id = None

        elif kind == EventKind.KILL:
            target_id = event.payload.get("target")
            target = self.characters.get(target_id)
            if target is not None:
                target.life = LifeStatus.DEAD

        # SPEAK / PERCEIVE:不改变物理状态(只驱动知识传播,属 epistemics)
        # 未知 kind:保守地不动状态。

    # ---- 回放:从账本重建状态 ---------------------------------------------

    @classmethod
    def replay(cls, events: list[Event], upto_turn: int | None = None) -> "WorldState":
        """从一串事件从零重建 WorldState。``upto_turn`` 用于回到过去某回合。"""
        state = cls()
        for e in events:
            if upto_turn is not None and e.turn > upto_turn:
                continue
            state.apply_event(e)
        return state

    def copy_deep(self) -> "WorldState":
        """返回一份独立深拷贝(快照用,避免外部改动污染权威状态)。"""
        return copy.deepcopy(self)
