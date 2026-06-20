"""M0 引导:装配一个最小世界并跑通空回合。

闭环:构造 spawn 事件 → 写入账本 + 应用到 Canon → 跑一个空回合 →
从快照渲染世界。同时演示"账本回放 == 当前状态"这条核心不变量。

这是路线图 M0 的可交付演示;M1 会把"空回合"换成真正的 run_turn
(视角投影 → 生成 → 核对 → 落盘 → 出画面)。
"""
from __future__ import annotations

from dataclasses import dataclass

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.engine.clock import Clock
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.world import WorldState
from world_engine.store.jsonl_store import JsonlLedger

# 固定 id,让演示可复现(开发文档 §3.3 的 new_id 用于运行期随机生成)
LOC_SQUARE = "loc_square"
PLAYER_ID = "char_player"
NPC_ID = "char_blacksmith"


def build_demo_events() -> list[Event]:
    """一个地点、一个玩家、一个 NPC —— 全部以 spawn 事件表达(账本即真相)。"""
    square = Location(id=LOC_SQUARE, name="村口广场")

    player = Character(
        id=PLAYER_ID,
        name="无名旅人",
        persona=Persona(
            summary="一个初到此地的旅人,谨慎而好奇。",
            traits=["谨慎", "好奇"],
            speech_style="平实",
            values=["求真"],
        ),
        location_id=LOC_SQUARE,
        is_player=True,
    )

    blacksmith = Character(
        id=NPC_ID,
        name="铁匠老吴",
        persona=Persona(
            summary="守着祖传铁铺的老铁匠,寡言,护短。",
            traits=["寡言", "护短", "记仇"],
            speech_style="简短、带乡音",
            values=["手艺", "信义"],
        ),
        location_id=LOC_SQUARE,
    )

    return [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=square.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=player.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=blacksmith.model_dump()),
    ]


@dataclass
class World:
    """一局世界的运行期句柄。"""

    canon: MemoryCanon
    ledger: JsonlLedger
    clock: Clock
    player_id: str
    npc_id: str


def bootstrap_world(ledger_path: str | None = None) -> World:
    """装配世界:把 spawn 事件写入账本并应用到 Canon。"""
    ledger = JsonlLedger(path=ledger_path)
    canon = MemoryCanon()
    clock = Clock()

    events = build_demo_events()
    ledger.append(events)  # 先入账本(append-only)
    canon.apply(events)  # 再投影到当前状态

    return World(canon=canon, ledger=ledger, clock=clock, player_id=PLAYER_ID, npc_id=NPC_ID)


def render_world(state: WorldState, viewer_id: str) -> str:
    """M0 占位渲染:直接从全量状态描述。

    注意:这**尚未**做认知边界过滤 —— 那是 M1 的 epistemics.project 接手的事。
    M0 只为证明闭环可跑通。
    """
    viewer = state.characters.get(viewer_id)
    if viewer is None:
        return "(空无一物的世界)"
    here = viewer.location_id
    loc_name = state.locations[here].name if here in state.locations else "未知之地"
    others = [
        c.name
        for cid, c in state.characters.items()
        if cid != viewer_id and c.location_id == here
    ]
    lines = [f"【第 {state.turn} 回合】你是 {viewer.name},身处 {loc_name}。"]
    lines.append("在场的还有:" + ("、".join(others) if others else "无") + "。")
    return "\n".join(lines)


def run_empty_turn(world: World) -> str:
    """跑一个空回合:推进时钟,不产生任何事件,重新出画面。"""
    world.clock.tick()
    state = world.canon.snapshot()
    state.turn = world.clock.turn  # 空回合也让时钟体现在画面上
    return render_world(state, world.player_id)


def assert_ledger_matches_canon(world: World) -> None:
    """钉死核心不变量:账本回放出的状态 == Canon 当前状态。"""
    replayed = world.ledger.replay()
    current = world.canon.snapshot()
    # 比较全部实体(忽略 turn 计数器,因为空回合只动时钟不入账本)
    assert replayed.characters == current.characters, "账本回放与 Canon 的角色不一致!"
    assert replayed.locations == current.locations, "账本回放与 Canon 的地点不一致!"
    assert replayed.items == current.items, "账本回放与 Canon 的物品不一致!"
    # M0 演示路径不产生事实,这里 facts 两边恒为空;仍显式比一比,给未来加事实的改动兜底。
    assert replayed.facts == current.facts, "账本回放与 Canon 的事实(含 sealed)不一致!"


def main() -> None:
    world = bootstrap_world()
    print("=" * 48)
    print("世界引擎 · M0 骨架演示")
    print("=" * 48)
    print(render_world(world.canon.snapshot(), world.player_id))
    print("-" * 48)
    print("(推进一个空回合……)")
    print(run_empty_turn(world))
    print("-" * 48)
    assert_ledger_matches_canon(world)
    print("✓ 不变量校验通过:账本回放 == Canon 当前状态")
    print(f"✓ 账本事件数:{len(world.ledger)}")


if __name__ == "__main__":
    main()
