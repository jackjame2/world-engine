"""M2 信念图谱:knows(对象无关) vs believes(对象精确) + false_belief + 信念修正。"""
import pytest

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.knowledge import KnowledgeStatus

LOC_A, LOC_B = "loc_a", "loc_b"
PLAYER, NPC, FAR, SECRET = "char_player", "char_npc", "char_far", "char_secret"


def _ch(cid, loc, *, sealed=False):
    return Character(id=cid, name=cid, persona=Persona(summary="x"), location_id=loc, sealed=sealed)


@pytest.fixture
def epi():
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_A, name="甲").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_B, name="乙").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(PLAYER, LOC_A).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(NPC, LOC_A).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(FAR, LOC_B).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(SECRET, LOC_A, sealed=True).model_dump()),
    ]
    return InMemoryEpistemics(MemoryCanon.from_events(events))


# ---- knows(M1 语义)保持对象无关 ----------------------------------------

def test_knows_is_object_agnostic(epi):
    # 同场 NPC,knows 只看"够不够得着"(主体+谓词),不看 object
    assert epi.knows(PLAYER, Proposition.make(NPC, "location", LOC_A)) is True
    assert epi.knows(PLAYER, Proposition.make(NPC, "location", LOC_B)) is True  # object 被忽略


# ---- believes(M2)对象精确 ----------------------------------------------

def test_believes_perceptible_is_object_exact(epi):
    assert epi.believes(PLAYER, Proposition.make(NPC, "location", LOC_A)) is True
    assert epi.believes(PLAYER, Proposition.make(NPC, "location", LOC_B)) is False  # 对象不符
    assert epi.believes(PLAYER, Proposition.make(NPC, "status", "alive")) is True
    assert epi.believes(PLAYER, Proposition.make(NPC, "status", "dead")) is False


def test_believes_self(epi):
    assert epi.believes(PLAYER, Proposition.make(PLAYER, "location", LOC_A)) is True


def test_believes_far_is_false(epi):
    assert epi.believes(PLAYER, Proposition.make(FAR, "location", LOC_B)) is False


def test_unknown_holder_believes_false(epi):
    assert epi.believes("char_ghost", Proposition.make(PLAYER, "location", LOC_A)) is False


# ---- false_belief 一等公民 -----------------------------------------------

def test_false_belief_distinct_from_knows(epi):
    prop = Proposition.make(FAR, "status", "dead")  # FAR 其实还活着、又在异地
    epi.deceive(PLAYER, prop, turn=1)
    assert epi.believes(PLAYER, prop) is True          # 会主张(被骗了)
    assert epi.belief_status(PLAYER, prop) == KnowledgeStatus.FALSE
    assert epi.knows(PLAYER, prop) is False             # 但这不是"真知道"
    assert prop in epi.false_beliefs(PLAYER)


def test_competing_object_belief_returns_none(epi):
    epi.learn(PLAYER, Proposition.make(FAR, "location", LOC_A), turn=1)  # 误以为 FAR 在甲
    # 对同一 (主体,谓词) 持别的对象信念 → 不主张"在乙"
    assert epi.believes(PLAYER, Proposition.make(FAR, "location", LOC_B)) is False


# ---- 信念修正:学到真相盖掉旧误信 ----------------------------------------

def test_learning_truth_supersedes_false_belief(epi):
    false_k = epi.deceive(PLAYER, Proposition.make(FAR, "status", "alive"), turn=1)
    epi.learn(PLAYER, Proposition.make(FAR, "status", "dead"), turn=2)
    assert epi.believes(PLAYER, Proposition.make(FAR, "status", "dead")) is True
    assert epi.believes(PLAYER, Proposition.make(FAR, "status", "alive")) is False
    assert epi.false_beliefs(PLAYER) == []
    # tombstone 保留:旧误信被盖章而非删除(可审计,§5.2)
    assert false_k.status == KnowledgeStatus.FORGOTTEN
    assert false_k.forget_reason.startswith("superseded_by:")


# ---- sealed 主体:既不可知也不可信(防泄密,纵深防御)--------------------

def test_sealed_subject_never_believed(epi):
    assert epi.believes(PLAYER, Proposition.make(SECRET, "status", "alive")) is False
    # 即便强行植入对 sealed 主体的信念,judge 仍拒绝主张
    epi.deceive(PLAYER, Proposition.make(SECRET, "status", "dead"), turn=1)
    assert epi.believes(PLAYER, Proposition.make(SECRET, "status", "dead")) is False


# ---- 遗忘:显式信念被盖章后不再 believes ----------------------------------

def test_forget_drops_belief(epi):
    k = epi.learn(PLAYER, Proposition.make(FAR, "status", "dead"), turn=1)
    assert epi.believes(PLAYER, Proposition.make(FAR, "status", "dead")) is True
    epi.forget(k.id, turn=2, reason="test")
    assert epi.believes(PLAYER, Proposition.make(FAR, "status", "dead")) is False
    assert epi.knows(PLAYER, Proposition.make(FAR, "status", "dead")) is False
