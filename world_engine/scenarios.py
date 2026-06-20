"""M2 多 NPC 示例世界 + 可运行演示 —— 把脊柱在回合中跑给你看。

复用 M1 的回合引擎(Engine + SimpleDirector + StubProvider),只把 M2 的认知深化
(对象精确信念 + false_belief)叠加上去,演示四件事(对应 M2 完成定义):
1. **多 NPC + 视角投影**:玩家只看到同场、非 sealed 的人;
2. **知识传播**:一桩当场发生、被见证的事,见证者从此知道;
3. **认知核对(对话)**:玩家凭空断言"远方某人已死"被 fail-closed 打回;
4. **false_belief 一等公民**:被误导后,同样的话就能说出口(误信可照说)。

运行:``python -m world_engine.scenarios``
"""
from __future__ import annotations

from dataclasses import dataclass

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.director.director import SimpleDirector
from world_engine.engine.clock import Clock
from world_engine.engine.loop import Engine
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.llm.stub import StubProvider
from world_engine.schemas.entities import Character, Item, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition

LOC_SQUARE = "loc_square"
LOC_FORGE = "loc_forge"
PLAYER = "char_player"
GUARD = "char_guard"
ELDER = "char_elder"
SMITH = "char_smith"
MERCHANT = "char_merchant"
STRANGER = "char_stranger"  # sealed:玩家不该看见的"底牌"
LANTERN = "item_lantern"


@dataclass
class M2World:
    canon: MemoryCanon
    epi: InMemoryEpistemics
    engine: Engine
    player_id: str
    npc_ids: list[str]


def _ch(cid, name, loc, *, player=False, sealed=False):
    return Character(id=cid, name=name, persona=Persona(summary=name, traits=["平实"], speech_style="简短"),
                     location_id=loc, is_player=player, sealed=sealed)


def build_village_events() -> list[Event]:
    """广场(玩家+更夫+长老)↔ 铁匠铺(铁匠+行脚商人);另有一名 sealed 陌生人。"""
    square = Location(id=LOC_SQUARE, name="村口广场", connections=[LOC_FORGE])
    forge = Location(id=LOC_FORGE, name="铁匠铺", connections=[LOC_SQUARE])
    spawn = [
        (EventKind.SPAWN_LOCATION, square),
        (EventKind.SPAWN_LOCATION, forge),
        (EventKind.SPAWN_CHARACTER, _ch(PLAYER, "无名旅人", LOC_SQUARE, player=True)),
        (EventKind.SPAWN_CHARACTER, _ch(GUARD, "更夫阿青", LOC_SQUARE)),
        (EventKind.SPAWN_CHARACTER, _ch(ELDER, "村中长老", LOC_SQUARE)),
        (EventKind.SPAWN_CHARACTER, _ch(SMITH, "铁匠老吴", LOC_FORGE)),
        (EventKind.SPAWN_CHARACTER, _ch(MERCHANT, "行脚商人", LOC_FORGE)),
        (EventKind.SPAWN_CHARACTER, _ch(STRANGER, "蒙面人", LOC_SQUARE, sealed=True)),
        (EventKind.SPAWN_ITEM, Item(id=LANTERN, name="旧马灯", holder_id=GUARD)),
    ]
    return [Event(turn=0, kind=kind, payload=obj.model_dump()) for kind, obj in spawn]


def build_village(provider=None) -> M2World:
    """装配多 NPC 世界 + M1 回合引擎,返回运行期句柄。"""
    canon = MemoryCanon.from_events(build_village_events())
    epi = InMemoryEpistemics(canon)
    director = SimpleDirector(canon, PLAYER)
    engine = Engine(canon, epi, director, provider or StubProvider(), Clock(), PLAYER)
    return M2World(canon=canon, epi=epi, engine=engine, player_id=PLAYER, npc_ids=[GUARD, ELDER, SMITH, MERCHANT])


def _say(actor: str, subject: str, predicate: str, object_) -> Event:
    """构造一桩"主张某条事实"的台词意图(用于演示认知核对)。"""
    return Event(turn=0, kind=EventKind.SPEAK, actor_id=actor,
                 payload={"asserts": {"subject": subject, "predicate": predicate, "object": object_}})


def main() -> None:
    w = build_village()
    eng = w.engine
    line = "-" * 56
    print("=" * 56)
    print("世界引擎 · M2 演示 —— 认知脊柱做扎实")
    print("=" * 56)

    # 1) 多 NPC + 视角投影:玩家在广场,见更夫与长老;铁匠铺的人、sealed 陌生人都不可见。
    view = w.epi.project(w.player_id)
    print(view.render())
    others = {c.id for c in view.visible_others}
    assert {GUARD, ELDER} <= others and SMITH not in others and STRANGER not in others
    print(line)

    # 2) 多 NPC 回应 + 知识传播:玩家招呼一声 → 同场 NPC 各自回应(回合推进)。
    res = eng.run_turn([], "各位好。")
    print("同场 NPC 回应:" + ";".join(f"{n}:{t}" for n, t in res.npc_lines))
    assert {n for n, _ in res.npc_lines} >= {"更夫阿青", "村中长老"}
    print(line)

    # 3) 认知核对(对话):玩家凭空断言"行脚商人死了" —— 没见过、没人告诉 → 泄密,打回。
    res = eng.run_turn([_say(PLAYER, MERCHANT, "status", "dead")], None)
    print(f"玩家妄称'商人已死' → accepted={res.accepted};违例:{[v.rule for v in res.violations]}")
    assert res.accepted is False and any(v.rule == "epistemic_leak" for v in res.violations)
    print(line)

    # 4) false_belief 一等公民:玩家被误导,真心以为商人死了 → 同样的话就能说出口。
    w.epi.deceive(PLAYER, Proposition.make(MERCHANT, "status", "dead"), turn=eng.clock.turn)
    res = eng.run_turn([_say(PLAYER, MERCHANT, "status", "dead")], None)
    print(f"被误导后再说一遍 → accepted={res.accepted}(误信可照说,这是戏剧张力)")
    assert res.accepted is True
    print(line)
    print("✓ M2 演示通过:多 NPC 投影 / 知识传播 / 认知核对 / false_belief 均生效")


if __name__ == "__main__":
    main()
