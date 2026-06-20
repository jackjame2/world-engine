"""sealed 秘密:懒生成 + 择机 reveal —— 见开发文档 §6.3。

世界的秘密尽量由**导演生成**,而不是作者写死 —— 这样作者自己都不知道底牌,那层
"看不见底牌"的迷雾才是真的。

  - 作者只定**约束/主题**(``SecretConstraint``,例:"村里有一个背叛者,身份待定")。
  - 导演**懒生成**具体的 sealed 事实去满足约束,存进 Canon 的 sealed 分区
    (``WorldState.facts`` 里 ``sealed=True`` 的条目)。
  - ``sealed=True`` 的事实,公开投影一律过滤掉(``public_facts``);只有导演能读全量。
  - 择机 ``reveal()``:把 sealed 事实转成正常揭示事件进入账本,从此走标准认知传播
    (谁在场谁知道)。

一致性铁律(§13.6):懒生成的秘密必须与已有 Canon 相容 —— 生成时先过一遍核对,
**绝不**造出与账本打架的底牌;找不到相容候选则拒绝生成(fail-closed)。
"""
from __future__ import annotations

from typing import Callable

from pydantic import BaseModel, Field

from world_engine.canon.base import Canon
from world_engine.llm.base import LLMProvider
from world_engine.schemas.common import LifeStatus, TruthValue, new_id
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Fact, Proposition, PropObject

Committer = Callable[[list[Event]], list[Event]]


class SecretConstraint(BaseModel):
    """作者定下的秘密约束/主题 —— 只说"要有这么个秘密",不说是谁。"""

    id: str = Field(default_factory=lambda: new_id("scon"))
    theme: str  # 人类可读:"村里有一个背叛者,身份待定"
    predicate: str  # 具体化时写入的谓词,如 "relation:betrays"
    object: PropObject = None  # 命题的 object(如背叛对象 village_id);可为空
    subject_pool: list[str] = Field(default_factory=list)  # 候选 subject;空=从 canon 现有角色挑
    satisfied_by: str | None = None  # 已具体化的 fact id(懒生成后回填,保证只生成一次)


class Secret(BaseModel):
    """一条已具体化的 sealed 秘密。"""

    id: str = Field(default_factory=lambda: new_id("secret"))
    constraint_id: str
    fact_id: str
    proposition: Proposition
    created_turn: int
    revealed: bool = False
    revealed_turn: int | None = None


class SecretManager:
    """秘密的懒生成、sealed 存储与揭示。被 ``StoryDirector`` 持有。

    所有写入都经 ``committer``(导演的单写者门)落盘,绝不自行直写 Canon。
    """

    def __init__(self, canon: Canon, committer: Committer, llm: LLMProvider | None = None) -> None:
        self.canon = canon
        self._commit = committer
        self.llm = llm
        self.constraints: dict[str, SecretConstraint] = {}
        self.secrets: dict[str, Secret] = {}

    # ---- 约束登记 ----------------------------------------------------------

    def add_constraint(self, constraint: SecretConstraint) -> None:
        self.constraints[constraint.id] = constraint

    # ---- 懒生成 ------------------------------------------------------------

    def lazy_generate(self, constraint_id: str, turn: int) -> Secret | None:
        """为约束懒生成一条相容的 sealed 事实。已满足则返回既有秘密;
        找不到相容候选则返回 None(fail-closed,绝不造矛盾底牌)。"""
        c = self.constraints.get(constraint_id)
        if c is None:
            raise KeyError(f"未知秘密约束 id: {constraint_id}")

        if c.satisfied_by is not None:  # 已生成过 → 只生成一次
            return self._secret_by_fact(c.satisfied_by)

        state = self.canon.snapshot()  # 一次快照,供候选枚举与一致性检查复用(免每候选深拷贝)
        for subject in self._candidate_subjects(c, state):
            prop = Proposition(subject=subject, predicate=c.predicate, object=c.object)
            if not self._consistent(prop, state):
                continue  # 与 canon 打架 / 冗余 → 换下一个候选
            fact = Fact(
                subject=prop.subject,
                predicate=prop.predicate,
                object=prop.object,
                sealed=True,  # ★ 入秘密分区
            )
            event = Event(
                turn=turn,
                kind=EventKind.ASSERT_FACT,
                actor_id=None,
                participants=[subject],
                payload={"fact": fact.model_dump()},
                witnesses=[],  # 秘密无人见证(尚未揭示)
                sealed=True,
            )
            self._commit([event])  # 经单写者门落盘
            secret = Secret(
                constraint_id=c.id,
                fact_id=fact.id,
                proposition=prop,
                created_turn=turn,
            )
            self.secrets[secret.id] = secret
            c.satisfied_by = fact.id
            return secret

        return None  # 无相容候选

    # ---- 揭示 --------------------------------------------------------------

    def reveal(self, secret_id: str, turn: int, location_id: str | None = None) -> list[Event]:
        """把一条 sealed 秘密揭示成正常事件(谁在场谁知道)。已揭示则返回空。"""
        s = self.secrets.get(secret_id)
        if s is None:
            raise KeyError(f"未知秘密 id: {secret_id}")
        if s.revealed:
            return []

        state = self.canon.snapshot()
        # 揭示地点:默认取该秘密主体当前所在地。
        loc = location_id
        if loc is None:
            subj = state.characters.get(s.proposition.subject)
            loc = subj.location_id if subj is not None else None

        # fail-closed(§6.3"谁在场谁知道"):地点无法确定 → 无人能见证 → 不揭示,
        # 把秘密继续封着,绝不"无人见证"地把它泄进公开视图。
        if loc is None:
            return []

        # 见证者:揭示地点在场的、活着的、非 sealed 的角色。
        witnesses = sorted(
            cid
            for cid, ch in state.characters.items()
            if loc is not None
            and ch.location_id == loc
            and ch.life is LifeStatus.ALIVE
            and not ch.sealed
        )

        event = Event(
            turn=turn,
            kind=EventKind.REVEAL_FACT,
            actor_id=None,
            location_id=loc,
            participants=[s.proposition.subject],
            payload={"fact_id": s.fact_id},
            witnesses=witnesses,
            sealed=False,  # 揭示事件本身是公开的
        )
        committed = self._commit([event])
        s.revealed = True
        s.revealed_turn = turn
        return committed

    # ---- 读(投影 / 审计)-------------------------------------------------

    def public_facts(self) -> list[Fact]:
        """公开事实(sealed 已过滤)—— M4 自包含的"投影"占位。

        说明:权威的、逐角色的投影过滤是 epistemics(M2)的事;这里只做
        "去掉 sealed"这一最小切片,用以验证"秘密永不进入公开视图"。
        """
        return [f for f in self.canon.snapshot().facts.values() if not f.sealed]

    def sealed_facts(self) -> list[Fact]:
        """sealed 分区(只供导演读;开发文档 §6.3"只有导演能读全量")。"""
        return [f for f in self.canon.snapshot().facts.values() if f.sealed]

    def get_secret(self, secret_id: str) -> Secret | None:
        return self.secrets.get(secret_id)

    def all_secrets(self) -> list[Secret]:
        return list(self.secrets.values())

    # ---- 内部 --------------------------------------------------------------

    def _candidate_subjects(self, c: SecretConstraint, state) -> list[str]:
        """秘密主体候选:给了池子就用池子(但只保留 canon 里**确实存在**的角色);
        否则取 canon 里非玩家、活着的角色。一律按 id 排序,保证懒生成可复现。"""
        if c.subject_pool:
            return sorted(cid for cid in c.subject_pool if cid in state.characters)
        return sorted(
            cid
            for cid, ch in state.characters.items()
            if not ch.is_player and ch.life is LifeStatus.ALIVE
        )

    def _consistent(self, prop: Proposition, state) -> bool:
        """秘密命题是否与 Canon 相容(§13.6)。fail-closed:任何不放心都判不相容。"""
        # 0) 主体必须存在于 Canon —— 绝不为"世界里根本没有的人"造秘密。
        if prop.subject not in state.characters:
            return False
        # 1) 不与封闭谓词现状矛盾(FALSE);已为真(TRUE)则属冗余的"非秘密",也跳过。
        verdict = self.canon.query(prop)
        if verdict is TruthValue.FALSE or verdict is TruthValue.TRUE:
            return False
        # 2) 同 subject+predicate 已有事实 → 矛盾(异 object)或重复(同 object),一律跳过,
        #    免得在 sealed 分区里堆没意义的 no-op 秘密。
        for f in state.facts.values():
            if f.subject == prop.subject and f.predicate == prop.predicate:
                return False
        return True

    def _secret_by_fact(self, fact_id: str) -> Secret | None:
        for s in self.secrets.values():
            if s.fact_id == fact_id:
                return s
        return None
