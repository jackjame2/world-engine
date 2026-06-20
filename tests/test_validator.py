"""核对管线:四条硬规则 + 裁决(开发文档 §7)。"""
import pytest

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.schemas.entities import Character, Item, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, ClaimType
from world_engine.validator import pipeline
from world_engine.validator.base import PASS, REJECT
from world_engine.validator.rules import (
    EpistemicLeakRule,
    LifeStatusRule,
    LocationRule,
    PossessionRule,
)

LOC_A, LOC_B, LOC_C = "loc_a", "loc_b", "loc_c"
HERO, NPC, FAR = "char_hero", "char_npc", "char_far"
SWORD = "item_sword"


@pytest.fixture
def world():
    a = Location(id=LOC_A, name="甲", connections=[LOC_B])  # 甲↔乙 相邻;丙不相邻
    b = Location(id=LOC_B, name="乙", connections=[LOC_A])
    c = Location(id=LOC_C, name="丙")
    hero = Character(id=HERO, name="勇者", persona=Persona(summary="x"), location_id=LOC_A)
    npc = Character(id=NPC, name="村民", persona=Persona(summary="x"), location_id=LOC_A)
    far = Character(id=FAR, name="远客", persona=Persona(summary="x"), location_id=LOC_C)
    sword = Item(id=SWORD, name="剑", holder_id=HERO)
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=a.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=b.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=c.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=hero.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=npc.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=far.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_ITEM, payload=sword.model_dump()),
    ]
    canon = MemoryCanon.from_events(events)
    epi = InMemoryEpistemics(canon)
    return canon, epi


def _claim(t, by, subj, pred, obj):
    return Claim(type=t, by=by, proposition=Proposition.make(subj, pred, obj))


# ---- 认知边界 -------------------------------------------------------------

def test_epistemic_leak_passes_known(world):
    canon, epi = world
    # NPC 谈论同场勇者的位置 —— 在其认知边界内
    cl = _claim(ClaimType.DIALOGUE, NPC, HERO, "location", LOC_A)
    assert EpistemicLeakRule().check([cl], canon, epi) == []


def test_epistemic_leak_flags_unknown(world):
    canon, epi = world
    # NPC 谈论异地远客的位置 —— 超出认知边界 → 泄密
    cl = _claim(ClaimType.DIALOGUE, NPC, FAR, "location", LOC_C)
    v = EpistemicLeakRule().check([cl], canon, epi)
    assert len(v) == 1 and v[0].rule == "epistemic_leak"


# ---- 生死 -----------------------------------------------------------------

def test_life_status_blocks_dead_actor(world):
    canon, epi = world
    canon.apply([Event(turn=1, kind=EventKind.KILL, payload={"target": NPC})])
    cl = _claim(ClaimType.DIALOGUE, NPC, NPC, "status", "alive")
    v = LifeStatusRule().check([cl], canon, epi)
    assert len(v) == 1 and v[0].rule == "life_status"


def test_life_status_allows_living(world):
    canon, epi = world
    cl = _claim(ClaimType.DIALOGUE, HERO, HERO, "status", "alive")
    assert LifeStatusRule().check([cl], canon, epi) == []


# ---- 位置 -----------------------------------------------------------------

def test_location_blocks_nonexistent_target(world):
    canon, epi = world
    cl = _claim(ClaimType.STATE_CHANGE, HERO, HERO, "location", "loc_void")
    v = LocationRule().check([cl], canon, epi)
    assert len(v) == 1


def test_location_blocks_non_adjacent(world):
    canon, epi = world
    cl = _claim(ClaimType.STATE_CHANGE, HERO, HERO, "location", LOC_C)  # 甲→丙 不相邻
    v = LocationRule().check([cl], canon, epi)
    assert len(v) == 1


def test_location_allows_adjacent(world):
    canon, epi = world
    cl = _claim(ClaimType.STATE_CHANGE, HERO, HERO, "location", LOC_B)  # 甲→乙 相邻
    assert LocationRule().check([cl], canon, epi) == []


# ---- 持有 -----------------------------------------------------------------

def test_possession_blocks_giving_unheld(world):
    canon, epi = world
    cl = _claim(ClaimType.STATE_CHANGE, NPC, NPC, "holds", SWORD)  # 村民并不持剑
    v = PossessionRule().check([cl], canon, epi)
    assert len(v) == 1


def test_possession_allows_giving_held(world):
    canon, epi = world
    cl = _claim(ClaimType.STATE_CHANGE, HERO, HERO, "holds", SWORD)  # 勇者持剑
    assert PossessionRule().check([cl], canon, epi) == []


# ---- 管线裁决 -------------------------------------------------------------

def test_pipeline_pass_when_clean(world):
    canon, epi = world
    cl = _claim(ClaimType.STATE_CHANGE, HERO, HERO, "location", LOC_B)
    result = pipeline.validate([cl], canon, epi)
    assert result.verdict == PASS and result.violations == []


def test_pipeline_reject_collects_violations(world):
    canon, epi = world
    bad_move = _claim(ClaimType.STATE_CHANGE, HERO, HERO, "location", LOC_C)
    leak = _claim(ClaimType.DIALOGUE, NPC, FAR, "location", LOC_C)
    result = pipeline.validate([bad_move, leak], canon, epi)
    assert result.verdict == REJECT
    rules_hit = {v.rule for v in result.violations}
    assert "location" in rules_hit and "epistemic_leak" in rules_hit
