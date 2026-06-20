"""脊柱:视角投影 + 认知边界成员判定 + 传播(开发文档 §4)。"""
import pytest

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.schemas.common import LifeStatus
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition

LOC_A, LOC_B = "loc_a", "loc_b"
PLAYER, NPC, FAR, SECRET = "char_player", "char_npc", "char_far", "char_secret"


def _ch(cid, loc, *, player=False, sealed=False):
    return Character(
        id=cid, name=cid, persona=Persona(summary="x"), location_id=loc,
        is_player=player, sealed=sealed,
    )


@pytest.fixture
def epi():
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_A, name="甲").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_B, name="乙").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(PLAYER, LOC_A, player=True).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(NPC, LOC_A).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(FAR, LOC_B).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(SECRET, LOC_A, sealed=True).model_dump()),
    ]
    return InMemoryEpistemics(MemoryCanon.from_events(events))


# ---- 投影:可见性 + sealed 过滤 -------------------------------------------

def test_projection_only_sees_co_located_non_sealed(epi):
    view = epi.project(PLAYER)
    others = {c.id for c in view.visible_others}
    assert NPC in others          # 同场可见
    assert FAR not in others      # 异地不可见
    assert SECRET not in others   # sealed 永不投影


def test_projection_known_facts_exclude_sealed(epi):
    view = epi.project(PLAYER)
    subjects = {p.subject for p in view.known_facts}
    assert PLAYER in subjects and NPC in subjects
    assert SECRET not in subjects  # sealed 主体的命题不出现
    assert FAR not in subjects


def test_render_runs(epi):
    # WorldView.render 占位渲染应可跑通
    assert "char_player" in epi.project(PLAYER).render()


# ---- knows:集合成员判定 ---------------------------------------------------

def test_knows_self_and_colocated(epi):
    assert epi.knows(PLAYER, Proposition.make(PLAYER, "location", LOC_A)) is True
    assert epi.knows(PLAYER, Proposition.make(NPC, "location", LOC_A)) is True
    assert epi.knows(PLAYER, Proposition.make(NPC, "status", "alive")) is True


def test_knows_false_for_far_and_sealed(epi):
    assert epi.knows(PLAYER, Proposition.make(FAR, "location", LOC_B)) is False
    assert epi.knows(PLAYER, Proposition.make(SECRET, "status", "alive")) is False


def test_knows_unknown_holder_false(epi):
    assert epi.knows("char_ghost", Proposition.make(PLAYER, "location", LOC_A)) is False


# ---- 传播 + 遗忘 ----------------------------------------------------------

def test_propagate_gives_witness_knowledge(epi):
    # 一桩在远处发生、但被玩家见证的死亡 → 玩家从此知道
    far_dead = Event(turn=1, kind=EventKind.KILL, payload={"target": FAR}, witnesses=[PLAYER])
    new = epi.propagate([far_dead])
    assert len(new) == 1
    assert epi.knows(PLAYER, Proposition.make(FAR, "status", "dead")) is True


def test_forget_removes_explicit_knowledge(epi):
    k = epi.propagate([Event(turn=1, kind=EventKind.KILL, payload={"target": FAR}, witnesses=[PLAYER])])[0]
    assert epi.knows(PLAYER, Proposition.make(FAR, "status", "dead")) is True
    epi.forget(k.id, turn=2, reason="test")
    # 显式知识被盖章移除;FAR 仍在异地,不可感知 → 现在不再 knows
    assert epi.knows(PLAYER, Proposition.make(FAR, "status", "dead")) is False
