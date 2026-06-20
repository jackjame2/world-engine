"""M7:GenesisPolicy 确定性决策(无 RNG / LLM)+ 三道闸 —— 见 ADR 0012。"""
from __future__ import annotations

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.genesis.base import ExpansionConfig
from world_engine.genesis.policy import GenesisPolicy
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind

A, B = "loc_a", "loc_b"
PLAYER, NPC = "char_player", "char_npc"


def _snap(player_loc=A, with_npc_here=False):
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=A, name="甲", connections=[B]).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=B, name="乙", connections=[A]).model_dump()),
        Event(
            turn=0,
            kind=EventKind.SPAWN_CHARACTER,
            payload=Character(id=PLAYER, name="P", persona=Persona(summary="x"), location_id=player_loc, is_player=True).model_dump(),
        ),
    ]
    if with_npc_here:
        events.append(
            Event(
                turn=0,
                kind=EventKind.SPAWN_CHARACTER,
                payload=Character(id=NPC, name="N", persona=Persona(summary="x"), location_id=A).model_dump(),
            )
        )
    return MemoryCanon.from_events(events).snapshot()


def _policy(**kw):
    cfg = dict(enabled=True, min_expansion_interval=1, max_population=5)
    cfg.update(kw)
    return GenesisPolicy(ExpansionConfig(**cfg))


def test_stage_empty_triggers():
    req = _policy().advise(_snap(), turn=5, player_id=PLAYER, onstage_ids=[])
    assert req is not None and req.trigger == "stage_empty" and req.anchor_location_id == A
    assert req.kind == EventKind.SPAWN_CHARACTER.value


def test_disabled_never_triggers():
    assert GenesisPolicy(ExpansionConfig(enabled=False)).advise(_snap(), 5, PLAYER, []) is None


def test_present_npc_blocks():
    assert _policy().advise(_snap(with_npc_here=True), 5, PLAYER, []) is None


def test_onstage_blocks():
    assert _policy().advise(_snap(), 5, PLAYER, [NPC]) is None


def test_population_cap_blocks():
    p = _policy(max_population=1)
    r1 = p.advise(_snap(), 5, PLAYER, [])
    assert r1 is not None
    p.note_committed(r1)
    assert p.advise(_snap(), 9, PLAYER, []) is None  # 产量已达上限


def test_interval_blocks():
    p = _policy()
    p.note_committed(p.advise(_snap(), 5, PLAYER, []))
    assert p.advise(_snap(), 5, PLAYER, []) is None  # 同回合,< 间隔


def test_unknown_location_blocks():
    snap = _snap()
    snap.characters[PLAYER].location_id = None
    assert _policy().advise(snap, 5, PLAYER, []) is None


def test_determinism_same_seed():
    r1 = _policy().advise(_snap(), 5, PLAYER, [])
    r2 = _policy().advise(_snap(), 5, PLAYER, [])
    assert r1.seed == r2.seed and r1.kind == r2.kind
