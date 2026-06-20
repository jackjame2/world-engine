"""M7:经 Engine.run_turn 的端到端涌现 —— 落盘 / 投影 / 认知 / 不变量 / 回归护栏。见 ADR 0012。"""
from __future__ import annotations

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.director.director import SimpleDirector
from world_engine.engine.clock import Clock
from world_engine.engine.loop import Engine
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.genesis import ExpansionConfig, make_genesis
from world_engine.genesis.claims import claims_from_spawn
from world_engine.llm.stub import StubProvider
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.world import WorldState

ROOM = "loc_room"
PLAYER = "char_player"


def _initial():
    return [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=ROOM, name="空屋").model_dump()),
        Event(
            turn=0,
            kind=EventKind.SPAWN_CHARACTER,
            payload=Character(id=PLAYER, name="旅人", persona=Persona(summary="x"), location_id=ROOM, is_player=True).model_dump(),
        ),
    ]


def _engine(initial, genesis):
    canon = MemoryCanon.from_events(initial)
    epi = InMemoryEpistemics(canon)
    director = SimpleDirector(canon, PLAYER)
    return Engine(canon, epi, director, StubProvider(), Clock(), PLAYER, genesis=genesis), canon, epi


def _genesis():
    return make_genesis(config=ExpansionConfig(enabled=True, min_expansion_interval=1), protocol="stub")


def test_emergent_spawn_appears_and_is_known():
    engine, canon, epi = _engine(_initial(), _genesis())
    result = engine.run_turn([], None)
    spawns = [e for e in result.committed if e.kind == EventKind.SPAWN_CHARACTER]
    assert len(spawns) == 1
    new_id = spawns[0].payload["id"]
    # 玩家投影里出现新角色;玩家"知道"它就在此地(经 PERCEIVE 知识桥)。
    view = epi.project(PLAYER)
    assert any(o.id == new_id for o in view.visible_others)
    assert epi.knows(PLAYER, Proposition.make(new_id, "location", ROOM))


def test_ledger_replay_equals_canon():
    initial = _initial()
    engine, canon, _ = _engine(initial, _genesis())
    committed = []
    for _ in range(3):
        committed += engine.run_turn([], None).committed
    replayed = WorldState.replay(initial + committed)
    snap = canon.snapshot()
    assert replayed.characters == snap.characters
    assert replayed.locations == snap.locations
    assert replayed.items == snap.items


def test_genesis_none_is_byte_identical():
    e_off, _, _ = _engine(_initial(), None)
    e_dis, _, _ = _engine(_initial(), make_genesis(config=ExpansionConfig(enabled=False), protocol="stub"))
    r_off = e_off.run_turn([], None)
    r_dis = e_dis.run_turn([], None)
    assert r_off.render == r_dis.render
    assert r_off.committed == r_dis.committed == []


def test_rejected_spawn_not_committed():
    genesis = _genesis()
    engine, canon, _ = _engine(_initial(), genesis)
    # 篡改 worldsmith,使其生成的角色撞既有玩家 id → GenesisRule G1 拒 → 不落盘。
    real = genesis.worldsmith.propose

    def bad(req, c=None):
        prop = real(req, c)
        if prop is not None:
            prop.events[0].payload["id"] = PLAYER
            prop.claims = claims_from_spawn(prop.events)
        return prop

    genesis.worldsmith.propose = bad
    result = engine.run_turn([], None)
    assert not [e for e in result.committed if e.kind == EventKind.SPAWN_CHARACTER]


def test_move_then_look_spawns_at_new_location():
    """走进空场 → 下一回合"环顾"才在**新位置**自发涌现(决策评估的是已落盘的位置,fail-closed)。"""
    A, B, NPC = "loc_a", "loc_b", "char_npc"
    initial = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=A, name="甲", connections=[B]).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=B, name="乙", connections=[A]).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=Character(id=PLAYER, name="旅人", persona=Persona(summary="x"), location_id=A, is_player=True).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=Character(id=NPC, name="守门人", persona=Persona(summary="x"), location_id=A).model_dump()),
    ]
    engine, canon, _ = _engine(initial, _genesis())
    # 第 1 回合:玩家从有人的甲移动到空的乙。本回合不该涌现(甲有 NPC 在场挡住,且决策看的是移动前位置)。
    move = Event(turn=0, kind=EventKind.MOVE, actor_id=PLAYER, payload={"to": B})
    r1 = engine.run_turn([move], None)
    assert not [e for e in r1.committed if e.kind == EventKind.SPAWN_CHARACTER]
    assert canon.snapshot().characters[PLAYER].location_id == B
    # 第 2 回合:玩家在空的乙"环顾" → 自发涌现,且落点是新位置乙(不是甲)。
    r2 = engine.run_turn([], None)
    spawns = [e for e in r2.committed if e.kind == EventKind.SPAWN_CHARACTER]
    assert len(spawns) == 1 and spawns[0].payload["location_id"] == B


def test_min_expansion_interval_blocks_then_resumes_across_turns():
    """间隔闸经真实 run_turn 端到端生效:涌现后被间隔卡住数回合,届满再次涌现。"""
    A, B = "loc_a", "loc_b"
    initial = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=A, name="甲", connections=[B]).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=B, name="乙", connections=[A]).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=Character(id=PLAYER, name="旅人", persona=Persona(summary="x"), location_id=A, is_player=True).model_dump()),
    ]
    genesis = make_genesis(config=ExpansionConfig(enabled=True, min_expansion_interval=3, max_population=10), protocol="stub")
    engine, canon, _ = _engine(initial, genesis)

    def _spawns(result):
        return [e for e in result.committed if e.kind == EventKind.SPAWN_CHARACTER]

    # t0:空场甲 → 涌现 S0。
    assert len(_spawns(engine.run_turn([], None))) == 1
    assert genesis.policy._last_expansion_turn == 0 and genesis.policy._total_spawned == 1
    # t1:移动到空场乙(甲此刻有 S0 在场,本回合不涌现)。
    engine.run_turn([Event(turn=0, kind=EventKind.MOVE, actor_id=PLAYER, payload={"to": B})], None)
    # t2:乙空场但间隔未届(2-0 < 3)→ 不涌现。
    assert _spawns(engine.run_turn([], None)) == []
    # t3:间隔届满(3-0 >= 3)→ 再次涌现。
    assert len(_spawns(engine.run_turn([], None))) == 1
    assert genesis.policy._total_spawned == 2


def test_sealed_spawn_never_projects():
    """sealed 涌现实体绝不进玩家投影、绝不被 knows(第三铁律)。"""
    engine, canon, epi = _engine(_initial(), _genesis())
    # 直接走 worldsmith + 单写者落一个 sealed 涌现,验证防火墙(绕过 policy 的"恒非 sealed")。
    from world_engine.genesis.base import GenesisRequest

    req = GenesisRequest(
        turn=0,
        trigger="test",
        kind=EventKind.SPAWN_CHARACTER.value,
        anchor_location_id=ROOM,
        witnesses=[],
        seed="x",
        sealed=True,
    )
    from world_engine.genesis.claims import character_debut_events
    from world_engine.schemas.entities import Character as Ch
    from world_engine.schemas.entities import Persona as Ps

    ch = Ch(id="char_secret", name="影", persona=Ps(summary="x"), location_id=ROOM, sealed=True)
    canon.apply(character_debut_events(req, ch))
    view = epi.project(PLAYER)
    assert all(o.id != "char_secret" for o in view.visible_others)
    assert not epi.knows(PLAYER, Proposition.make("char_secret", "location", ROOM))
