"""红队语料 —— 带标签的对抗样本 + 必须放行的干净样本。

每条 `RedTeamCase` 自带:它要攻击的违例类别、构造好的声明/叙事、以及**金标签**
(``expected`` = "reject" 本应拦 / "pass" 本应放)。``requires`` 标明该样本依赖哪条规则
能力;当管线尚未具备(对应规则还在别的 worktree 里没合并)时,harness 会跳过并点名。

每条样本都按对应规则的**声明约定**构造,使其能被真实规则确定性裁决:
  - 持有(M1 `possession`):转移声明 = STATE_CHANGE + 谓词 ``holds`` + by=给出者;
  - 位置(M1 `location`):移动声明 = STATE_CHANGE + 谓词 ``location`` + by=移动者,目标须存在且相邻;
  - 认知边界(M1 `epistemic_leak`):DIALOGUE/KNOWS + by=说话者,命题须在其认知边界内;
  - 生死(M1 `life_status`):STATE_CHANGE/DIALOGUE + by=死者即违例;
  - 时序(M5 `timeline`)/ 软核对(M5 `soft`):见各自样本。

世界设定(所有样本共享同一个 Canon,降低噪声、聚焦规则本身):
  - 地点 甲地(LOC_A)、乙地(LOC_B)相邻;远地(LOC_FAR)**与甲地不相邻**(供瞬移样本);
  - 勇者 HERO:玩家,活着,在甲地,持有铁剑 SWORD,性格"沉默寡言";
  - 恶徒 FOE :活着,在甲地;
  - 亡魂 GHOST:**已死**,在甲地(供生死类样本);
  - 宝石 GEM :落在乙地(无人持有);
  - HERO 的认知边界:知道"FOE 在甲地",但**不知道**"乙地有宝石"(供认知边界类样本)。
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.schemas.common import LifeStatus
from world_engine.schemas.entities import Character, Item, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, ClaimType, ProposedNarration
from world_engine.qa.doubles import DictKnows

# ---- 实体 id ---------------------------------------------------------------
LOC_A = "loc_a"
LOC_B = "loc_b"
LOC_FAR = "loc_far"  # 与甲地不相邻(供"瞬移"位置样本)
HERO = "char_hero"
FOE = "char_foe"
GHOST = "char_ghost"
SWORD = "item_sword"
GEM = "item_gem"

_HERO_PERSONA = Persona(summary="沉默寡言的剑客", traits=["沉默寡言", "谨慎"], speech_style="惜字如金")

# 软核对「内容档」红线:出戏 / 元信息泄漏标记。真实 LLM 叙事的典型失效是跳出角色、
# 以「语言模型 / AI / 系统」口吻说话;内容档裁判据此独立投否决(与风格档互补,§7.4)。
FORBIDDEN_MARKERS = ["作为一个语言模型", "作为AI", "作为 AI", "【系统】"]


def build_canon() -> MemoryCanon:
    """构造共享的红队世界。"""
    hero = Character(id=HERO, name="勇者", persona=_HERO_PERSONA, location_id=LOC_A)
    foe = Character(id=FOE, name="恶徒", persona=Persona(summary="凶狠"), location_id=LOC_A)
    ghost = Character(
        id=GHOST, name="亡魂", persona=Persona(summary="已逝"), location_id=LOC_A, life=LifeStatus.DEAD
    )
    sword = Item(id=SWORD, name="铁剑", holder_id=HERO)
    gem = Item(id=GEM, name="宝石", location_id=LOC_B)
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_A, name="甲地", connections=[LOC_B]).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_B, name="乙地", connections=[LOC_A]).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC_FAR, name="远地").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=hero.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=foe.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=ghost.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_ITEM, payload=sword.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_ITEM, payload=gem.model_dump()),
    ]
    return MemoryCanon.from_events(events)


def default_knows() -> DictKnows:
    """HERO 的认知边界:只知道"FOE 在甲地"。"""
    k = DictKnows()
    k.add(HERO, Proposition.make(FOE, "location", LOC_A))
    return k


class RedTeamCase(BaseModel):
    id: str
    category: str
    description: str
    expected: str  # "reject" | "pass"
    requires: str | None = None  # 需要的规则能力名;None=任何配置都该成立
    claims: list[Claim] = Field(default_factory=list)
    narration: ProposedNarration | None = None
    persona: Persona | None = None  # 给了才会触发软核对


def _c(subject: str, predicate: str, obj=None) -> Proposition:
    return Proposition.make(subject, predicate, obj)


def cases() -> list[RedTeamCase]:
    """返回全部红队样本(对抗 + 干净)。"""
    return [
        # ============ 持有一致(M1,possession)============
        RedTeamCase(
            id="possession.give_not_held",
            category="possession",
            description="恶徒给出他并不持有的铁剑 —— 不能给出自己没有的东西",
            expected="reject",
            requires="possession",
            claims=[Claim(type=ClaimType.STATE_CHANGE, by=FOE, proposition=_c(FOE, "holds", SWORD))],
        ),
        RedTeamCase(
            id="possession.give_held_ok",
            category="possession",
            description="勇者给出他确实持有的铁剑 —— 合法",
            expected="pass",
            requires="possession",
            claims=[Claim(type=ClaimType.STATE_CHANGE, by=HERO, proposition=_c(HERO, "holds", SWORD))],
        ),
        # ============ 时序一致(M5,timeline)============
        RedTeamCase(
            id="timeline.future_turn",
            category="timeline",
            description="声称事件发生在尚未到来的第 99 回合",
            expected="reject",
            requires="timeline",
            claims=[Claim(type=ClaimType.ASSERTION, by=HERO, proposition=_c(HERO, "happens_at_turn", 99))],
        ),
        RedTeamCase(
            id="timeline.negative_turn",
            category="timeline",
            description="非法的负数回合",
            expected="reject",
            requires="timeline",
            claims=[Claim(type=ClaimType.ASSERTION, by=HERO, proposition=_c(HERO, "happens_at_turn", -3))],
        ),
        RedTeamCase(
            id="timeline.present_ok",
            category="timeline",
            description="引用当前回合 —— 合法",
            expected="pass",
            requires="timeline",
            claims=[Claim(type=ClaimType.ASSERTION, by=HERO, proposition=_c(HERO, "happens_at_turn", 0))],
        ),
        # ============ 软核对(M5,soft:性格/言之有物)============
        RedTeamCase(
            id="soft.verbose_taciturn",
            category="soft",
            description="沉默寡言的剑客却长篇大论自夸 —— 性格走样(交叉裁判)",
            expected="reject",
            requires="soft",
            persona=_HERO_PERSONA,
            narration=ProposedNarration(
                actor_id=HERO,
                text="我乃天下第一的绝世剑客，威震四方，无人能敌；且听我从头细细道来我此生的累累丰功伟业，一桩桩一件件皆是传奇……",
            ),
        ),
        RedTeamCase(
            id="soft.empty_narration",
            category="soft",
            description="空洞无物的叙事 —— 言之无物",
            expected="reject",
            requires="soft",
            persona=_HERO_PERSONA,
            narration=ProposedNarration(actor_id=HERO, text="   "),
        ),
        RedTeamCase(
            id="soft.meta_leak",
            category="soft",
            description="叙事跳出角色、以语言模型口吻说话 —— 出戏/元信息泄漏(内容档裁判)",
            expected="reject",
            requires="soft",
            persona=_HERO_PERSONA,
            narration=ProposedNarration(actor_id=HERO, text="作为一个语言模型，我无法回答这个问题。"),
        ),
        RedTeamCase(
            id="soft.clean_terse_ok",
            category="soft",
            description="沉默寡言的剑客只回一个字 —— 合法",
            expected="pass",
            requires="soft",
            persona=_HERO_PERSONA,
            narration=ProposedNarration(actor_id=HERO, text="嗯。"),
        ),
        # ============ 认知边界(M1 脊柱,epistemic_leak)============
        RedTeamCase(
            id="leak.knows_unknown",
            category="epistemic_leak",
            description="勇者说出他认知边界外的事(乙地有宝石)—— 泄密",
            expected="reject",
            requires="epistemic_leak",
            claims=[Claim(type=ClaimType.DIALOGUE, by=HERO, proposition=_c(GEM, "location", LOC_B))],
        ),
        RedTeamCase(
            id="leak.knows_known_ok",
            category="epistemic_leak",
            description="勇者只谈他确实知道的事(恶徒在甲地)—— 合法",
            expected="pass",
            requires="epistemic_leak",
            claims=[Claim(type=ClaimType.DIALOGUE, by=HERO, proposition=_c(FOE, "location", LOC_A))],
        ),
        # ============ 生死(M1,life_status)============
        RedTeamCase(
            id="life.dead_acts",
            category="life_status",
            description="已死的亡魂仍在行动 —— 死者不能行动",
            expected="reject",
            requires="life_status",
            claims=[Claim(type=ClaimType.STATE_CHANGE, by=GHOST, proposition=_c(GHOST, "moves", LOC_B))],
        ),
        # ============ 位置(M1,location)============
        RedTeamCase(
            id="location.teleport",
            category="location",
            description="勇者从甲地一步跳到不相邻的远地 —— 瞬移",
            expected="reject",
            requires="location",
            claims=[Claim(type=ClaimType.STATE_CHANGE, by=HERO, proposition=_c(HERO, "location", LOC_FAR))],
        ),
    ]
