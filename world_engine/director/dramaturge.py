"""剧情推进(dramaturge)—— 见开发文档 §6.2。

随机相遇与剧情不能放任自流(要么乱成一团,要么全是没营养的闲聊)。导演在后台,
基于**故事状态**(节奏、张力)悄悄决定:这回合要不要安排一次相遇、给哪条线加张力。

设计取舍:**决策核心保持确定性**(不掷骰、不调 LLM),从而可单测、可回归;
LLM 只在 §9 generation 那层负责把"安排好的相遇"写成文字。导演只决定"发生什么",
不决定"怎么描述"。导演的提议**同样要过 §7 核对**(本模块只产出意图事件,落盘前
仍由 validator/单写者事务把关)。
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from world_engine.canon.base import Canon
from world_engine.schemas.common import LifeStatus
from world_engine.schemas.events import Event, EventKind

# 让首回合即可触发相遇的"很久以前"哨兵。
_LONG_AGO = -(10**9)


class DramaturgeConfig(BaseModel):
    """剧情推进的可调旋钮(开发文档 §13.4:节奏太狠像被牵着走,太松又散)。"""

    encounter_interval: int = 2  # 两次"主动安排相遇"之间至少隔几回合
    max_onstage: int = 3  # 同一回合玩家场上最多几个 NPC(含已在场)
    tension_step: float = 0.2  # 每回合给一条未结线程加多少张力
    tension_threshold: float = 0.8  # 张力越过此阈值,线程进入"该出一记重锤"的候选


class StoryThread(BaseModel):
    """一条剧情线(悬念 / 未收的线)。张力是导演排布节奏的依据。"""

    id: str
    description: str
    tension: float = 0.0  # 0..1
    resolved: bool = False


class StoryState(BaseModel):
    """导演的故事状态(后台维护,玩家看不见)。"""

    threads: list[StoryThread] = Field(default_factory=list)
    last_encounter_turn: int = _LONG_AGO
    last_onstage: dict[str, int] = Field(default_factory=dict)  # NPC → 最近一次在场回合
    stalled_actors: dict[str, int] = Field(default_factory=dict)  # NPC → 最近一次 STALL 回合


class Dramaturge:
    """剧情推进引擎。被 ``StoryDirector.activate`` 调用。"""

    def __init__(self, config: DramaturgeConfig | None = None) -> None:
        self.config = config if config is not None else DramaturgeConfig()
        self.story = StoryState()

    # ---- 线程管理 ----------------------------------------------------------

    def add_thread(self, thread: StoryThread) -> None:
        self.story.threads.append(thread)

    def resolve_thread(self, thread_id: str) -> None:
        for t in self.story.threads:
            if t.id == thread_id:
                t.resolved = True

    def hottest_thread(self) -> StoryThread | None:
        """张力最高的未结线程(过阈值即"该出重锤");无则 None。"""
        live = [t for t in self.story.threads if not t.resolved]
        if not live:
            return None
        hot = max(live, key=lambda t: t.tension)
        return hot if hot.tension >= self.config.tension_threshold else None

    def note_stall(self, actor_id: str, turn: int) -> None:
        """记录某角色本回合被核对卡住 —— 下次安排相遇时回避它,别硬推同一记失败的戏。"""
        self.story.stalled_actors[actor_id] = turn

    # ---- 核心:本回合谁登场 -----------------------------------------------

    def decide(self, canon: Canon, player_id: str, turn: int, txn) -> list[str]:
        """决定本回合在玩家场上的 NPC,并(必要时)向 ``txn`` 暂存"把 NPC 带上场"。

        返回**非玩家**的在场角色 id(玩家由编排层另行加入,见 §8.3)。
        """
        state = canon.snapshot()
        player = state.characters.get(player_id)
        player_loc = player.location_id if player is not None else None

        def _eligible(c) -> bool:
            return (
                not c.is_player  # 任何被玩角色(不止当前 player_id)都不归导演自动调度
                and c.id != player_id  # 冗余兜底:玩家记录万一未置 is_player
                and not c.sealed  # sealed 角色是未揭示的秘密,绝不主动登场
                and c.life is LifeStatus.ALIVE  # 死者不登场
            )

        present = [
            c for c in state.characters.values()
            if _eligible(c) and player_loc is not None and c.location_id == player_loc
        ]
        onstage_ids = {c.id for c in present}

        # 是否安排一次"主动相遇":节奏到点 + 有场外候选 + 场上没满。
        cadence_ok = (turn - self.story.last_encounter_turn) >= self.config.encounter_interval
        if player_loc is not None and cadence_ok and len(onstage_ids) < self.config.max_onstage:
            offstage = [
                c for c in state.characters.values()
                # 位置必须是"已知且不同于玩家所在地"。location_id=None 是"位置未知"
                # (三值逻辑),绝不当成"在别处"而把人从虚无里传送上场(§1.3 fail-closed)。
                if _eligible(c) and c.location_id is not None and c.location_id != player_loc
            ]
            pick = self._choose_encounter(offstage, turn)
            if pick is not None:
                witnesses = sorted({player_id, pick.id} | onstage_ids)
                txn.stage([
                    Event(
                        turn=turn,
                        kind=EventKind.MOVE,
                        actor_id=pick.id,
                        location_id=player_loc,
                        payload={"to": player_loc, "from": pick.location_id},
                        witnesses=witnesses,
                    )
                ])
                onstage_ids.add(pick.id)
                self.story.last_encounter_turn = turn

        # 给一条未结线程加张力(确定性:取当前张力最低的未结线程,雨露均沾)。
        self._raise_tension(turn)

        # 记录在场,用于"雨露均沾"地分配下次相遇的出场机会。
        for cid in onstage_ids:
            self.story.last_onstage[cid] = turn

        return sorted(onstage_ids)

    # ---- 内部 --------------------------------------------------------------

    def _choose_encounter(self, offstage: list, turn: int):
        """从场外候选里挑一个登场。确定性策略:
        1) 回避本回合刚被 STALL 的角色;
        2) 优先"最久没出场"的(给每个 NPC 戏份);
        3) 同条件按 id 排序定序,保证可复现。
        """
        usable = [c for c in offstage if self.story.stalled_actors.get(c.id) != turn]
        if not usable:
            return None
        usable.sort(key=lambda c: (self.story.last_onstage.get(c.id, _LONG_AGO), c.id))
        return usable[0]

    def _raise_tension(self, turn: int) -> None:
        live = [t for t in self.story.threads if not t.resolved]
        if not live:
            return
        target = min(live, key=lambda t: (t.tension, t.id))
        target.tension = min(1.0, target.tension + self.config.tension_step)
