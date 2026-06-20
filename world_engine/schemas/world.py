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
from world_engine.schemas.facts import Fact


class WorldState(BaseModel):
    """账本回放出来的"此刻世界长什么样"。

    持有全量真相(含 sealed)。投影给具体角色的过滤是 epistemics 的事。
    """

    turn: int = 0
    characters: dict[str, Character] = Field(default_factory=dict)
    locations: dict[str, Location] = Field(default_factory=dict)
    items: dict[str, Item] = Field(default_factory=dict)
    # M4 导演:Canon 的事实表(含 sealed 分区)。sealed 事实只供导演读,
    # 永不投影给被玩角色(过滤由 epistemics 负责;见开发文档 §6.3)。
    facts: dict[str, Fact] = Field(default_factory=dict)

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

        elif kind == EventKind.DESPAWN_CHARACTER:
            # 移出一名角色(沙盒编辑)。其手上的物品落回它最后所在地(holder 置空),
            # 避免物品悬挂在不存在的持有者上;account-only,replay 一致。
            target_id = event.payload.get("target") or event.actor_id
            gone = self.characters.pop(target_id, None)
            if gone is not None:
                for it in self.items.values():
                    if it.holder_id == target_id:
                        it.holder_id = None
                        it.location_id = gone.location_id

        elif kind == EventKind.DESPAWN_LOCATION:
            # 移除一处地点(沙盒编辑)。同时摘掉其它地点对它的连边,
            # 并把仍留在该地的角色/物品的 location 置空(成为"无处")。
            target_id = event.payload.get("target")
            if self.locations.pop(target_id, None) is not None:
                for loc in self.locations.values():
                    if target_id in loc.connections:
                        loc.connections = [c for c in loc.connections if c != target_id]
                for ch in self.characters.values():
                    if ch.location_id == target_id:
                        ch.location_id = None
                for it in self.items.values():
                    if it.location_id == target_id:
                        it.location_id = None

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
            giver = self.characters.get(event.actor_id)
            # 仅当"给出者确实持有该物品"、"接收者存在且非 sealed"、且"两人同处一地"时才转移。
            # 权威以 item.holder_id 为准(开发文档 §3.4「不能给出自己没有的东西」)。
            # 拒绝转给 sealed 接收者:否则物品流向会泄露隐藏实体的存在(评审 Law3 缝隙)。
            # 同地约束(纵深防御):没挨着的人递不到东西 —— 杜绝跨场景"物品瞬移"
            # (多场景世界暴露的 reach 缝隙;命令层亦有拦截,这里再兜一道)。
            # 无效 GIVE(非持有者 / 接收者缺席或 sealed / 不同地)保持原状 —— reducer 不臆造结果。
            if (
                it is not None
                and receiver is not None
                and not receiver.sealed
                and it.holder_id == event.actor_id
                and giver is not None
                and giver.location_id is not None
                and receiver.location_id == giver.location_id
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

        elif kind == EventKind.ASSERT_FACT:
            # 导演把一条命题写进 Canon(§6.3 秘密懒生成)。fact.sealed 决定是否入秘密分区。
            payload_fact = event.payload.get("fact")
            if payload_fact is not None:
                fact = Fact.model_validate(payload_fact)
                # 账本权威:事件的 sealed 标志与事实自身保持一致(以 fact 为准,event 跟随)。
                # 可回溯(§10.2):每条事实都钉回它的来源事件;event.id 在账本里固定,回放稳定。
                if fact.source_event_id is None:
                    fact.source_event_id = event.id
                self.facts[fact.id] = fact

        elif kind == EventKind.REVEAL_FACT:
            # 把一条 sealed 事实揭示成公开事实;条目仍在,只是揭去封印(§6.3)。
            fid = event.payload.get("fact_id")
            fact = self.facts.get(fid)
            if fact is not None:
                fact.sealed = False
                if fact.source_event_id is None:
                    fact.source_event_id = event.id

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
