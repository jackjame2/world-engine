"""M2 知识传播:见证 → 对象精确的知识;见证真相自动盖掉相矛盾的旧误信。"""
import pytest

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.knowledge import KnowledgeStatus

LOC_A, LOC_B, LOC_C = "loc_a", "loc_b", "loc_c"
PLAYER, NPC, VICTIM, MOVER = "char_player", "char_npc", "char_victim", "char_mover"


def _ch(cid, loc):
    return Character(id=cid, name=cid, persona=Persona(summary="x"), location_id=loc)


@pytest.fixture
def epi():
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_A, name="甲").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_B, name="乙").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(PLAYER, LOC_A).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(NPC, LOC_A).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(VICTIM, LOC_A).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(MOVER, LOC_B).model_dump()),
    ]
    return InMemoryEpistemics(MemoryCanon.from_events(events))


def test_witnesses_gain_exact_belief(epi):
    kill = Event(turn=1, kind=EventKind.KILL, payload={"target": VICTIM}, witnesses=[PLAYER, NPC])
    new = epi.propagate([kill])
    assert len(new) == 2  # 两个见证者各得一条
    dead = Proposition.make(VICTIM, "status", "dead")
    assert epi.believes(PLAYER, dead) is True
    assert epi.believes(NPC, dead) is True
    assert epi.knows(PLAYER, dead) is True


def test_no_witness_no_knowledge(epi):
    kill = Event(turn=1, kind=EventKind.KILL, payload={"target": VICTIM}, witnesses=[])
    assert epi.propagate([kill]) == []


def test_propagation_supersedes_prior_false_belief(epi):
    # 玩家先被误导:以为远处的 MOVER 在甲地
    false_k = epi.deceive(PLAYER, Proposition.make(MOVER, "location", LOC_A), turn=1)
    # 后来当场见证 MOVER 移动到丙地 → 旧误信应被自动盖掉
    move = Event(turn=2, kind=EventKind.MOVE, actor_id=MOVER, payload={"to": LOC_C}, witnesses=[PLAYER])
    epi.propagate([move])
    assert epi.believes(PLAYER, Proposition.make(MOVER, "location", LOC_C)) is True
    assert epi.believes(PLAYER, Proposition.make(MOVER, "location", LOC_A)) is False
    assert epi.false_beliefs(PLAYER) == []
    assert false_k.status == KnowledgeStatus.FORGOTTEN


def test_give_propagates_holding(epi):
    give = Event(turn=1, kind=EventKind.GIVE, actor_id=NPC,
                 payload={"item": "item_x", "to": VICTIM}, witnesses=[PLAYER])
    epi.propagate([give])
    assert epi.believes(PLAYER, Proposition.make(VICTIM, "holds", "item_x")) is True
