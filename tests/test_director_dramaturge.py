"""剧情推进:相遇节奏 / 登场资格 / 在场上限 / STALL 回避 / 张力。

对照开发文档 §6.2。决策核心是确定性的,因此可单测、可回归。
"""
from __future__ import annotations

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.director.dramaturge import Dramaturge, DramaturgeConfig, StoryThread
from world_engine.director.story_director import StagedTransaction
from world_engine.schemas.common import LifeStatus
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind

P = Persona(summary="测试人物")


def _canon(*chars: Character, locs: list[Location] | None = None) -> MemoryCanon:
    locs = locs or [Location(id="loc_sq", name="广场"), Location(id="loc_inn", name="客栈")]
    events: list[Event] = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=l.model_dump()) for l in locs
    ]
    events += [
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=c.model_dump()) for c in chars
    ]
    return MemoryCanon.from_events(events)


def _player(loc="loc_sq") -> Character:
    return Character(id="char_p", name="旅人", persona=P, location_id=loc, is_player=True)


def test_summons_offstage_npc_to_player_location() -> None:
    canon = _canon(_player(), Character(id="char_a", name="甲", persona=P, location_id="loc_inn"))
    dram = Dramaturge(DramaturgeConfig(encounter_interval=1))
    txn = StagedTransaction(1)
    onstage = dram.decide(canon, "char_p", 1, txn)
    assert onstage == ["char_a"]
    staged = txn.staged_events()
    assert len(staged) == 1
    assert staged[0].kind == EventKind.MOVE
    assert staged[0].actor_id == "char_a"
    assert staged[0].payload["to"] == "loc_sq"
    # 见证者应含玩家与到场者(为 M2 知识传播预埋)
    assert "char_p" in staged[0].witnesses and "char_a" in staged[0].witnesses


def test_encounter_interval_respected() -> None:
    canon = _canon(
        _player(),
        Character(id="char_a", name="甲", persona=P, location_id="loc_inn"),
        Character(id="char_b", name="乙", persona=P, location_id="loc_inn"),
    )
    dram = Dramaturge(DramaturgeConfig(encounter_interval=2, max_onstage=9))
    # turn1:安排一次相遇
    t1 = StagedTransaction(1)
    assert len(dram.decide(canon, "char_p", 1, t1)) == 1
    assert dram.story.last_encounter_turn == 1
    # turn2:间隔未到(2-1=1 < 2),不再安排;场上仍是 turn1 来的那位(但 canon 未真正落盘,
    # 这里直接看"没有新的 staging")
    t2 = StagedTransaction(2)
    dram.decide(canon, "char_p", 2, t2)
    assert t2.staged_events() == []  # 节奏未到,不安排新相遇
    # turn3:间隔到(3-1=2 >= 2),再安排
    t3 = StagedTransaction(3)
    dram.decide(canon, "char_p", 3, t3)
    assert len(t3.staged_events()) == 1


def test_dead_and_sealed_and_player_never_summoned() -> None:
    canon = _canon(
        _player(),
        Character(id="char_dead", name="亡者", persona=P, location_id="loc_inn", life=LifeStatus.DEAD),
        Character(id="char_secret", name="影", persona=P, location_id="loc_inn", sealed=True),
    )
    dram = Dramaturge(DramaturgeConfig(encounter_interval=1))
    txn = StagedTransaction(1)
    onstage = dram.decide(canon, "char_p", 1, txn)
    # 没有合格候选 → 不安排相遇,场上无 NPC
    assert onstage == []
    assert txn.staged_events() == []


def test_max_onstage_caps_summons() -> None:
    # 甲已在广场,乙在客栈;上限=1 → 已满,不再安排相遇。
    canon = _canon(
        _player(),
        Character(id="char_a", name="甲", persona=P, location_id="loc_sq"),
        Character(id="char_b", name="乙", persona=P, location_id="loc_inn"),
    )
    dram = Dramaturge(DramaturgeConfig(encounter_interval=1, max_onstage=1))
    txn = StagedTransaction(1)
    onstage = dram.decide(canon, "char_p", 1, txn)
    assert onstage == ["char_a"]  # 已在场的甲
    assert txn.staged_events() == []  # 场上已满,不召乙


def test_stalled_actor_avoided_this_turn() -> None:
    canon = _canon(
        _player(),
        Character(id="char_a", name="甲", persona=P, location_id="loc_inn"),
        Character(id="char_b", name="乙", persona=P, location_id="loc_inn"),
    )
    dram = Dramaturge(DramaturgeConfig(encounter_interval=1))
    dram.note_stall("char_a", 1)  # 甲本回合被核对卡住
    txn = StagedTransaction(1)
    onstage = dram.decide(canon, "char_p", 1, txn)
    assert onstage == ["char_b"]  # 回避甲,改召乙


def test_screen_time_fairness() -> None:
    # 雨露均沾:已出过场的优先级低于没出过场的。
    canon = _canon(
        _player(),
        Character(id="char_a", name="甲", persona=P, location_id="loc_inn"),
        Character(id="char_b", name="乙", persona=P, location_id="loc_inn"),
    )
    dram = Dramaturge(DramaturgeConfig(encounter_interval=1, max_onstage=9))
    dram.story.last_onstage["char_a"] = 5  # 甲最近出过场
    txn = StagedTransaction(6)
    onstage = dram.decide(canon, "char_p", 6, txn)
    # 乙没出过场(哨兵更早)→ 优先召乙
    assert "char_b" in onstage
    assert txn.staged_events()[0].actor_id == "char_b"


def test_tension_rises_on_lowest_thread() -> None:
    canon = _canon(_player())
    dram = Dramaturge(DramaturgeConfig(tension_step=0.3))
    dram.add_thread(StoryThread(id="t1", description="线一", tension=0.5))
    dram.add_thread(StoryThread(id="t2", description="线二", tension=0.0))
    txn = StagedTransaction(1)
    dram.decide(canon, "char_p", 1, txn)
    t2 = next(t for t in dram.story.threads if t.id == "t2")
    assert abs(t2.tension - 0.3) < 1e-9  # 张力最低的线被加张力
    t1 = next(t for t in dram.story.threads if t.id == "t1")
    assert abs(t1.tension - 0.5) < 1e-9  # 另一条不动


def test_hottest_thread_threshold() -> None:
    dram = Dramaturge(DramaturgeConfig(tension_threshold=0.8))
    dram.add_thread(StoryThread(id="t1", description="线一", tension=0.5))
    assert dram.hottest_thread() is None  # 未过阈值
    dram.add_thread(StoryThread(id="t2", description="线二", tension=0.9))
    assert dram.hottest_thread().id == "t2"  # 过阈值
    dram.resolve_thread("t2")
    assert dram.hottest_thread() is None  # 已结的不算
