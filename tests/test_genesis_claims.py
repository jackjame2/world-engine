"""M7:debut 事件装配 + 涌现声明导出 —— 见 ADR 0012 / claims.py。"""
from __future__ import annotations

from world_engine.genesis.base import GenesisRequest
from world_engine.genesis.claims import character_debut_events, claims_from_spawn
from world_engine.schemas.entities import Character, Persona
from world_engine.schemas.events import EventKind
from world_engine.schemas.generation import ClaimType


def _req(**kw):
    base = dict(
        turn=1,
        trigger="stage_empty",
        kind=EventKind.SPAWN_CHARACTER.value,
        anchor_location_id="loc_a",
        witnesses=["char_player"],
        seed="s",
    )
    base.update(kw)
    return GenesisRequest(**base)


def _char(cid="char_new", loc="loc_a"):
    return Character(id=cid, name="新人", persona=Persona(summary="x"), location_id=loc)


def test_public_debut_has_spawn_and_perceive():
    events = character_debut_events(_req(), _char())
    kinds = [e.kind for e in events]
    assert EventKind.SPAWN_CHARACTER in kinds and EventKind.PERCEIVE in kinds
    perceive = next(e for e in events if e.kind == EventKind.PERCEIVE)
    assert perceive.witnesses == ["char_player"]
    assert perceive.payload["perceived"] == "char_new"


def test_sealed_debut_no_witness_no_perceive():
    events = character_debut_events(_req(sealed=True), _char())
    assert all(e.kind != EventKind.PERCEIVE for e in events)
    spawn = events[0]
    assert spawn.sealed is True and spawn.witnesses == []


def test_claims_exist_and_reference_and_life():
    claims = claims_from_spawn(character_debut_events(_req(), _char()))
    exists = [c for c in claims if c.proposition.predicate == "exists"]
    assert len(exists) == 1 and exists[0].type == ClaimType.SPAWN
    assert any(c.proposition.predicate == "at_location" and c.proposition.object == "loc_a" for c in claims)
    assert any(c.proposition.predicate == "born_life" and c.proposition.object == "alive" for c in claims)


def test_introducer_adds_introduced_claim():
    claims = claims_from_spawn(character_debut_events(_req(), _char()), introducer_id="char_player")
    intro = [c for c in claims if c.type == ClaimType.SPAWN_INTRODUCED]
    assert len(intro) == 1 and intro[0].by == "char_player" and intro[0].proposition.object == "char_new"


def test_location_connections_become_reference_claims():
    from world_engine.schemas.events import Event

    spawn = Event(
        turn=1,
        kind=EventKind.SPAWN_LOCATION,
        payload={"id": "loc_new", "name": "新地", "connections": ["loc_a", "loc_b"]},
    )
    claims = claims_from_spawn([spawn])
    refs = {c.proposition.object for c in claims if c.proposition.predicate == "connects"}
    assert refs == {"loc_a", "loc_b"}
