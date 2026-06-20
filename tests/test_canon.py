"""Canon:三值查询 + 事件折叠 + 快照隔离。"""
import pytest

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.schemas.common import LifeStatus, TruthValue
from world_engine.schemas.entities import Character, Item, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition

LOC_A = "loc_a"
LOC_B = "loc_b"
HERO = "char_hero"
FOE = "char_foe"
SWORD = "item_sword"


def _spawn_events() -> list[Event]:
    hero = Character(id=HERO, name="勇者", persona=Persona(summary="勇敢"), location_id=LOC_A)
    foe = Character(id=FOE, name="恶徒", persona=Persona(summary="凶狠"), location_id=LOC_A)
    sword = Item(id=SWORD, name="铁剑", holder_id=HERO)
    return [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_A, name="甲地").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_B, name="乙地").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=hero.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=foe.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_ITEM, payload=sword.model_dump()),
    ]


@pytest.fixture
def canon() -> MemoryCanon:
    return MemoryCanon.from_events(_spawn_events())


def test_character_lookup(canon):
    assert canon.character(HERO).name == "勇者"
    with pytest.raises(KeyError):
        canon.character("char_nobody")


def test_status_query_true_false(canon):
    assert canon.query(Proposition.make(HERO, "status", "alive")) == TruthValue.TRUE
    assert canon.query(Proposition.make(HERO, "status", "dead")) == TruthValue.FALSE


def test_location_query_true_false(canon):
    assert canon.query(Proposition.make(HERO, "location", LOC_A)) == TruthValue.TRUE
    assert canon.query(Proposition.make(HERO, "location", LOC_B)) == TruthValue.FALSE


def test_holds_query(canon):
    assert canon.query(Proposition.make(HERO, "holds", SWORD)) == TruthValue.TRUE
    assert canon.query(Proposition.make(FOE, "holds", SWORD)) == TruthValue.FALSE


def test_unknown_subject_is_unknown_not_false(canon):
    # 关键:不存在的主体 → UNKNOWN,绝不是 FALSE
    assert canon.query(Proposition.make("char_ghost", "status", "alive")) == TruthValue.UNKNOWN


def test_unsupported_predicate_is_unknown(canon):
    # M0 不裁决关系类谓词 → UNKNOWN(fail-safe)
    assert canon.query(Proposition.make(HERO, "relation:trust", FOE)) == TruthValue.UNKNOWN


def test_kill_event_changes_status(canon):
    canon.apply([Event(turn=1, kind=EventKind.KILL, actor_id=FOE, payload={"target": HERO})])
    assert canon.character(HERO).life is LifeStatus.DEAD
    assert canon.query(Proposition.make(HERO, "status", "dead")) == TruthValue.TRUE
    assert canon.query(Proposition.make(HERO, "status", "alive")) == TruthValue.FALSE


def test_move_event_changes_location(canon):
    canon.apply([Event(turn=1, kind=EventKind.MOVE, actor_id=HERO, payload={"to": LOC_B})])
    assert canon.query(Proposition.make(HERO, "location", LOC_B)) == TruthValue.TRUE
    assert canon.query(Proposition.make(HERO, "location", LOC_A)) == TruthValue.FALSE


def test_give_event_transfers_item(canon):
    canon.apply([Event(turn=1, kind=EventKind.GIVE, actor_id=HERO, payload={"item": SWORD, "to": FOE})])
    assert canon.query(Proposition.make(FOE, "holds", SWORD)) == TruthValue.TRUE
    assert canon.query(Proposition.make(HERO, "holds", SWORD)) == TruthValue.FALSE


def test_snapshot_is_isolated(canon):
    snap = canon.snapshot()
    snap.characters[HERO].life = LifeStatus.DEAD  # 改快照
    # 不应污染权威状态
    assert canon.character(HERO).life is LifeStatus.ALIVE
