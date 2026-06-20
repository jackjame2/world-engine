"""命令行可玩闭环(M1)—— 见开发文档 §12。

装配世界与引擎,跑一个"玩家行动 → 生成 → 核对 → 出画面"的回合循环。
NPC 台词由配置好的 LLM 生成(默认 .env 里的 DeepSeek;未配置则离线 Stub)。

命令:
  look                  重看当前画面
  go <地点>             移动到相邻地点(地点名或 id)
  say <话>  /  <话>      对在场的人说话(NPC 会回应)
  give <物> <人>        把手里的东西给某人
  help                  帮助
  quit / exit           退出
"""
from __future__ import annotations

import sys

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.config.dotenv import load_dotenv
from world_engine.config.settings import load_llm_settings_from_env
from world_engine.director.director import SimpleDirector
from world_engine.engine.clock import Clock
from world_engine.engine.loop import Engine
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.genesis import ExpansionConfig, make_genesis
from world_engine.llm.factory import make_provider
from world_engine.llm.stub import StubProvider
from world_engine.schemas.entities import Character, Item, Location, Persona
from world_engine.schemas.events import Event, EventKind

# 固定 id,演示可复现
SQUARE, SMITHY = "loc_square", "loc_smithy"
PLAYER, SMITH, TRAITOR = "char_player", "char_blacksmith", "char_traitor"
COIN = "item_coin"


def build_playable_events() -> list[Event]:
    """两座相邻地点 + 玩家(持铜钱)+ 铁匠 + 一个 sealed 暗桩(永不现身)。"""
    square = Location(id=SQUARE, name="村口广场", connections=[SMITHY])
    smithy = Location(id=SMITHY, name="铁铺", connections=[SQUARE])
    player = Character(id=PLAYER, name="无名旅人",
                       persona=Persona(summary="初到此地的旅人", traits=["谨慎", "好奇"]),
                       location_id=SQUARE, inventory=[COIN], is_player=True)
    smith = Character(id=SMITH, name="铁匠老吴",
                      persona=Persona(summary="守着祖传铁铺的老铁匠,寡言、护短、记仇",
                                      traits=["寡言", "护短"], speech_style="简短、带乡音",
                                      values=["手艺", "信义"]),
                      location_id=SQUARE)
    traitor = Character(id=TRAITOR, name="潜伏的背叛者",
                        persona=Persona(summary="村里尚未揭示的背叛者"),
                        location_id=SQUARE, sealed=True)
    coin = Item(id=COIN, name="铜钱", holder_id=PLAYER)
    return [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=square.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=smithy.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=player.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=smith.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=traitor.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_ITEM, payload=coin.model_dump()),
    ]


def build_engine() -> Engine:
    canon = MemoryCanon.from_events(build_playable_events())
    epi = InMemoryEpistemics(canon)
    director = SimpleDirector(canon, PLAYER)
    load_dotenv()
    provider = make_provider(load_llm_settings_from_env())
    # M7 涌现式生成:玩家走进空场时,世界自发生成新人物登场(只在"无人之地"触发,
    # 不打扰预置好的村口广场)。真实模型 → LLMWorldsmith 即兴发明;离线 Stub →
    # StubWorldsmith 确定性人物,故离线也能演示"自发生成"。见 ADR 0012。
    protocol = "stub" if isinstance(provider, StubProvider) else "llm"
    genesis = make_genesis(provider=provider, config=ExpansionConfig(enabled=True), protocol=protocol)
    return Engine(canon, epi, director, provider, Clock(), PLAYER, genesis=genesis)


# ---- 名称解析 --------------------------------------------------------------

def _resolve(snap_dict, token: str) -> str | None:
    """解析到一个实体 id。sealed 实体一律不可寻址(玩家既看不见也不能对其下手)。

    优先精确名匹配,再退化到包含匹配;多个包含匹配时返回 None(歧义不臆测)。
    """
    def _ok(obj):
        return not getattr(obj, "sealed", False)

    if token in snap_dict and _ok(snap_dict[token]):
        return token
    exact = [eid for eid, o in snap_dict.items() if _ok(o) and getattr(o, "name", "") == token]
    if exact:
        return exact[0]
    contains = [eid for eid, o in snap_dict.items() if _ok(o) and token and token in getattr(o, "name", "")]
    return contains[0] if len(contains) == 1 else None


HELP = __doc__


def handle_command(engine: Engine, raw: str):
    """把一行命令翻译成 run_turn 调用,返回 (TurnResult | None, 提示信息)。"""
    snap = engine.canon.snapshot()
    parts = raw.strip().split(maxsplit=2)
    if not parts:
        return None, None
    cmd = parts[0].lower()

    if cmd in ("quit", "exit", "q"):
        return None, "__quit__"
    if cmd in ("help", "?"):
        return None, HELP
    if cmd == "look":
        return engine.run_turn([], None), None
    if cmd in ("go", "move", "走", "去") and len(parts) >= 2:
        dest = _resolve(snap.locations, parts[1])
        if dest is None:
            return None, f"没有叫「{parts[1]}」的地方。"
        ev = Event(turn=engine.clock.turn, kind=EventKind.MOVE, actor_id=PLAYER, payload={"to": dest})
        return engine.run_turn([ev], None), None
    if cmd == "give" and len(parts) >= 3:
        item = _resolve(snap.items, parts[1])
        who = _resolve(snap.characters, parts[2])
        if item is None or who is None:
            return None, "give 的物品或对象无法识别(或对方不在、身份隐藏)。"
        if who == PLAYER:
            return None, "不能把东西给自己。"
        ev = Event(turn=engine.clock.turn, kind=EventKind.GIVE, actor_id=PLAYER, payload={"item": item, "to": who})
        return engine.run_turn([ev], None), None
    if cmd == "say" and len(parts) >= 2:
        return engine.run_turn([], raw.split(maxsplit=1)[1]), None
    # 兜底:整行当作对话
    return engine.run_turn([], raw.strip()), None


def _print_result(result) -> None:
    if not result.accepted:
        print("  ✗ 这个动作不合规,被引擎挡下:")
        for v in result.violations:
            print(f"    · [{v.rule}] {v.reason}")
        print("  " + result.render.replace("\n", "\n  "))
        return
    print("  " + result.render.replace("\n", "\n  "))
    for name, line in result.npc_lines:
        print(f"  {name}:「{line}」")


def main() -> int:
    engine = build_engine()
    print("=" * 56)
    print("世界引擎 · M1 最小可玩闭环")
    print("=" * 56)
    print(f"(LLM: {engine.provider.__class__.__name__})  输入 help 看命令,quit 退出")
    print("-" * 56)
    print(engine.epi.project(PLAYER).render())
    print("-" * 56)

    while True:
        try:
            raw = input("> ")
        except EOFError:
            break
        if not raw.strip():
            continue
        try:
            result, msg = handle_command(engine, raw)
        except Exception as e:  # 兜底:任何意外都不该掀翻整局世界(in-memory,无持久化)
            print(f"  ⚠ 这一步出错了({e.__class__.__name__}: {e});世界状态已保留,请重试。")
            continue
        if msg == "__quit__":
            break
        if msg:
            print(msg)
        if result is not None:
            _print_result(result)
    print("再会。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
