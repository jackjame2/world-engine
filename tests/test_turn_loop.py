"""回合编排 run_turn:玩家意图硬核对、NPC 生成、fail-closed STALL、防泄密(开发文档 §8)。

全程离线(StubProvider / 假 provider),绝不联网。
"""
import pytest

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.cli.play import COIN, PLAYER, SMITH, SMITHY, TRAITOR, build_playable_events
from world_engine.director.director import SimpleDirector
from world_engine.engine.clock import Clock
from world_engine.engine.loop import Engine
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.llm.stub import StubProvider
from world_engine.schemas.common import TruthValue
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition


def _engine(provider=None):
    canon = MemoryCanon.from_events(build_playable_events())
    epi = InMemoryEpistemics(canon)
    director = SimpleDirector(canon, PLAYER)
    return Engine(canon, epi, director, provider or StubProvider(), Clock(), PLAYER)


# ---- 玩家意图:硬核对 ------------------------------------------------------

def test_valid_move_is_committed():
    eng = _engine()
    ev = Event(turn=0, kind=EventKind.MOVE, actor_id=PLAYER, payload={"to": SMITHY})
    res = eng.run_turn([ev], None)
    assert res.accepted is True
    assert len(res.committed) == 1
    assert "铁铺" in res.render  # 玩家已在铁铺
    assert eng.canon.query(Proposition.make(PLAYER, "location", SMITHY)) == TruthValue.TRUE


def test_move_to_nonexistent_is_rejected():
    eng = _engine()
    ev = Event(turn=0, kind=EventKind.MOVE, actor_id=PLAYER, payload={"to": "loc_void"})
    res = eng.run_turn([ev], None)
    assert res.accepted is False
    assert any(v.rule == "location" for v in res.violations)
    # 被拒 → 未落盘:玩家仍在村口
    assert eng.canon.query(Proposition.make(PLAYER, "location", "loc_square")) == TruthValue.TRUE


def test_give_held_item_transfers():
    eng = _engine()
    ev = Event(turn=0, kind=EventKind.GIVE, actor_id=PLAYER, payload={"item": COIN, "to": SMITH})
    res = eng.run_turn([ev], None)
    assert res.accepted is True
    assert eng.canon.query(Proposition.make(SMITH, "holds", COIN)) == TruthValue.TRUE
    assert eng.canon.query(Proposition.make(PLAYER, "holds", COIN)) == TruthValue.FALSE


def test_give_unheld_item_is_rejected():
    eng = _engine()
    # 玩家不持有 item_ghost → 持有规则拦下
    ev = Event(turn=0, kind=EventKind.GIVE, actor_id=PLAYER, payload={"item": "item_ghost", "to": SMITH})
    res = eng.run_turn([ev], None)
    assert res.accepted is False
    assert any(v.rule == "possession" for v in res.violations)


# ---- NPC 生成 + 防泄密 -----------------------------------------------------

def test_say_gets_npc_response_and_advances_clock():
    eng = _engine()
    assert eng.clock.turn == 0
    res = eng.run_turn([], "你好,老吴。")
    assert res.accepted is True
    assert eng.clock.turn == 1
    names = {n for n, _ in res.npc_lines}
    assert "铁匠老吴" in names  # 同场 NPC 回应(Stub 文本)


def test_sealed_traitor_never_appears():
    eng = _engine()
    res = eng.run_turn([], "这里还有谁?")
    blob = res.render + " ".join(t for _, t in res.npc_lines)
    assert "背叛者" not in blob and TRAITOR not in blob  # sealed 永不现身


# ---- fail-closed:核对卡死 → NPC 沉默(不凑合提交)------------------------

class _LeakProvider:
    """一个"嘴不严"的桩:抽取时总吐出一条越界命题,逼核对反复拒绝。"""

    def narrate(self, prompt): return "(试图说出不该说的事)"

    def extract(self, text, schema):
        # 谈论 sealed 暗桩的位置 —— 必然越界
        return [{"subject": TRAITOR, "predicate": "location", "object": "loc_square"}]

    def judge(self, q, g): return True


def test_npc_stalls_when_validation_cannot_pass():
    eng = _engine(_LeakProvider())
    res = eng.run_turn([], "说点什么")
    # 反复重写仍越界 → STALL → 该 NPC 本回合沉默(无台词),但回合仍正常推进
    assert res.accepted is True
    assert res.npc_lines == []
