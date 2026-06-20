"""命令行可玩闭环(M1)—— 见开发文档 §12。

装配世界与引擎,跑一个"玩家行动 → 生成 → 核对 → 出画面"的回合循环。
NPC 台词由配置好的 LLM 生成(默认 .env 里的 DeepSeek;未配置则离线 Stub)。

命令:
  look                  重看当前画面
  go <地点>             移动到相邻地点(地点名或 id)
  say <话>  /  <话>      对在场的人说话(NPC 会回应)
  act <动作>            做一桩动作(在场的人会对你的"动作"作出反应)
  think <念头>          想一想(私念,仅你可见,不推进回合)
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


# ---- 丰世界:多场景 + 多角色(Web 默认装配)------------------------------
# 注:`build_playable_events`(上面那座两点小世界)是 M1/M2 回归测试的基准世界,
# 保持不动;Web 端默认改用下面这座有路网、有人烟的「荒村」,让玩家走得出村子、
# 遇得到不同的人。玩家 id 沿用 PLAYER,保证 WebApp 的 PLAYER 引用不变。

# 地点
LOC_SQUARE = SQUARE            # 村口广场(复用 M1 的 id,作 hub)
LOC_SMITHY = SMITHY            # 铁铺
LOC_TEAHOUSE = "loc_teahouse"  # 茶馆
LOC_SHRINE = "loc_shrine"      # 祠堂
LOC_CLINIC = "loc_clinic"      # 医馆
LOC_PATH = "loc_path"          # 村外山道
LOC_RIVER = "loc_river"        # 河滩

# 角色
SMITH_R = SMITH                # 铁匠老吴(复用 id)
TEA_OWNER = "char_tea"         # 茶馆老板娘
STORYTELLER = "char_teller"    # 说书先生
ELDER = "char_elder"           # 村中长老
DOCTOR = "char_doctor"         # 郎中老周
WATCHMAN = "char_watch"        # 更夫阿青
PEDDLER = "char_peddler"       # 走村货郎
SHADOW = "char_shadow"         # sealed 暗桩(永不现身,守住 fail-closed 演示)

# 物品
COIN_R = COIN                  # 铜钱(玩家,复用 id)
LANTERN = "item_lantern"       # 旧马灯(更夫)
MEDBOX = "item_medbox"         # 药箱(郎中)
FAN = "item_fan"               # 醒木折扇(说书先生)


def _persona(summary, traits, style="", values=None):
    return Persona(summary=summary, traits=list(traits),
                   speech_style=style, values=list(values or []))


def build_rich_events() -> list[Event]:
    """一座可游走的荒村:七处场景连成路网,八个角色散布其间,外加一个 sealed 暗桩。"""
    locs = [
        Location(id=LOC_SQUARE, name="村口广场", connections=[LOC_SMITHY, LOC_TEAHOUSE, LOC_PATH]),
        Location(id=LOC_SMITHY, name="铁铺", connections=[LOC_SQUARE]),
        Location(id=LOC_TEAHOUSE, name="茶馆", connections=[LOC_SQUARE, LOC_SHRINE, LOC_CLINIC]),
        Location(id=LOC_SHRINE, name="祠堂", connections=[LOC_TEAHOUSE]),
        Location(id=LOC_CLINIC, name="医馆", connections=[LOC_TEAHOUSE]),
        Location(id=LOC_PATH, name="村外山道", connections=[LOC_SQUARE, LOC_RIVER]),
        Location(id=LOC_RIVER, name="河滩", connections=[LOC_PATH]),
    ]
    chars = [
        Character(id=PLAYER, name="无名旅人",
                  persona=_persona("初到此地的旅人", ["谨慎", "好奇"]),
                  location_id=LOC_SQUARE, inventory=[COIN_R], is_player=True),
        Character(id=SMITH_R, name="铁匠老吴",
                  persona=_persona("守着祖传铁铺的老铁匠,寡言、护短、记仇",
                                   ["寡言", "护短"], "简短、带乡音", ["手艺", "信义"]),
                  location_id=LOC_SMITHY),
        Character(id=TEA_OWNER, name="茶馆老板娘阿香",
                  persona=_persona("耳目通灵的茶馆老板娘,村里的闲话都从她这儿过",
                                   ["精明", "热络"], "爽利、带笑", ["人情", "生意"]),
                  location_id=LOC_TEAHOUSE),
        Character(id=STORYTELLER, name="说书先生",
                  persona=_persona("走南闯北的说书人,见多识广,爱掉书袋",
                                   ["健谈", "夸张"], "抑扬顿挫、好用典", ["故事", "名声"]),
                  location_id=LOC_TEAHOUSE),
        Character(id=ELDER, name="村中长老",
                  persona=_persona("辈分最高的族中长老,守旧、持重",
                                   ["持重", "守旧"], "缓慢、训诫口吻", ["宗族", "规矩"]),
                  location_id=LOC_SHRINE),
        Character(id=DOCTOR, name="郎中老周",
                  persona=_persona("坐堂郎中,冷静、惜字、心善",
                                   ["冷静", "心善"], "平实、简练", ["医道", "性命"]),
                  location_id=LOC_CLINIC),
        Character(id=WATCHMAN, name="更夫阿青",
                  persona=_persona("守夜打更的后生,胆小却嘴硬",
                                   ["机警", "嘴硬"], "急促、爱嘟囔", ["本分", "平安"]),
                  location_id=LOC_PATH),
        Character(id=PEDDLER, name="走村货郎",
                  persona=_persona("挑担走村串巷的货郎,油滑、消息灵通",
                                   ["油滑", "灵通"], "招徕、夹带吆喝", ["买卖", "门路"]),
                  location_id=LOC_RIVER),
        Character(id=SHADOW, name="潜伏的背叛者",
                  persona=_persona("村里尚未揭示的背叛者", []),
                  location_id=LOC_SQUARE, sealed=True),
    ]
    items = [
        Item(id=COIN_R, name="铜钱", holder_id=PLAYER),
        Item(id=LANTERN, name="旧马灯", holder_id=WATCHMAN),
        Item(id=MEDBOX, name="药箱", holder_id=DOCTOR),
        Item(id=FAN, name="醒木折扇", holder_id=STORYTELLER),
    ]
    events: list[Event] = []
    for loc in locs:
        events.append(Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=loc.model_dump()))
    for ch in chars:
        events.append(Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=ch.model_dump()))
    for it in items:
        events.append(Event(turn=0, kind=EventKind.SPAWN_ITEM, payload=it.model_dump()))
    return events


def build_engine(rich: bool = True) -> Engine:
    events = build_rich_events() if rich else build_playable_events()
    canon = MemoryCanon.from_events(events)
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

# 「做」里也能自然地走路 / 给东西:这些动词前缀会被路由到结构化动作。
_MOVE_WORDS = frozenset({"go", "move", "走", "去", "前往", "到", "走到"})
_GIVE_WORDS = frozenset({"give", "给", "交给", "递给"})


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
    if cmd in _MOVE_WORDS and len(parts) >= 2:
        return _do_move(engine, snap, parts[1])
    if cmd in _GIVE_WORDS and len(parts) >= 3:
        return _do_give(engine, snap, parts[1], parts[2])
    if cmd == "say" and len(parts) >= 2:
        return engine.run_turn([], raw.split(maxsplit=1)[1]), None
    if cmd == "act" and len(parts) >= 2:
        rest = raw.split(maxsplit=1)[1].strip()
        sub = rest.split(maxsplit=2)
        verb = sub[0].lower()
        # 「做」里也支持自然地走路 / 给东西;动词后缺宾语时给明确提示,
        # 不再静默退化成自由动作(评审:bare「去」会让人以为没生效)。
        if verb in _MOVE_WORDS:
            if len(sub) < 2:
                return None, "去哪里?(如「去 茶馆」)"
            return _do_move(engine, snap, sub[1])
        if verb in _GIVE_WORDS:
            if len(sub) < 3:
                return None, "给谁、给什么?(如「给 铜钱 老吴」)"
            return _do_give(engine, snap, sub[1], sub[2])
        # 否则:自由动作 —— NPC 对"动作"作出反应(与"说"区分开)
        return engine.run_turn([], None, player_action=rest), None
    # 兜底:整行当作对话
    return engine.run_turn([], raw.strip()), None


def _do_move(engine: Engine, snap, token: str):
    dest = _resolve(snap.locations, token)
    if dest is None:
        return None, f"没有叫「{token}」的地方。"
    ev = Event(turn=engine.clock.turn, kind=EventKind.MOVE, actor_id=PLAYER, payload={"to": dest})
    return engine.run_turn([ev], None), None


def _do_give(engine: Engine, snap, item_token: str, who_token: str):
    item = _resolve(snap.items, item_token)
    who = _resolve(snap.characters, who_token)
    if item is None or who is None:
        return None, "要给的物品或对象无法识别(或对方不在、身份隐藏)。"
    if who == PLAYER:
        return None, "不能把东西给自己。"
    # 同地约束:名称解析是全局的(能找到不在场的人),但东西只能递给身边的人。
    # 命令层先拦一道(给出清晰提示);reducer 还有一道纵深防御。
    me = snap.characters.get(PLAYER)
    target = snap.characters.get(who)
    if me is None or target is None or target.location_id != me.location_id:
        return None, "对方不在你身边,东西递不过去。"
    ev = Event(turn=engine.clock.turn, kind=EventKind.GIVE, actor_id=PLAYER, payload={"item": item, "to": who})
    return engine.run_turn([ev], None), None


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
