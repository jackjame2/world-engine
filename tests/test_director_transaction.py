"""单写者事务:暂存排队 / 写-写冲突 FIFO 决议 / lock-step 落盘 / STALL 撤下。

对照开发文档 §6.1。
"""
from __future__ import annotations

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.director.base import Director, Transaction
from world_engine.director.story_director import (
    StagedTransaction,
    StoryDirector,
    resolve_writes,
    write_cell,
)
from world_engine.schemas.common import LifeStatus
from world_engine.schemas.entities import Character, Item, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.generation import ValidationResult, Violation

P = Persona(summary="测试人物")


def _world() -> tuple[MemoryCanon, list[Event]]:
    """玩家 + 甲乙两 NPC 同处广场;一把剑在甲手上。返回 (canon, spawn 事件)。"""
    sq = Location(id="loc_sq", name="广场")
    player = Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True)
    a = Character(id="char_a", name="甲", persona=P, location_id="loc_sq", inventory=["item_sword"])
    b = Character(id="char_b", name="乙", persona=P, location_id="loc_sq")
    sword = Item(id="item_sword", name="剑", holder_id="char_a")
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=sq.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=player.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=a.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=b.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_ITEM, payload=sword.model_dump()),
    ]
    return MemoryCanon.from_events(events), events


def _director(canon: MemoryCanon, events: list[Event]) -> StoryDirector:
    d = StoryDirector(canon=canon, player_id="char_p")
    d.ledger.append(events)  # 账本与 canon 同源(模拟真实装配:二者都由 spawn 事件起步)
    # 不让 dramaturge 在这些事务测试里乱入(广场已无场外 NPC,自然不会安排相遇)。
    return d


def test_protocol_conformance() -> None:
    canon, ev = _world()
    d = _director(canon, ev)
    txn = d.begin_turn(1)
    assert isinstance(d, Director)
    assert isinstance(txn, Transaction)


def test_stage_is_fifo() -> None:
    txn = StagedTransaction(1)
    e1 = Event(turn=1, kind=EventKind.SPEAK, actor_id="char_a")
    e2 = Event(turn=1, kind=EventKind.SPEAK, actor_id="char_b")
    txn.stage([e1])
    txn.stage([e2])
    assert [e.id for e in txn.staged_events()] == [e1.id, e2.id]


def test_speak_perceive_are_not_writes() -> None:
    assert write_cell(Event(turn=1, kind=EventKind.SPEAK, actor_id="char_a")) is None
    assert write_cell(Event(turn=1, kind=EventKind.PERCEIVE, actor_id="char_a")) is None


def test_double_move_same_actor_is_conflict() -> None:
    txn = StagedTransaction(1)
    txn.stage([Event(turn=1, kind=EventKind.MOVE, actor_id="char_a", payload={"to": "loc_x"})])
    txn.stage([Event(turn=1, kind=EventKind.MOVE, actor_id="char_a", payload={"to": "loc_y"})])
    conflicts = txn.conflicts()
    assert len(conflicts) == 1
    survivors, dropped = resolve_writes(txn.staged_events())
    assert len(survivors) == 1 and survivors[0].payload["to"] == "loc_x"  # FIFO 保留前者
    assert len(dropped) == 1


def test_two_actors_same_destination_not_conflict() -> None:
    # 不同主体的位置是不同的写入格 —— 两人都去广场,不冲突。
    txn = StagedTransaction(1)
    txn.stage([Event(turn=1, kind=EventKind.MOVE, actor_id="char_a", payload={"to": "loc_sq"})])
    txn.stage([Event(turn=1, kind=EventKind.MOVE, actor_id="char_b", payload={"to": "loc_sq"})])
    assert txn.conflicts() == []
    survivors, dropped = resolve_writes(txn.staged_events())
    assert len(survivors) == 2 and dropped == []


def test_double_give_same_item_is_conflict() -> None:
    txn = StagedTransaction(1)
    txn.stage([Event(turn=1, kind=EventKind.GIVE, actor_id="char_a",
                     payload={"item": "item_sword", "to": "char_b"})])
    txn.stage([Event(turn=1, kind=EventKind.GIVE, actor_id="char_a",
                     payload={"item": "item_sword", "to": "char_p"})])
    assert len(txn.conflicts()) == 1  # 同一物品不能同时给两个人(双花)
    survivors, dropped = resolve_writes(txn.staged_events())
    assert len(survivors) == 1 and survivors[0].payload["to"] == "char_b"  # FIFO 保留前者
    assert len(dropped) == 1


def test_double_kill_is_idempotent_not_conflict() -> None:
    txn = StagedTransaction(1)
    txn.stage([Event(turn=1, kind=EventKind.KILL, actor_id="char_a", payload={"target": "char_b"})])
    txn.stage([Event(turn=1, kind=EventKind.KILL, actor_id="char_p", payload={"target": "char_b"})])
    assert txn.conflicts() == []  # 两次杀同一人 = 同值,幂等
    survivors, dropped = resolve_writes(txn.staged_events())
    assert len(survivors) == 1 and len(dropped) == 1  # 但后写仍被去重丢弃


def test_commit_is_single_writer_lockstep() -> None:
    canon, ev = _world()
    d = _director(canon, ev)
    txn = d.begin_turn(1)
    txn.stage([Event(turn=1, kind=EventKind.MOVE, actor_id="char_a",
                     location_id="loc_sq", payload={"to": "loc_far"})])
    committed = d.commit(txn)
    assert len(committed) == 1
    # 落进了 canon
    assert canon.character("char_a").location_id == "loc_far"
    # 账本与 canon lock-step:回放 == 当前状态
    assert d.ledger.replay().characters == canon.snapshot().characters


def test_commit_drops_conflicting_and_logs() -> None:
    canon, ev = _world()
    d = _director(canon, ev)
    txn = d.begin_turn(1)
    txn.stage([Event(turn=1, kind=EventKind.MOVE, actor_id="char_a", payload={"to": "loc_first"})])
    txn.stage([Event(turn=1, kind=EventKind.MOVE, actor_id="char_a", payload={"to": "loc_second"})])
    committed = d.commit(txn)
    assert len(committed) == 1
    assert canon.character("char_a").location_id == "loc_first"  # FIFO 胜出
    assert any("写-写冲突" in line for line in d.dropped_log)
    # 核心安全性:即便有冲突丢弃,账本回放仍 == Canon,且被丢弃的写入根本没进账本。
    assert d.ledger.replay().characters == canon.snapshot().characters
    assert all(e.payload.get("to") != "loc_second" for e in d.ledger.all_events())


def test_handle_stall_removes_actor_staging() -> None:
    canon, ev = _world()
    d = _director(canon, ev)
    txn = d.begin_turn(1)
    txn.stage([Event(turn=1, kind=EventKind.MOVE, actor_id="char_a", payload={"to": "loc_a"})])
    txn.stage([Event(turn=1, kind=EventKind.MOVE, actor_id="char_b", payload={"to": "loc_b"})])
    result = ValidationResult(
        verdict="stall",
        violations=[Violation(rule="life_status", severity="hard", reason="死者行动")],
    )
    d.handle_stall("char_a", result)
    committed = d.commit(txn)
    # char_a 被撤下,只剩 char_b 落盘
    assert [e.actor_id for e in committed] == ["char_b"]
    assert canon.character("char_a").location_id == "loc_sq"  # 未动
    assert canon.character("char_b").location_id == "loc_b"
    # dramaturge 记下了这次 STALL
    assert d.dramaturge.story.stalled_actors.get("char_a") == 1
    # 被撤下的 char_a 一笔都没进账本;账本回放仍 == Canon。
    assert all(e.actor_id != "char_a" for e in d.ledger.all_events())
    assert d.ledger.replay().characters == canon.snapshot().characters


def test_empty_commit_is_noop() -> None:
    canon, ev = _world()
    d = _director(canon, ev)
    before = len(d.ledger)
    txn = d.begin_turn(1)
    assert d.commit(txn) == []
    assert len(d.ledger) == before  # 空回合没往账本追加任何东西


def test_kill_then_state_is_dead() -> None:
    canon, ev = _world()
    d = _director(canon, ev)
    txn = d.begin_turn(1)
    txn.stage([Event(turn=1, kind=EventKind.KILL, actor_id="char_a", payload={"target": "char_b"})])
    d.commit(txn)
    assert canon.character("char_b").life is LifeStatus.DEAD
