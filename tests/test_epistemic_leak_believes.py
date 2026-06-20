"""M2 认知核对升级:EpistemicLeakRule 改用 believes —— false_belief 可照说,对象越界仍挡。

这是 M2 把脊柱"做扎实"在核对侧的体现:M1 用对象无关的 knows,M2 用对象精确、
含 false_belief 的 believes。既放行"真心错信",又能挡住"内容恰好说对、却根本不该
知道"的越界。
"""
import pytest

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, ClaimType
from world_engine.validator.base import PASS, REJECT
from world_engine.validator.pipeline import validate
from world_engine.validator.rules import EpistemicLeakRule

LOC_A, LOC_B = "loc_a", "loc_b"
PLAYER, NPC, FAR = "char_player", "char_npc", "char_far"
_RULES = [EpistemicLeakRule()]


def _ch(cid, loc):
    return Character(id=cid, name=cid, persona=Persona(summary="x"), location_id=loc)


@pytest.fixture
def ctx():
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_A, name="甲").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_B, name="乙").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(PLAYER, LOC_A).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(NPC, LOC_A).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(FAR, LOC_B).model_dump()),
    ]
    canon = MemoryCanon.from_events(events)
    return canon, InMemoryEpistemics(canon)


def _say(by, subject, predicate, obj):
    return Claim(type=ClaimType.DIALOGUE, by=by, proposition=Proposition.make(subject, predicate, obj))


def test_unfounded_dialogue_is_leak(ctx):
    canon, epi = ctx
    res = validate([_say(PLAYER, FAR, "status", "dead")], canon, epi, _RULES)
    assert res.verdict == REJECT and res.violations[0].rule == "epistemic_leak"


def test_known_truth_allowed(ctx):
    canon, epi = ctx
    epi.learn(PLAYER, Proposition.make(FAR, "status", "dead"), turn=1)
    assert validate([_say(PLAYER, FAR, "status", "dead")], canon, epi, _RULES).verdict == PASS


def test_false_belief_allowed(ctx):
    canon, epi = ctx
    epi.deceive(PLAYER, Proposition.make(FAR, "status", "dead"), turn=1)  # 被骗
    assert validate([_say(PLAYER, FAR, "status", "dead")], canon, epi, _RULES).verdict == PASS


def test_perceptible_truth_allowed(ctx):
    canon, epi = ctx
    # 同场可感知:玩家说"NPC 活着"不算泄密
    assert validate([_say(PLAYER, NPC, "status", "alive")], canon, epi, _RULES).verdict == PASS


def test_knows_claim_unfounded_is_leak(ctx):
    canon, epi = ctx
    claim = Claim(type=ClaimType.KNOWS, by=PLAYER, proposition=Proposition.make(FAR, "location", LOC_B))
    assert validate([claim], canon, epi, _RULES).verdict == REJECT


def test_right_content_but_no_access_is_leak(ctx):
    canon, epi = ctx
    # FAR 确实在乙(内容说对了),但玩家在甲、从没接触过 → 仍是泄密(believes 为假)
    assert validate([_say(PLAYER, FAR, "location", LOB := LOC_B)], canon, epi, _RULES).verdict == REJECT
