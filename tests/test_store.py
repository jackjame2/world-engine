"""Store:回放、回溯检索、JSONL 落盘往返、与 Canon 同源一致。"""
from world_engine.canon.memory_canon import MemoryCanon
from world_engine.schemas.common import LifeStatus
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind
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
