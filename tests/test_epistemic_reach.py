"""M2:认知边界对"状态变更"的覆盖 —— 不能作用于感知之外/不存在的对象(§4 / §7.2)。

顺带 fail-closed 收口"对不可核实对象发起生死变更"这条缝隙(KILL 不存在/异地目标曾被放行)。
"""
import pytest

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, ClaimType
from world_engine.validator import pipeline
from world_engine.validator.base import PASS, REJECT
from world_engine.validator.rules.epistemic_reach import EpistemicReachRule

A, B = "loc_a", "loc_b"
ACTOR, NEAR, FAR = "c_actor", "c_near", "c_far"


@pytest.fixture
def ctx():
    def ch(cid, loc):
        return Character(id=cid, name=cid, persona=Persona(summary="x"), location_id=loc)
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=A, name="甲", connections=[B]).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=B, name="乙", connections=[A]).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=ch(ACTOR, A).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=ch(NEAR, A).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=ch(FAR, B).model_dump()),
    ]
    canon = MemoryCanon.from_events(events)
    return canon, InMemoryEpistemics(canon)


def _kill(by, target):
    return Claim(type=ClaimType.STATE_CHANGE, by=by, proposition=Proposition.make(target, "status", "dead"))


def test_kill_present_target_reachable(ctx):
    canon, epi = ctx
    assert EpistemicReachRule().check([_kill(ACTOR, NEAR)], canon, epi) == []


def test_kill_absent_target_unreachable(ctx):
    canon, epi = ctx
    v = EpistemicReachRule().check([_kill(ACTOR, FAR)], canon, epi)
    assert len(v) == 1 and v[0].rule == "epistemic_reach" and "不在场" in v[0].reason


def test_kill_nonexistent_target_rejected(ctx):
    canon, epi = ctx
    v = EpistemicReachRule().check([_kill(ACTOR, "char_ghost")], canon, epi)
    assert len(v) == 1 and "不存在" in v[0].reason


def test_self_action_not_a_reach_violation(ctx):
    canon, epi = ctx
    move = Claim(type=ClaimType.STATE_CHANGE, by=ACTOR, proposition=Proposition.make(ACTOR, "location", B))
    assert EpistemicReachRule().check([move], canon, epi) == []


# ---- 经默认管线的端到端裁决(回归:此前 KILL 不存在/异地目标会被放行)----------

def test_pipeline_now_rejects_kill_on_nonexistent(ctx):
    canon, epi = ctx
    assert pipeline.validate([_kill(ACTOR, "char_ghost")], canon, epi).verdict == REJECT


def test_pipeline_now_rejects_kill_on_absent(ctx):
    canon, epi = ctx
    assert pipeline.validate([_kill(ACTOR, FAR)], canon, epi).verdict == REJECT


def test_pipeline_allows_kill_on_present(ctx):
    canon, epi = ctx
    assert pipeline.validate([_kill(ACTOR, NEAR)], canon, epi).verdict == PASS
