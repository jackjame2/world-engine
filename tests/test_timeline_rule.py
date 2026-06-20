"""TimelineRule:时序一致(M5 硬规则)。"""
import pytest

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, ClaimType
from world_engine.validator.rules.timeline import TimelineRule

HERO = "char_hero"
LOC = "loc_a"


def _canon_at_turn(turn: int) -> MemoryCanon:
    hero = Character(id=HERO, name="勇者", persona=Persona(summary="勇敢"), location_id=LOC)
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC, name="甲地").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=hero.model_dump()),
    ]
    if turn > 0:
        # 用一次 move 把世界推进到目标回合
        events.append(Event(turn=turn, kind=EventKind.MOVE, actor_id=HERO, payload={"to": LOC}))
    return MemoryCanon.from_events(events)


def _at_turn(turn) -> Claim:
    return Claim(type=ClaimType.ASSERTION, by=HERO, proposition=Proposition.make(HERO, "happens_at_turn", turn))


@pytest.fixture
def canon() -> MemoryCanon:
    return _canon_at_turn(0)


def test_future_turn_is_violation(canon):
    v = TimelineRule().check([_at_turn(99)], canon, None)
    assert len(v) == 1
    assert v[0].rule == "timeline"
    # 报对分支 + 报对回合数(防止两个分支被对调或回合数串号)
    assert "未来" in v[0].reason and "99" in v[0].reason


def test_negative_turn_is_violation(canon):
    v = TimelineRule().check([_at_turn(-1)], canon, None)
    assert len(v) == 1
    assert v[0].rule == "timeline"
    assert "负数" in v[0].reason  # 与"未来回合"分支可区分


def test_present_turn_is_clean(canon):
    assert TimelineRule().check([_at_turn(0)], canon, None) == []


def test_past_turn_is_clean():
    canon = _canon_at_turn(5)
    assert TimelineRule().check([_at_turn(3)], canon, None) == []


def test_non_int_turn_skipped(canon):
    assert TimelineRule().check([_at_turn("soon")], canon, None) == []


def test_bool_turn_skipped(canon):
    # bool 是 int 子类,显式排除,不当作回合数裁决
    assert TimelineRule().check([_at_turn(True)], canon, None) == []


def test_no_turn_claims_is_empty(canon):
    c = Claim(type=ClaimType.DIALOGUE, by=HERO, proposition=Proposition.make(HERO, "location", LOC))
    assert TimelineRule().check([c], canon, None) == []


def test_future_becomes_valid_after_world_advances():
    # 第 3 回合曾是"未来",世界推进到第 5 回合后即合法
    assert len(TimelineRule().check([_at_turn(3)], _canon_at_turn(0), None)) == 1
    assert TimelineRule().check([_at_turn(3)], _canon_at_turn(5), None) == []
