"""M7:GenesisRule fail-closed 收口 + 经默认管线端到端 —— 见 ADR 0012。"""
from __future__ import annotations

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, ClaimType
from world_engine.validator import pipeline
from world_engine.validator.base import PASS, REJECT
from world_engine.validator.rules.genesis import GenesisRule

A = "loc_a"


def _ctx():
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=A, name="甲").model_dump()),
        Event(
            turn=0,
            kind=EventKind.SPAWN_CHARACTER,
            payload=Character(id="char_old", name="老", persona=Persona(summary="x"), location_id=A).model_dump(),
        ),
    ]
    canon = MemoryCanon.from_events(events)
    return canon, InMemoryEpistemics(canon)


def _exists(cid, kind="character"):
    return Claim(type=ClaimType.SPAWN, proposition=Proposition.make(cid, "exists", kind))


def _ref(cid, pred, obj):
    return Claim(type=ClaimType.SPAWN, proposition=Proposition.make(cid, pred, obj))


def test_reject_id_resurrection():
    canon, epi = _ctx()
    v = GenesisRule().check([_exists("char_old")], canon, epi)
    assert len(v) == 1 and v[0].rule == "genesis"


def test_reject_orphan_connection():
    canon, epi = _ctx()
    claims = [_exists("loc_new", "location"), _ref("loc_new", "connects", "loc_ghost")]
    assert GenesisRule().check(claims, canon, epi)


def test_accept_cospawn_connection():
    canon, epi = _ctx()
    claims = [_exists("loc_new", "location"), _ref("loc_new", "connects", A)]
    assert GenesisRule().check(claims, canon, epi) == []


def test_accept_char_anchored_to_existing_loc():
    canon, epi = _ctx()
    claims = [_exists("char_new"), _ref("char_new", "at_location", A), _ref("char_new", "born_life", "alive")]
    assert GenesisRule().check(claims, canon, epi) == []


def test_reject_born_dead():
    canon, epi = _ctx()
    claims = [_exists("char_new"), _ref("char_new", "born_life", "dead")]
    assert GenesisRule().check(claims, canon, epi)


def test_reject_sealed_with_public_introduction():
    canon, epi = _ctx()
    claims = [
        _exists("char_secret"),
        Claim(type=ClaimType.SPAWN, proposition=Proposition.make("char_secret", "sealed", True)),
        Claim(
            type=ClaimType.SPAWN_INTRODUCED,
            by="char_old",
            proposition=Proposition.make("char_old", "introduces", "char_secret"),
        ),
    ]
    assert GenesisRule().check(claims, canon, epi)


def test_pipeline_passes_legal_spawn_and_other_rules_skip():
    canon, epi = _ctx()
    claims = [_exists("char_new"), _ref("char_new", "at_location", A), _ref("char_new", "born_life", "alive")]
    assert pipeline.validate(claims, canon, epi).verdict == PASS


def test_pipeline_rejects_resurrection():
    canon, epi = _ctx()
    assert pipeline.validate([_exists("char_old")], canon, epi).verdict == REJECT


def test_accept_unsealed_spawn_with_introducer():
    """非 sealed 涌现可被在场角色引荐(只有 sealed + 引荐才禁;锁住正向路径)。"""
    canon, epi = _ctx()
    claims = [
        _exists("char_new"),
        _ref("char_new", "at_location", A),
        _ref("char_new", "born_life", "alive"),
        Claim(
            type=ClaimType.SPAWN_INTRODUCED,
            by="char_old",
            proposition=Proposition.make("char_old", "introduces", "char_new"),
        ),
    ]
    assert GenesisRule().check(claims, canon, epi) == []


def test_reference_closure_is_order_independent():
    """引用闭包从整批 exists 主体导出,故引用声明在 exists 之前出现也照样放行。"""
    canon, epi = _ctx()
    claims = [_ref("char_new", "at_location", A), _exists("char_new"), _ref("char_new", "born_life", "alive")]
    assert GenesisRule().check(claims, canon, epi) == []
