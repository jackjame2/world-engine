"""MemoryConsolidator —— `MemoryManager` 的实现:衰减 / 延迟遗忘 / 回溯重评。

实现开发文档 §5.3 的状态机:

    新知识入账(初始 salience)
        → 每回合衰减
        → 跌破阈值且陈旧 → 标记"遗忘候选"(进入宽限窗口)
            → 宽限期内被回溯重评(salience 回升)→ 撤销候选(救回)
            → 一直没人理 → 盖章遗忘(tombstone,条目永久保留)

铁律:**绝不当场就忘**(§5.3)。候选只是候选,要熬过宽限窗口才真盖章 ——
因为"早期一次不起眼的偶遇,回头看可能是大反派的第一次登场"。

候选状态(`_candidates`)是本管理器的进程内状态;它在回合之间驱动延迟遗忘,
不写回共享 schema(避免与 M2 完整知识模型抢同一字段)。跨存档持久化留待
持久化加固阶段(见 docs/progress/M3.md)。
"""
from __future__ import annotations

from dataclasses import dataclass

from world_engine.memory.base import KnowledgeBackend
from world_engine.memory.policy import MemoryPolicy, clamp01
from world_engine.schemas.entities import MemoryProfile
from world_engine.schemas.events import Event
from world_engine.schemas.knowledge import Knowledge


@dataclass
class _Candidacy:
    """一条知识"进入遗忘候选"的登记:何时入候选、因何入候选。"""

    since: int
    reason: str  # "salience_decay" | "capacity"


class MemoryConsolidator:
    """记忆与遗忘管理器(开发文档 §5.5)。注入一个 `KnowledgeBackend` 与可选策略。"""

    def __init__(self, backend: KnowledgeBackend, policy: MemoryPolicy | None = None) -> None:
        self._backend = backend
        self._policy = policy or MemoryPolicy()
        # kid -> 候选登记;延迟遗忘的核心进程内状态
        self._candidates: dict[str, _Candidacy] = {}

    # ------------------------------------------------------------------ 读视图(供编排/测试)
    def is_candidate(self, kid: str) -> bool:
        """该知识当前是否为遗忘候选(尚在宽限窗口内)。"""
        return kid in self._candidates

    def pending_candidates(self) -> dict[str, _Candidacy]:
        """当前所有遗忘候选的只读快照。"""
        return dict(self._candidates)

    # ------------------------------------------------------------------ MemoryManager 钩子
    def on_commit(self, events: list[Event]) -> None:
        """对本次提交新产生的知识做初始打分(开发文档 §5.1)。

        知识由 `epistemics.propagate` 依 `source_event_id` 产出;此处据事件类型 +
        持有者 `MemoryProfile.retention` 给一个初始 salience(覆盖 schema 默认 0.5)。
        """
        kind_by_event = {e.id: e.kind for e in events}
        if not kind_by_event:
            return
        for k in self._backend.active_knowledge():
            kind = kind_by_event.get(k.source_event_id or "")
            if kind is None:
                continue
            retention = self._profile(k.holder_id).retention
            k.salience = self._policy.initial_salience(kind, retention)
            # 入账即"刚被访问过",以免下一回合就被误判陈旧
            k.last_accessed_turn = max(k.last_accessed_turn, k.acquired_turn)

    def consolidate(self, turn: int) -> None:
        """每回合:衰减 → 重算候选集 → 对账候选登记 → 到期盖章(开发文档 §5.3)。"""
        active = self._backend.active_knowledge()

        # A) 衰减:每条活跃知识按其持有者的 decay_rate 乘性衰减(分层记忆,§5.4)
        for k in active:
            rate = self._profile(k.holder_id).decay_rate
            k.salience = self._policy.decayed(k.salience, rate)

        # B) 重算"本回合应为候选"的集合(阈值+陈旧 / 容量超限两条来源)
        wanted = self._candidate_set(active, turn)

        # C) 对账登记:不再满足条件的 → 撤销(被救回);新满足的 → 登记(记 candidate_since)
        for kid in list(self._candidates):
            if kid not in wanted:
                del self._candidates[kid]  # 救回:已脱离候选条件
        for kid, reason in wanted.items():
            if kid not in self._candidates:
                self._candidates[kid] = _Candidacy(since=turn, reason=reason)

        # D) 盖章:熬过宽限窗口仍是候选 → tombstone(不删除,§5.2)
        grace = self._policy.forget_grace_turns
        for kid, cand in list(self._candidates.items()):
            if turn - cand.since >= grace:
                self._backend.forget(kid, turn, reason=cand.reason)
                del self._candidates[kid]

    def reevaluate(self, turn: int, touched: list[str]) -> None:
        """回溯重评:后续剧情触及的实体 → 给相关旧知识回灌 salience(开发文档 §5.3)。

        `touched` 是近期事件涉及的实体 id 集合。命题的 subject 或(字符串)object
        命中其一,即视为"被重新提起",回灌 `retro_bump` 并刷新最近访问回合。

        **救回门槛是 salience,不是"被访问过"**:只有当回灌使重要性真正回升到
        `rescue_salience` 之上,候选才被撤销(§5.3 的"重要性回升");否则一次轻描淡写
        的提及不足以救回 —— 它仍是候选,宽限窗口继续倒计时(刷新 `last_accessed_turn`
        也不会让它脱离候选,见 `_candidate_set` 对在册候选的滞回处理)。
        """
        if not touched:
            return
        touched_set = set(touched)
        for k in self._backend.active_knowledge():
            prop = k.proposition
            obj = prop.object
            hit = prop.subject in touched_set or (isinstance(obj, str) and obj in touched_set)
            if not hit:
                continue
            k.salience = clamp01(k.salience + self._policy.retro_bump)
            k.last_accessed_turn = turn
            cand = self._candidates.get(k.id)
            if cand is not None and k.salience >= self._policy.rescue_salience:
                del self._candidates[k.id]  # 救回:重要性确已回升到救援线之上

    # ------------------------------------------------------------------ 内部
    def _profile(self, holder_id: str) -> MemoryProfile:
        return self._backend.memory_profile(holder_id)

    def _candidate_set(self, active: list[Knowledge], turn: int) -> dict[str, str]:
        """本回合应处于遗忘候选的知识 → 候选原因。

        两条来源:
        1. **salience 衰减**:
           - *入候选*(尚未在册):跌破阈值 `forget_salience_threshold` **且** 陈旧(久未访问)。
           - *留候选*(已在册):只要 salience 仍 **< `rescue_salience`** 就继续在册 ——
             **滞回**:救回门槛(`rescue_salience`)高于入选阈值,且**与陈旧度无关**。
             这样一次轻描淡写的提及(刷新了 `last_accessed_turn`)不会把还没真正回升的
             候选悄悄"救回",从而 `rescue_salience` 不再是死配置,延迟遗忘也不会被
             无意义的反复触碰无限拖延(M3 评审确认的缺陷,见 docs/PROBLEMS.md)。
        2. **容量超限**:某角色活跃知识超过 `MemoryProfile.capacity` 软上限时,
           最不重要(salience 最低)的若干条受压成为候选(开发文档 §5.4)。
        """
        out: dict[str, str] = {}

        # 1) salience 衰减:入选看"阈值+陈旧",留选看"是否回升到救援线"(滞回)
        threshold = self._policy.forget_salience_threshold
        rescue = self._policy.rescue_salience
        staleness = self._policy.candidate_staleness_turns
        for k in active:
            existing = self._candidates.get(k.id)
            already_decay = existing is not None and existing.reason == "salience_decay"
            if already_decay:
                if k.salience < rescue:  # 尚未回升到救援线 → 继续在册(与陈旧度无关)
                    out[k.id] = "salience_decay"
            else:
                stale = (turn - k.last_accessed_turn) >= staleness
                if k.salience < threshold and stale:
                    out[k.id] = "salience_decay"

        # 2) 容量超限(按持有者分组)
        by_holder: dict[str, list[Knowledge]] = {}
        for k in active:
            by_holder.setdefault(k.holder_id, []).append(k)
        for holder, ks in by_holder.items():
            cap = self._profile(holder).capacity
            if len(ks) > cap:
                # 稳定排序:salience 升序 → 旧的优先 → id,确定性
                surplus = sorted(ks, key=lambda x: (x.salience, x.acquired_turn, x.id))
                for k in surplus[: len(ks) - cap]:
                    out.setdefault(k.id, "capacity")
        return out
