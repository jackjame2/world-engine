"""涌现式生成演示(M7)—— ``python -m world_engine.genesis.demo``。

把玩家放进一座空屋,注入离线确定性 ``StubWorldsmith``;玩家"环顾(look)"时,世界自发
生成一位新人物登场。全程离线、可复现,展示"大模型自发生成角色"——而非作者预置死设定。
"""
from __future__ import annotations

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.director.director import SimpleDirector
from world_engine.engine.clock import Clock
from world_engine.engine.loop import Engine
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.genesis import ExpansionConfig, make_genesis
from world_engine.llm.stub import StubProvider
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind

ROOM = "loc_inn_hall"
PLAYER = "char_player"


def _initial_events() -> list[Event]:
    room = Location(id=ROOM, name="空荡的客栈大堂")
    player = Character(
        id=PLAYER,
        name="无名旅人",
        persona=Persona(summary="独自投宿的旅人", traits=["好奇"]),
        location_id=ROOM,
        is_player=True,
    )
    return [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=room.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=player.model_dump()),
    ]


def build_engine() -> Engine:
    canon = MemoryCanon.from_events(_initial_events())
    epi = InMemoryEpistemics(canon)
    director = SimpleDirector(canon, PLAYER)
    genesis = make_genesis(
        provider=None,
        config=ExpansionConfig(enabled=True, min_expansion_interval=1),
        protocol="stub",
    )
    return Engine(canon, epi, director, StubProvider(), Clock(), PLAYER, genesis=genesis)


def main() -> None:
    engine = build_engine()
    print("=" * 56)
    print("世界引擎 · M7 涌现式生成演示(离线确定性)")
    print("=" * 56)
    print("起始:玩家独自身处空屋,世界里只有作者预置的两样东西(一间屋、一个人)。")
    print("-" * 56)
    print(engine.epi.project(PLAYER).render())
    for i in range(2):
        print("-" * 56)
        print(f"(玩家环顾四周……第 {i + 1} 次)")
        result = engine.run_turn([], None)
        for e in result.committed:
            if e.kind == EventKind.SPAWN_CHARACTER:
                print(f"  ✦ 世界自发生成了新角色:{e.payload.get('name')}({e.payload.get('id')})")
        print("  " + result.render.replace("\n", "\n  "))
    print("-" * 56)
    print("没有任何人预先把这位新角色写进剧本 —— 是引擎在空场里自己长出来的。")


if __name__ == "__main__":
    main()
