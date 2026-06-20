"""M4 导演演示 —— 自包含、可复现,跑 ``python -m world_engine.director.demo``。

闭环:装配多 NPC 世界 → 导演逐回合编排(单写者事务)→ dramaturge 安排相遇 →
懒生成一条 sealed 秘密(玩家看不见)→ 择机 reveal(谁在场谁知道)→
全程校验"账本回放 == Canon 当前状态(含 sealed)"这条核心不变量。

注意:这是 M4 的**自包含**切片 —— 生成文字(§9 generation)、视角投影
(§4 epistemics)、核对(§7 validator)分别在 M1/M2 落地;本演示用结构化事件
直接表达导演的"意图",并用 ``public_facts`` 做"去 sealed"的最小投影占位。
"""
from __future__ import annotations

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.director.dramaturge import StoryThread
from world_engine.director.secrets import SecretConstraint
from world_engine.director.story_director import StoryDirector
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.world import WorldState

PLAYER = "char_player"


def _build_world() -> list[Event]:
    """一个广场连着客栈;玩家在广场,三个 NPC 在客栈。全部以 spawn 事件表达。"""
    square = Location(id="loc_square", name="村口广场", connections=["loc_inn"])
    inn = Location(id="loc_inn", name="醉仙客栈", connections=["loc_square"])

    def npc(cid: str, name: str, summary: str) -> Character:
        return Character(id=cid, name=name, persona=Persona(summary=summary), location_id="loc_inn")

    player = Character(
        id=PLAYER, name="无名旅人",
        persona=Persona(summary="初到此地的旅人,谨慎而好奇。"),
        location_id="loc_square", is_player=True,
    )
    return [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=square.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=inn.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=player.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=npc("char_wu", "铁匠老吴", "寡言护短的老铁匠。").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=npc("char_li", "货郎阿离", "走南闯北、消息灵通。").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=npc("char_zhao", "村正老赵", "德高望重的村正。").model_dump()),
    ]


def _names(canon: MemoryCanon, ids: list[str]) -> str:
    return "、".join(canon.character(i).name for i in ids) if ids else "无"


def _assert_invariant(d: StoryDirector) -> None:
    replayed: WorldState = d.ledger.replay()
    current: WorldState = d.canon.snapshot()
    assert replayed.characters == current.characters, "角色不一致!"
    assert replayed.facts == current.facts, "事实(含 sealed)不一致!"


def main() -> None:
    events = _build_world()
    canon = MemoryCanon.from_events(events)
    director = StoryDirector(canon=canon, player_id=PLAYER)
    director.ledger.append(events)  # 账本与 canon 同源

    # 作者只定主题:村里有一个背叛者,身份待定(导演来挑是谁)。
    director.add_secret_constraint(SecretConstraint(
        id="traitor", theme="村里有一个背叛者,身份待定",
        predicate="relation:betrays", object="loc_square",
    ))
    director.dramaturge.add_thread(StoryThread(id="suspicion", description="谁在暗中通敌?", tension=0.4))

    print("=" * 56)
    print("世界引擎 · M4 导演演示")
    print("=" * 56)
    print(f"玩家「{canon.character(PLAYER).name}」身处「广场」,客栈里另有三人。")
    print("-" * 56)

    # 跑三个回合,看 dramaturge 怎么把人一个个带上场。
    for turn in range(1, 4):
        txn = director.begin_turn(turn)
        onstage = director.activate(txn)
        committed = director.commit(txn)
        moved = [e.actor_id for e in committed if e.kind == EventKind.MOVE]
        print(f"【第 {turn} 回合】在场 NPC:{_names(canon, onstage)}"
              + (f"(本回合登场:{_names(canon, moved)})" if moved else "(无新登场)"))

    hot = director.dramaturge.hottest_thread()
    print("-" * 56)
    print(f"剧情线「谁在暗中通敌?」张力 = "
          f"{director.dramaturge.story.threads[0].tension:.2f}"
          + ("(已到该出重锤的火候)" if hot else ""))

    # 懒生成秘密:玩家(及作者)都看不到底牌。
    print("-" * 56)
    secret = director.generate_secret("traitor", turn=3)
    assert secret is not None
    print(f"导演已在暗处定下底牌(sealed):{secret.proposition.subject} {secret.proposition.predicate} "
          f"{secret.proposition.object}")
    print(f"  · 玩家公开视图里的事实数:{len(director.secrets.public_facts())}(看不到任何秘密)")
    print(f"  · 导演可读的 sealed 事实数:{len(director.secrets.sealed_facts())}")
    _assert_invariant(director)

    # 择机揭示:从此走标准认知传播(谁在场谁知道)。
    print("-" * 56)
    director.begin_turn(4)
    revealed = director.reveal(secret.id)
    ev = revealed[0]
    traitor = canon.character(secret.proposition.subject).name
    witnesses = _names(canon, ev.witnesses)
    print(f"第 4 回合,真相大白:「{traitor}」竟是背叛者!")
    print(f"  · 当场见证者:{witnesses}")
    print(f"  · 公开视图里的事实数:{len(director.secrets.public_facts())}(秘密已转为公开)")
    _assert_invariant(director)

    print("-" * 56)
    print("✓ 全程不变量校验通过:账本回放 == Canon 当前状态(含 sealed 分区)")
    print(f"✓ 账本事件总数:{len(director.ledger)}")
    if director.dropped_log:
        print(f"✓ 单写者冲突决议记录:{len(director.dropped_log)} 条")


if __name__ == "__main__":
    main()
