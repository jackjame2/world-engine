"""回合编排 run_turn ★ —— 见开发文档 §8。

把能力层按顺序串成一个回合:
  开事务 → (玩家意图硬核对) → 登场 NPC 生成+核对(带理由重写,fail-closed STALL)
  → 单写者落盘 → 知识传播 → 出玩家画面。

编排层不含业务规则,只负责按顺序调度。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from world_engine.generation.extract import claims_from_intent, extract_claims
from world_engine.generation.produce import produce
from world_engine.generation.revise import revise
from world_engine.llm.providers import LLMError
from world_engine.schemas.common import TruthValue
from world_engine.schemas.events import Event
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import ProposedNarration, ValidationResult, Violation
from world_engine.validator import pipeline
from world_engine.validator.base import PASS, STALL


@dataclass
class TurnResult:
    accepted: bool                       # 玩家本回合意图是否被接受
    render: str                          # 玩家视角画面
    npc_lines: list = field(default_factory=list)   # [(角色名, 台词)]
    violations: list = field(default_factory=list)  # 玩家意图被拒时的结构化理由
    committed: list = field(default_factory=list)    # 实际落盘的事件


class Engine:
    """回合引擎。装配:canon + epistemics + director + LLM provider + clock。"""

    def __init__(self, canon, epi, director, provider, clock, player_id, max_retries: int = 2, genesis=None) -> None:
        self.canon = canon
        self.epi = epi
        self.director = director
        self.provider = provider
        self.clock = clock
        self.player_id = player_id
        self.max_retries = max_retries
        # M7 涌现式生成(opt-in,鸭子类型注入:.policy.advise / .worldsmith.propose)。
        # 缺省 None ⇒ run_turn 整段跳过,行为与 M1–M6 字节级一致。见 ADR 0012。
        self.genesis = genesis

    def run_turn(self, intent_events: list[Event] | None = None, player_speech: str | None = None) -> TurnResult:
        intent_events = list(intent_events or [])

        # ⓪ 死者不能行动/说话(fail-closed)。玩家本质上也是"有认知边界的角色"。
        if self.canon.query(Proposition.make(self.player_id, "status", "dead")) == TruthValue.TRUE:
            return TurnResult(
                accepted=False,
                render=self.epi.project(self.player_id).render(),
                violations=[Violation(rule="life_status", severity="hard", reason="死者不能行动/说话")],
            )

        txn = self.director.begin_turn(self.clock.turn)
        present = self.director.activate(txn)  # 同场 NPC(玩家动作的见证者)

        # ① 玩家意图先过硬核对(死者不能动、不能去不相邻的地方、不能给没有的东西)
        if intent_events:
            for e in intent_events:
                if not e.witnesses:
                    e.witnesses = [self.player_id] + present
            result = pipeline.validate(claims_from_intent(intent_events), self.canon, self.epi)
            if result.verdict != PASS:
                # fail-closed:非法动作不落盘,带理由打回玩家
                return TurnResult(
                    accepted=False,
                    render=self.epi.project(self.player_id).render(),
                    violations=result.violations,
                )
            txn.stage(intent_events)

        # ①·涌现式生成(M7,opt-in):导演式确定性决策 → LLM 措辞 → 过核对 → 单写者暂存。
        # genesis=None 时整段跳过;落盘仍在 ③ 的 director.commit(单写者),节奏 / 产量据实结算。
        pending_genesis = None
        if self.genesis is not None:
            pending_genesis = self._expand_world(txn, present)

        # ② 登场 NPC 生成 + 核对(带理由重写,超限则 STALL → 该 NPC 沉默)
        npc_lines = []
        for npc_id in present:
            try:
                view = self.epi.project(npc_id, perceivable_now=intent_events)
                proposal = produce(self.canon.character(npc_id), view, player_speech, self.provider)
                vr, final = self._validate_with_retries(proposal, npc_id, view, player_speech)
            except LLMError:
                # fail-closed:LLM 抽风(网络/超时/鉴权)→ 该 NPC 本回合沉默,
                # 绝不让一次瞬时故障掀翻整局世界(评审 blocker)。
                self.director.handle_stall(npc_id, None)
                continue
            if vr.verdict == STALL:
                self.director.handle_stall(npc_id, vr)
                continue
            if final.text:
                npc_lines.append((self.canon.character(npc_id).name, final.text))

        # ③ 单写者落盘 → ④ 知识传播 → ⑤ 出画面
        committed = self.director.commit(txn)
        if pending_genesis is not None:
            self._settle_genesis(pending_genesis, committed)
        self.epi.propagate(committed)
        self.clock.tick()
        return TurnResult(
            accepted=True,
            render=self.epi.project(self.player_id).render(),
            npc_lines=npc_lines,
            committed=committed,
        )

    def _expand_world(self, txn, present: list):
        """涌现式生成(M7,见 ADR 0012):确定性决策 → LLM 措辞 → 过核对 → 单写者暂存。

        Genesis 只"提议":真正落盘仍在 ③ 的 ``director.commit``(单写者唯一写口)。任一环节
        不成(无候选 / 生成失败 / 核对不过)→ 本回合不涌现(fail-closed),绝不半生半成。
        返回 ``(req, spawn_ids)`` 供落盘后据实结算节奏 / 产量;无涌现则返回 ``None``。
        """
        policy, worldsmith = self.genesis.policy, self.genesis.worldsmith
        req = policy.advise(self.canon.snapshot(), self.clock.turn, self.player_id, present)
        if req is None:
            return None
        proposal = worldsmith.propose(req, self.canon)
        if proposal is None:
            policy.note_rejected(self.clock.turn)
            return None
        result = pipeline.validate(proposal.claims, self.canon, self.epi)
        if result.verdict != PASS:
            policy.note_rejected(self.clock.turn)
            return None
        txn.stage(proposal.events)
        # 仅 SPAWN_* 事件的 payload 带 'id'(PERCEIVE 桥带的是 'perceived'),据此取涌现实体 id。
        spawn_ids = [e.payload["id"] for e in proposal.events if e.payload.get("id")]
        return (req, spawn_ids)

    def _settle_genesis(self, pending, committed: list) -> None:
        """落盘后据实结算涌现节奏 / 产量(见 ADR 0012)。

        涌现实体真的进了账本(单写者未将其作 FIFO 冲突丢弃)才记一次产出;否则按拒退避
        —— 让 ``max_population`` / 间隔计数始终对齐**真正落盘**的现实,不被丢弃的提案污染。
        """
        req, spawn_ids = pending
        landed = {e.payload.get("id") for e in committed}
        if any(sid in landed for sid in spawn_ids):
            self.genesis.policy.note_committed(req)
        else:
            self.genesis.policy.note_rejected(self.clock.turn)

    def _validate_with_retries(self, proposal: ProposedNarration, npc_id, view, player_speech):
        result = ValidationResult(verdict=PASS)
        current = proposal
        for _ in range(self.max_retries + 1):
            claims = extract_claims(current.text, npc_id, self.provider, self.canon)
            result = pipeline.validate(claims, self.canon, self.epi)
            if result.verdict == PASS:
                return result, current
            current = revise(self.canon.character(npc_id), view, player_speech, current, result.violations, self.provider)
        return ValidationResult(verdict=STALL, violations=result.violations), current
