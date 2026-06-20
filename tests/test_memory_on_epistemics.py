"""M2↔M3 集成:M3 记忆直接挂在 M2 的真实脊柱(InMemoryEpistemics)上跑。

证明 M2 的 EpistemicStore 满足 M3 的 `KnowledgeBackend` 窄端口(§5.5 / ADR 0005),
且"记忆把一条知识盖章遗忘"会流经 `store.forget` 同步反映到信念层(believes/knows)。
"""
import pytest

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.memory.base import KnowledgeBackend
from world_engine.memory.consolidation import MemoryConsolidator
from world_engine.schemas.entities import Character, Location, MemoryProfile, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition

LOC_A, LOC_B = "loc_a", "loc_b"
EXTRA, FAR = "char_extra", "char_far"  # EXTRA 是龙套;FAR 在异地(其知识不可感知,不会被感知救回)


def _world():
    extra = Character(
        id=EXTRA, name="龙套", persona=Persona(summary="x"), location_id=LOC_A,
        memory=MemoryProfile(retention=0.0, decay_rate=0.9, capacity=200),  # 忘性极大
    )
    far = Character(id=FAR, name="远客", persona=Persona(summary="x"), location_id=LOC_B)
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_A, name="甲").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_B, name="乙").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=extra.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=far.model_dump()),
    ]
    canon = MemoryCanon.from_events(events)
    return canon, InMemoryEpistemics(canon)


def test_store_satisfies_knowledge_backend_port():
    _, epi = _world()
    assert isinstance(epi, KnowledgeBackend)  # 结构化满足窄端口


def test_memory_tombstone_flows_through_to_belief_layer():
    canon, epi = _world()
    # 龙套当场见证一桩远处死亡 → 获得一条(异地、不可感知的)知识
    kill = Event(turn=0, kind=EventKind.KILL, payload={"target": FAR}, witnesses=[EXTRA])
    epi.propagate([kill])
    dead = Proposition.make(FAR, "status", "dead")
    assert epi.believes(EXTRA, dead) is True

    # 记忆直接挂在真实脊柱上:龙套高衰减,数回合后该知识被盖章遗忘
    mem = MemoryConsolidator(epi)
    mem.on_commit([kill])
    for turn in range(1, 12):
        mem.consolidate(turn)

    forgotten = epi.get(next(iter(epi._records)))
    assert forgotten.forgotten_turn is not None  # 确实被盖章(tombstone 保留)
    # 盖章流经 store.forget → 信念层同步:不再 believes / knows
    assert epi.believes(EXTRA, dead) is False
    assert epi.knows(EXTRA, dead) is False
