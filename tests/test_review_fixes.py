"""针对 M0 评审确认缺陷的回归测试。

每个测试对应一条多智能体评审确认的发现,钉死修复、防止回归。
对应记录见 docs/PROBLEMS.md 的 [M0-评审] 条目。
"""
from world_engine.canon.memory_canon import MemoryCanon
from world_engine.schemas.common import LifeStatus, TruthValue
from world_engine.schemas.entities import Character, Item, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.world import WorldState

LOC = "loc_a"
HERO = "char_hero"
FOE = "char_foe"
SWORD = "item_sword"


def _base_events() -> list[Event]:
    hero = Character(id=HERO, name="勇者", persona=Persona(summary="勇敢"), location_id=LOC)
    foe = Character(id=FOE, name="恶徒", persona=Persona(summary="凶狠"), location_id=LOC)
    sword = Item(id=SWORD, name="铁剑", holder_id=HERO)
    return [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC, name="甲地").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=hero.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=foe.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_ITEM, payload=sword.model_dump()),
    ]


# --- 发现#6:status 查询把 LifeStatus.UNKNOWN 塌缩成 FALSE -------------------

def test_status_unknown_is_not_false():
    ghost = Character(id="char_g", name="失踪者", persona=Persona(summary="?"), life=LifeStatus.UNKNOWN)
    canon = MemoryCanon.from_events(
        [Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=ghost.model_dump())]
    )
    # 生死未知:问"活着"和问"死了"都必须是 UNKNOWN,绝不是 FALSE
    assert canon.query(Proposition.make("char_g", "status", "alive")) == TruthValue.UNKNOWN
    assert canon.query(Proposition.make("char_g", "status", "dead")) == TruthValue.UNKNOWN


# --- 发现#8:holds 查询应以 item.holder_id 为权威 ----------------------------

def test_holds_is_authoritative_on_holder_id():
    canon = MemoryCanon.from_events(_base_events())
    assert canon.query(Proposition.make(HERO, "holds", SWORD)) == TruthValue.TRUE
    assert canon.query(Proposition.make(FOE, "holds", SWORD)) == TruthValue.FALSE
    # 不认识的物品 → UNKNOWN(fail-safe),不是 FALSE
    assert canon.query(Proposition.make(HERO, "holds", "item_ghost")) == TruthValue.UNKNOWN


# --- 发现#1:非持有者发起 GIVE 不得复制物品 ----------------------------------

def test_give_by_non_holder_is_noop():
    canon = MemoryCanon.from_events(_base_events())
    # FOE 并不持有 SWORD,却试图把它"给"自己 —— 必须无效(不臆造结果)
    canon.apply([Event(turn=1, kind=EventKind.GIVE, actor_id=FOE, payload={"item": SWORD, "to": FOE})])
    assert canon.query(Proposition.make(HERO, "holds", SWORD)) == TruthValue.TRUE
    assert canon.query(Proposition.make(FOE, "holds", SWORD)) == TruthValue.FALSE
    # inventory 不被污染:剑只在勇者手里
    assert canon.character(HERO).inventory == [SWORD]
    assert canon.character(FOE).inventory == []


# --- 发现#2:GIVE 给不存在的接收者,不得让物品蒸发/留下悬空持有者 -----------

def test_give_to_missing_receiver_is_noop():
    canon = MemoryCanon.from_events(_base_events())
    canon.apply([Event(turn=1, kind=EventKind.GIVE, actor_id=HERO, payload={"item": SWORD, "to": "char_ghost"})])
    # 接收者不存在 → 整体无效:剑仍属勇者,holder_id 与 inventory 不脱节
    assert canon.query(Proposition.make(HERO, "holds", SWORD)) == TruthValue.TRUE
    assert canon.character(HERO).inventory == [SWORD]
    snap = canon.snapshot()
    assert snap.items[SWORD].holder_id == HERO


# --- 发现#5/#7:SPAWN_ITEM 早于持有者时,holds 仍应正确(权威 holder_id)-----

def test_spawn_item_before_holder_still_queryable():
    holder = Character(id="char_h", name="持有者", persona=Persona(summary="x"))
    item = Item(id="item_x", name="物件", holder_id="char_h")
    events = [
        Event(turn=0, kind=EventKind.SPAWN_ITEM, payload=item.model_dump()),  # 物品先于持有者
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=holder.model_dump()),
    ]
    canon = MemoryCanon.from_events(events)
    # 即便 inventory 回填因顺序被跳过,以 holder_id 为权威的查询仍然正确
    assert canon.query(Proposition.make("char_h", "holds", "item_x")) == TruthValue.TRUE
    # 且 replay 与逐步 apply 等价(核心不变量,含物品)
    incremental = WorldState()
    for e in events:
        incremental.apply_event(e)
    assert WorldState.replay(events).items == incremental.items
    assert WorldState.replay(events).characters == incremental.characters


# --- 发现#3:events_touching 不得因载荷里巧合的标量值产生误命中 --------------

def test_events_touching_no_false_positive():
    from world_engine.store.jsonl_store import JsonlLedger

    ledger = JsonlLedger()
    # payload 里有个与 id 巧合相等、但并非引用键的值
    ledger.append([Event(turn=0, kind=EventKind.SPEAK, actor_id=HERO, payload={"note": "char_foe"})])
    # 'note' 不是引用键 → 不应判定为触及 char_foe
    assert ledger.events_touching(FOE) == []
    # 而真正的引用键(target)应被命中
    ledger.append([Event(turn=1, kind=EventKind.KILL, actor_id=HERO, payload={"target": FOE})])
    assert len(ledger.events_touching(FOE)) == 1


# --- 发现#10:Protocol 方法的说明应成为真正的 __doc__ -----------------------

def test_protocol_docstrings_are_real():
    from world_engine.canon.base import Canon
    from world_engine.llm.base import LLMProvider
    from world_engine.store.base import Ledger

    assert Canon.query.__doc__ is not None
    assert Canon.apply.__doc__ is not None
    assert Ledger.events_touching.__doc__ is not None
    assert LLMProvider.judge.__doc__ is not None


# --- 发现#4:GIVE 后账本回放仍与 Canon 一致(含物品)------------------------

def test_give_keeps_ledger_canon_consistent():
    from world_engine.store.jsonl_store import JsonlLedger

    events = _base_events() + [
        Event(turn=1, kind=EventKind.GIVE, actor_id=HERO, payload={"item": SWORD, "to": FOE})
    ]
    ledger = JsonlLedger()
    ledger.append(events)
    canon = MemoryCanon()
    canon.apply(events)
    replayed = ledger.replay()
    current = canon.snapshot()
    assert replayed.items == current.items
    assert replayed.characters == current.characters
