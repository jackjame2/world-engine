"""针对 M2 多智能体对抗式评审确认缺陷的回归测试。

每个测试钉死一条评审确认的修复,防止回归。对应记录见 docs/PROBLEMS.md 的 [M2-评审]。
"""
import pytest

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.schemas.entities import Character, Item, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, ClaimType
from world_engine.schemas.knowledge import KnowledgeStatus
from world_engine.validator.base import PASS, REJECT
from world_engine.validator.pipeline import validate
from world_engine.validator.rules import EpistemicLeakRule

LOC_A, LOC_B = "loc_a", "loc_b"
PLAYER, NPC, FAR = "char_player", "char_npc", "char_far"
_LEAK = [EpistemicLeakRule()]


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
    ]
    return InMemoryEpistemics(MemoryCanon.from_events(events))


# --- corr-1:holds 是多值谓词,兄弟信念不得被互相盖掉 -----------------------

def test_holds_siblings_preserved(epi):
    epi.learn(PLAYER, Proposition.make(NPC, "holds", "item_sword"), turn=1)
    epi.learn(PLAYER, Proposition.make(NPC, "holds", "item_shield"), turn=1)  # 不应抹掉持剑
    assert epi.believes(PLAYER, Proposition.make(NPC, "holds", "item_sword")) is True
    assert epi.believes(PLAYER, Proposition.make(NPC, "holds", "item_shield")) is True


def test_holds_truthful_claim_not_a_leak(epi):
    # 学到两件持有后,主张其中之一(真话)不得被认知规则误判为泄密
    epi.learn(PLAYER, Proposition.make(NPC, "holds", "item_sword"), turn=1)
    epi.learn(PLAYER, Proposition.make(NPC, "holds", "item_shield"), turn=1)
    claim = Claim(type=ClaimType.KNOWS, by=PLAYER, proposition=Proposition.make(NPC, "holds", "item_sword"))
    assert validate([claim], epi._canon, epi, _LEAK).verdict == PASS


# --- corr-2:同键重复登记 + 遗忘旧记录,knows 与 believes 不得分叉 ----------

def test_duplicate_key_forget_keeps_indexes_consistent(epi):
    prop = Proposition.make(FAR, "status", "dead")
    a = epi.learn(PLAYER, prop, turn=1)
    epi.learn(PLAYER, prop, turn=1)  # 同键再登记 → 旧记录 a 应被替代
    assert a.status == KnowledgeStatus.FORGOTTEN  # 孤儿记录被盖章
    epi.forget(a.id, turn=2, reason="decay")  # 再忘一次旧记录不得误伤活跃信念
    assert epi.knows(PLAYER, prop) == epi.believes(PLAYER, prop)  # 不分叉
    assert epi.believes(PLAYER, prop) is True


# --- leak-adversarial:当场可感知的真相优先,陈旧误信不得挡住眼前事实 -------

def test_perceptible_truth_beats_stale_explicit(epi):
    # 玩家先被灌"NPC 在乙地"(陈旧),但 NPC 此刻就和玩家同处甲地
    epi.learn(PLAYER, Proposition.make(NPC, "location", LOC_B), turn=1)
    assert epi.believes(PLAYER, Proposition.make(NPC, "location", LOC_A)) is True  # 眼前真相可主张
    # 经全规则管线:主张"NPC 在甲地"(真话)不得被判泄密
    claim = Claim(type=ClaimType.DIALOGUE, by=PLAYER, proposition=Proposition.make(NPC, "location", LOC_A))
    assert validate([claim], epi._canon, epi, _LEAK).verdict == PASS


def test_remote_false_belief_still_speakable(epi):
    # 反向保住:不可感知的远处误信仍照说,且不被"看一眼"纠正(固执误信,§4.1)
    epi.deceive(PLAYER, Proposition.make(FAR, "status", "dead"), turn=1)
    assert epi.believes(PLAYER, Proposition.make(FAR, "status", "dead")) is True
    assert epi.belief_status(PLAYER, Proposition.make(FAR, "status", "alive")) is None


# --- seal-1:sealed 物品主体也必须挡住(此前只挡角色)-----------------------

def test_sealed_item_subject_never_believed_or_leaked():
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_A, name="甲").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(NPC, LOC_A).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_ITEM, payload=Item(id="item_relic", name="圣物", sealed=True).model_dump()),
    ]
    canon = MemoryCanon.from_events(events)
    epi = InMemoryEpistemics(canon)
    relic = Proposition.make("item_relic", "location", LOC_A)
    epi.deceive(NPC, relic, turn=1)  # 强行植入对 sealed 物品的信念
    assert epi.believes(NPC, relic) is False  # sealed 物品主体不可主张
    # 经认知规则:谈论 sealed 物品 → 泄密
    claim = Claim(type=ClaimType.DIALOGUE, by=NPC, proposition=relic)
    assert validate([claim], canon, epi, _LEAK).verdict == REJECT


# --- seal-2:新访问器不得吐出 sealed 主体命题 -------------------------------

def test_accessors_filter_sealed_subjects():
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_A, name="甲").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(PLAYER, LOC_A).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch("char_secret", LOC_A, sealed=True).model_dump()),
    ]
    epi = InMemoryEpistemics(MemoryCanon.from_events(events))
    # 即便传播/植入了关于 sealed 角色的知识,读访问器一律剔除
    epi.propagate([Event(turn=1, kind=EventKind.KILL, payload={"target": "char_secret"}, witnesses=[PLAYER])])
    epi.deceive(PLAYER, Proposition.make("char_secret", "status", "alive"), turn=1)
    subjects = {p.subject for p in epi.believed_propositions(PLAYER)}
    assert "char_secret" not in subjects
    assert all(p.subject != "char_secret" for p in epi.known_propositions(PLAYER))
    assert all(p.subject != "char_secret" for p in epi.false_beliefs(PLAYER))
