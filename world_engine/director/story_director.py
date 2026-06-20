"""单写者事务 + 导演实现 —— 见开发文档 §6.1。

设计要点:
  - **单写者**:一切写入只经 ``StoryDirector.commit`` → ``Canon.apply``(且与账本
    lock-step 落盘),保证账本回放 == Canon 当前状态这条 M0 核心不变量在多写者下仍成立。
  - **写-写冲突**:对"同一实体的同一写入格"(如某角色的 location、某物品的 holder)
    若暂存里出现互相矛盾的两笔写入,按 **FIFO**(先到先得)决议,后到的矛盾写入被丢弃。
    这是 fail-closed 在写入边界的体现:绝不让两笔矛盾的事实同时落进 Canon。
  - **职责边界**:本层只处理"写-写矛盾"。语义违例(死者行动、给出没有的东西、认知
    泄密)是 §7 validator(M1/M2)的事,导演不越权重做。
"""
from __future__ import annotations

import json
from typing import Callable

from pydantic import BaseModel, Field

from world_engine.canon.base import Canon
from world_engine.director.dramaturge import Dramaturge, DramaturgeConfig
from world_engine.director.secrets import Secret, SecretConstraint, SecretManager
from world_engine.llm.base import LLMProvider
from world_engine.llm.stub import StubProvider
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.generation import ValidationResult
from world_engine.store.jsonl_store import JsonlLedger

# 一个"写入格"= (谓词, 主体[, ...])。两笔写入命中同一格但值不同 = 写-写冲突。
WriteCell = tuple
_WriteIntent = tuple[WriteCell, object]


def _stable_payload(payload: dict) -> str:
    """确定性序列化 payload —— 给 SPAWN 的写入格取值用,使"同载荷=幂等、异载荷=冲突"可判。"""
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)


def write_cell(e: Event) -> _WriteIntent | None:
    """提取一个事件"写了哪个格、写成什么值"。非状态写入(SPEAK/PERCEIVE)返回 None。

    粒度刻意做到"实体 × 谓词":不同角色各自的位置是不同的格,互不冲突;
    同一角色被安排去两个地方,才算冲突。
    """
    p = e.payload
    kind = e.kind
    if kind == EventKind.MOVE:
        if e.actor_id is not None and p.get("to") is not None:
            return (("location", e.actor_id), p["to"])
    elif kind == EventKind.GIVE:
        item, to = p.get("item"), p.get("to")
        if item is not None and to is not None:
            return (("holds", item), to)  # 物品的新持有者;同一物品给两人 = 双花冲突
    elif kind == EventKind.KILL:
        target = p.get("target")
        if target is not None:
            return (("status", target), "dead")  # 两次杀同一人 = 同值,幂等,不算冲突
    elif kind in (EventKind.SPAWN_LOCATION, EventKind.SPAWN_CHARACTER, EventKind.SPAWN_ITEM):
        ent_id = p.get("id")
        if ent_id is not None:
            # 取值含 kind + 载荷指纹:同 id 同载荷=幂等;同 id 异载荷(或跨 kind)=写-写冲突。
            return (("exists", ent_id), (kind, _stable_payload(p)))
    elif kind == EventKind.ASSERT_FACT:
        f = p.get("fact")
        if isinstance(f, dict) and f.get("subject") is not None:
            return (("fact", f.get("subject"), f.get("predicate")), f.get("object"))
    elif kind == EventKind.REVEAL_FACT:
        fid = p.get("fact_id")
        if fid is not None:
            return (("reveal", fid), True)  # 重复 reveal 同一事实 = 同值,幂等
    return None


def resolve_writes(events: list[Event]) -> tuple[list[Event], list[tuple[Event, str]]]:
    """按 FIFO 决议写-写冲突。返回 (落盘存活事件, [(被丢弃事件, 原因)])。

    - 非写入事件(返回 None 的)一律存活。
    - 每个写入格只保留**第一个**写者;后到者:
        * 值相同 → 幂等重复,丢弃(避免重复账本事件)。
        * 值不同 → 写-写冲突,丢弃(fail-closed:绝不放矛盾过关)。
    """
    survivors: list[Event] = []
    dropped: list[tuple[Event, str]] = []
    seen: dict[WriteCell, tuple[object, int]] = {}
    for i, e in enumerate(events):
        wc = write_cell(e)
        if wc is None:
            survivors.append(e)
            continue
        cell, value = wc
        if cell not in seen:
            seen[cell] = (value, i)
            survivors.append(e)
        else:
            prev_value, prev_i = seen[cell]
            if prev_value == value:
                reason = f"重复写入(幂等):与事件#{prev_i} 对 {cell} 同值,丢弃后写"
            else:
                reason = (
                    f"写-写冲突:与事件#{prev_i} 对 {cell} 不一致"
                    f"({prev_value!r}≠{value!r}),按 FIFO 保留前者"
                )
            dropped.append((e, reason))
    return survivors, dropped


class DirectorConfig(BaseModel):
    """导演级可调参数(剧情推进参数见 ``DramaturgeConfig``)。"""

    dramaturge: DramaturgeConfig = Field(default_factory=DramaturgeConfig)


class StagedTransaction:
    """一次回合的写入暂存区。实现 ``director.base.Transaction`` 协议。"""

    def __init__(self, turn: int) -> None:
        self.turn = turn
        self._staged: list[Event] = []

    def stage(self, events: list[Event]) -> None:
        """暂存一批事件(FIFO 追加)。"""
        self._staged.extend(events)

    def staged_events(self) -> list[Event]:
        """当前暂存事件的只读副本(按 stage 顺序)。"""
        return list(self._staged)

    def conflicts(self) -> list[str]:
        """返回写-写冲突(值不一致)的人类可读描述;幂等重复不计为冲突。"""
        _, dropped = resolve_writes(self._staged)
        return [reason for _, reason in dropped if "写-写冲突" in reason]

    def remove_actor(self, actor_id: str) -> int:
        """撤下某角色暂存的所有事件(供 STALL fail-closed)。返回撤下条数。"""
        before = len(self._staged)
        self._staged = [e for e in self._staged if e.actor_id != actor_id]
        return before - len(self._staged)


class StoryDirector:
    """导演实现。实现 ``director.base.Director`` 协议。

    持有 canon + ledger,使一切写入经此 lock-step 落盘(单写者)。
    """

    def __init__(
        self,
        canon: Canon,
        player_id: str,
        ledger: JsonlLedger | None = None,
        llm: LLMProvider | None = None,
        config: DirectorConfig | None = None,
        dramaturge: Dramaturge | None = None,
        secrets: SecretManager | None = None,
    ) -> None:
        self.canon = canon
        self.player_id = player_id
        self.ledger = ledger if ledger is not None else JsonlLedger()
        self.llm = llm if llm is not None else StubProvider()
        self.config = config if config is not None else DirectorConfig()
        self.dramaturge = dramaturge if dramaturge is not None else Dramaturge(self.config.dramaturge)
        self.secrets = (
            secrets if secrets is not None
            else SecretManager(canon=self.canon, committer=self._commit_batch, llm=self.llm)
        )

        self._turn = 0
        self._current_txn: StagedTransaction | None = None
        self.dropped_log: list[str] = []  # 历史被丢弃写入(冲突/幂等)的审计轨

    # ---- Director 协议 -----------------------------------------------------

    def begin_turn(self, turn: int) -> StagedTransaction:
        self._turn = turn
        txn = StagedTransaction(turn)
        self._current_txn = txn
        return txn

    def activate(self, txn: StagedTransaction) -> list[str]:
        """本回合谁登场:把决策委托给 dramaturge(可向 txn 暂存"带 NPC 上场")。"""
        return self.dramaturge.decide(self.canon, self.player_id, txn.turn, txn)

    def commit(self, txn: StagedTransaction) -> list[Event]:
        """★ 唯一写入口:冲突 FIFO 决议 → 串行 lock-step 落盘,返回真正落盘的事件。"""
        survivors, dropped = resolve_writes(txn.staged_events())
        for e, reason in dropped:
            self.dropped_log.append(f"[turn {txn.turn}] 丢弃 {e.kind}({e.id}):{reason}")
        return self._apply_committed(survivors)

    def handle_stall(self, actor_id: str, result: ValidationResult) -> None:
        """fail-closed 换路子:撤下该角色暂存,记录 STALL 让 dramaturge 改安排。"""
        if self._current_txn is not None:
            removed = self._current_txn.remove_actor(actor_id)
            self.dropped_log.append(
                f"[turn {self._turn}] STALL 撤下 {actor_id} 的 {removed} 笔暂存:"
                f"{[v.reason for v in result.violations]}"
            )
        self.dramaturge.note_stall(actor_id, self._turn)

    def reveal(self, secret_id: str) -> list[Event]:
        """择机揭示一条 sealed 秘密(经单写者落盘)。返回揭示事件。"""
        return self.secrets.reveal(secret_id, self._turn)

    # ---- 秘密便捷入口 ------------------------------------------------------

    def add_secret_constraint(self, constraint: SecretConstraint) -> None:
        self.secrets.add_constraint(constraint)

    def generate_secret(self, constraint_id: str, turn: int | None = None) -> Secret | None:
        """懒生成满足约束的 sealed 秘密(经单写者落盘)。无相容候选则返回 None。"""
        return self.secrets.lazy_generate(constraint_id, self._turn if turn is None else turn)

    # ---- 内部:单写者落盘核心 ---------------------------------------------

    def _commit_batch(self, events: list[Event]) -> list[Event]:
        """把一批(导演自洽的)事件经同一条单写者门落盘 —— 供秘密生成/揭示复用。
        事务回合号取这批事件自身的最大 turn(让审计日志的 [turn N] 前缀准确)。"""
        turn = max((e.turn for e in events), default=self._turn)
        txn = StagedTransaction(turn)
        txn.stage(events)
        return self.commit(txn)

    def _apply_committed(self, events: list[Event]) -> list[Event]:
        """真正的写:先入账本(append-only,先持久),再折叠进 Canon。二者 lock-step。

        前置假设:传入事件均为导演自洽、已通过核对的 —— 故 ``canon.apply`` 不会在中途抛错。
        若未来有调用方塞入未验证事件且折叠抛错,账本可能领先于 Canon;那属 §7 validator
        (M1)该在落盘前挡下的范畴,不在本单写者层兜底。
        """
        if not events:
            return []
        self.ledger.append(events)
        self.canon.apply(events)
        return events
