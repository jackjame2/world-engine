"""PossessionRule:持有一致(M5 硬规则)。"""
import pytest

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.schemas.entities import Character, Item, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, ClaimType
from world_engine.validator.rules.possession import PossessionRule

HERO = "char_hero"
FOE = "char_foe"
SWORD = "item_sword"
LOC = "loc_a"


@pytest.fixture
def canon() -> MemoryCanon:
    hero = Character(id=HERO, name="勇者", persona=Persona(summary="勇敢"), location_id=LOC)
    foe = Character(id=FOE, name="恶徒", persona=Persona(summary="凶狠"), location_id=LOC)
    sword = Item(id=SWORD, name="铁剑", holder_id=HERO)
    return MemoryCanon.from_events(
        [
            Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC, name="甲地").model_dump()),
            Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=hero.model_dump()),
            Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=foe.model_dump()),
            Event(turn=0, kind=EventKind.SPAWN_ITEM, payload=sword.model_dump()),
        ]
    )


def _give(giver, item):
    return Claim(type=ClaimType.STATE_CHANGE, by=giver, proposition=Proposition.make(giver, "gives", item))


def test_give_not_held_is_violation(canon):
    v = PossessionRule().check([_give(FOE, SWORD)], canon, None)
    assert len(v) == 1
    assert v[0].rule == "possession"
    assert v[0].severity == "hard"


def test_give_held_is_clean(canon):
    assert PossessionRule().check([_give(HERO, SWORD)], canon, None) == []


def test_give_unknown_item_fails_closed(canon):
    # 物品不存在 → holds 查询 UNKNOWN → 给予是写动作,fail-closed 判违例
    v = PossessionRule().check([_give(HERO, "item_ghost")], canon, None)
    assert len(v) == 1


def test_give_non_string_item_is_violation(canon):
    c = Claim(type=ClaimType.STATE_CHANGE, by=HERO, proposition=Proposition.make(HERO, "gives", 123))
    v = PossessionRule().check([c], canon, None)
    assert len(v) == 1


def test_false_hold_assertion_is_violation(canon):
    # 断言 FOE 持有铁剑,Canon 证伪
    c = Claim(type=ClaimType.ASSERTION, by=FOE, proposition=Proposition.make(FOE, "holds", SWORD))
    v = PossessionRule().check([c], canon, None)
    assert len(v) == 1


def test_true_hold_assertion_is_clean(canon):
    c = Claim(type=ClaimType.ASSERTION, by=HERO, proposition=Proposition.make(HERO, "holds", SWORD))
    assert PossessionRule().check([c], canon, None) == []


def test_unknown_hold_assertion_is_lenient(canon):
    # 不认识的物品 → holds=UNKNOWN;纯断言只拦可证伪的矛盾,故放行
    c = Claim(type=ClaimType.ASSERTION, by=HERO, proposition=Proposition.make(HERO, "holds", "item_ghost"))
    assert PossessionRule().check([c], canon, None) == []


def test_unrelated_claim_ignored(canon):
    c = Claim(type=ClaimType.DIALOGUE, by=HERO, proposition=Proposition.make(HERO, "location", LOC))
    assert PossessionRule().check([c], canon, None) == []
