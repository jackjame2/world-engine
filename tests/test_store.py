"""Store:回放、回溯检索、JSONL 落盘往返、与 Canon 同源一致。"""
from world_engine.canon.memory_canon import MemoryCanon
from world_engine.schemas.common import LifeStatus
from world_engine.schemas.entities import Character, Item, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.world import WorldState
from world_engine.store.jsonl_store import JsonlLedger

LOC = "loc_x"
A = "char_a"
B = "char_b"


def _events() -> list[Event]:
    a = Character(id=A, name="甲", persona=Persona(summary="一"), location_id=LOC)
    b = Character(id=B, name="乙", persona=Persona(summary="二"), location_id=LOC)
    return [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC, name="某地").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=a.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=b.model_dump()),
        Event(turn=1, kind=EventKind.KILL, actor_id=A, payload={"target": B}, witnesses=[A]),
    ]


def test_replay_builds_state():
    ledger = JsonlLedger()
    ledger.append(_events())
    state = ledger.replay()
    assert state.characters[A].name == "甲"
    assert state.characters[B].life is LifeStatus.DEAD  # KILL 已折叠


def test_replay_upto_turn():
    ledger = JsonlLedger()
    ledger.append(_events())
    # 只回放到第 0 回合:KILL(turn=1)不应生效
    state = ledger.replay(upto_turn=0)
    assert state.characters[B].life is LifeStatus.ALIVE


def test_events_touching():
    ledger = JsonlLedger()
    ledger.append(_events())
    touching_b = ledger.events_touching(B)
    # B 被 spawn,且被 KILL 的 target 引用
    kinds = {e.kind for e in touching_b}
    assert EventKind.SPAWN_CHARACTER.value in kinds
    assert EventKind.KILL.value in kinds


def test_jsonl_roundtrip_persists(tmp_path):
    path = tmp_path / "ledger.jsonl"
    led1 = JsonlLedger(path=path)
    led1.append(_events())
    assert path.exists()

    # 重新从同一文件载入,应得到等价账本与等价状态
    led2 = JsonlLedger(path=path)
    assert len(led2) == len(led1)
    assert led2.replay().characters == led1.replay().characters


def test_ledger_matches_canon():
    # 核心不变量:同一串事件,Store 回放 == Canon 当前状态
    events = _events()
    ledger = JsonlLedger()
    ledger.append(events)
    canon = MemoryCanon()
    canon.apply(events)
    assert ledger.replay().characters == canon.snapshot().characters
    assert ledger.replay().locations == canon.snapshot().locations


# ---- DESPAWN 折叠的级联正确性 + 回放确定性(评审:零覆盖补齐)----------------

LOC2 = "loc_y"
ITM = "item_thing"


def _despawn_events() -> list[Event]:
    """两处互连场景;甲持物;把物给乙;再 despawn 甲 与 loc_y。"""
    a = Character(id=A, name="甲", persona=Persona(summary="一"), location_id=LOC, inventory=[ITM])
    b = Character(id=B, name="乙", persona=Persona(summary="二"), location_id=LOC)
    return [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION,
              payload=Location(id=LOC, name="某地", connections=[LOC2]).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION,
              payload=Location(id=LOC2, name="别处", connections=[LOC]).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=a.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=b.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_ITEM, payload=Item(id=ITM, name="物", holder_id=A).model_dump()),
        # 甲、乙同处 LOC → GIVE 合法(同地约束),物转到乙手
        Event(turn=1, kind=EventKind.GIVE, actor_id=A, payload={"item": ITM, "to": B}),
        Event(turn=2, kind=EventKind.DESPAWN_CHARACTER, payload={"target": B}),
        Event(turn=3, kind=EventKind.DESPAWN_LOCATION, payload={"target": LOC2}),
    ]


def test_despawn_cascade_via_replay():
    st = WorldState.replay(_despawn_events())
    # 乙被移除;它手上的物 orphan(holder 置空 + 落回乙的最后所在地)
    assert B not in st.characters
    assert st.items[ITM].holder_id is None
    assert st.items[ITM].location_id == LOC
    # 缓存一致:无存活角色的 inventory 还挂着这件物
    assert all(ITM not in c.inventory for c in st.characters.values())
    # loc_y 被移除;邻居 LOC 的反向连边也被摘掉
    assert LOC2 not in st.locations
    assert LOC2 not in st.locations[LOC].connections


def test_despawn_replay_is_deterministic():
    a = WorldState.replay(_despawn_events()).model_dump()
    b = WorldState.replay(_despawn_events()).model_dump()
    assert a == b


def test_despawn_location_nulls_resident_location():
    """场景内仍有角色时被 despawn,其 location_id 应被置空(不指向幽灵地点)。"""
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC2, name="别处").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER,
              payload=Character(id=A, name="甲", persona=Persona(summary="一"), location_id=LOC2).model_dump()),
        Event(turn=1, kind=EventKind.DESPAWN_LOCATION, payload={"target": LOC2}),
    ]
    st = WorldState.replay(events)
    assert LOC2 not in st.locations
    assert st.characters[A].location_id is None
