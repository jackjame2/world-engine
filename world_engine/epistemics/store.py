"""认知边界的内存实现(M1 最小切片)—— 见开发文档 §4。

`knows` = 认知边界的集合成员判定(把"泄密了吗"降维成集合运算,§4.5):
- 自身的位置/生死/持有 —— 角色总是知道自己;
- 同场、非 sealed 他人的位置/生死 —— 当场可感知;
- 任何**已获得**(传播/告知)的、同 (主体, 谓词) 的知识。
其余一律 False(默认 UNKNOWN,§4.1)。

判定按 (subject, predicate) 的"可达性",不绑定具体 object —— 命题对不对(object)
交给 §7 的 LocationRule/LifeStatusRule;这里只判"够不够得着"。M2 会换成
带 false_belief 的完整知识图谱。
"""
from __future__ import annotations

from world_engine.epistemics.projection import build_world_view, proposition_touches_sealed
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.knowledge import Knowledge, KnowledgeStatus
from world_engine.schemas.view import WorldView

_PERCEPTIBLE = frozenset({"location", "status"})


class InMemoryEpistemics:
    """实现 `epistemics.base.EpistemicStore` 协议。依赖 canon(epistemics → canon)。"""

    def __init__(self, canon) -> None:
        self._canon = canon
        self._records: dict[str, Knowledge] = {}  # kid -> Knowledge(含 tombstone)
        # holder -> 该角色 KNOWN 的命题(显式获得);遗忘即从此移除
        self._known: dict[str, list[Proposition]] = {}

    # ---- 集合成员判定 ------------------------------------------------------

    def knows(self, holder_id: str, prop: Proposition) -> bool:
        snap = self._canon.snapshot()

        # 0) sealed 命题永不可知 —— **必须在显式短路之前**,否则被见证记录会绕过它,
        #    让 EpistemicLeakRule 对 sealed 内容形同虚设(评审 blocker)。
        #    与 build_world_view 共用同一 sealed 策略(含 holds 的被持有物)。
        if proposition_touches_sealed(snap, prop):
            return False

        # 1) 显式获得:同 (主体, 谓词) 即视为够得着
        for p in self._known.get(holder_id, ()):
            if p.subject == prop.subject and p.predicate == prop.predicate:
                return True

        holder = snap.characters.get(holder_id)
        if holder is None:
            return False

        # 2) 自身
        if prop.subject == holder_id and prop.predicate in (_PERCEPTIBLE | {"holds"}):
            return True

        # 3) 同场他人的位置/生死
        subj = snap.characters.get(prop.subject)
        if (
            prop.predicate in _PERCEPTIBLE
            and subj is not None
            and subj.location_id == holder.location_id
            and holder.location_id is not None
        ):
            return True

        return False

    # ---- 知识增改 ----------------------------------------------------------

    def add(self, k: Knowledge) -> None:
        self._records[k.id] = k
        if k.status == KnowledgeStatus.KNOWN:
            self._known.setdefault(k.holder_id, []).append(k.proposition)

    def forget(self, kid: str, turn: int, reason: str) -> None:
        k = self._records.get(kid)
        if k is None:
            return
        k.status = KnowledgeStatus.FORGOTTEN  # 盖章,不删除(§5.2)
        k.forgotten_turn = turn
        k.forget_reason = reason
        lst = self._known.get(k.holder_id)
        if lst is not None:
            self._known[k.holder_id] = [p for p in lst if p.key() != k.proposition.key()]

    def known_propositions(self, holder_id: str) -> list[Proposition]:
        return list(self._known.get(holder_id, ()))

    # ---- 投影 --------------------------------------------------------------

    def project(self, view_for: str, perceivable_now: list[Event] | None = None) -> WorldView:
        return build_world_view(self._canon, self, view_for, perceivable_now)

    # ---- 传播(M1 最小版)-------------------------------------------------

    def propagate(self, events: list[Event]) -> list[Knowledge]:
        """谁感知 → 新增知识。M1 覆盖 move/kill/give 的核心命题。"""
        new: list[Knowledge] = []
        for e in events:
            prop = _event_to_proposition(e)
            if prop is None or not e.witnesses:
                continue
            for w in e.witnesses:
                k = Knowledge(
                    holder_id=w,
                    proposition=prop,
                    source_event_id=e.id,
                    acquired_turn=e.turn,
                    last_accessed_turn=e.turn,
                )
                self.add(k)
                new.append(k)
        return new


def _event_to_proposition(e: Event) -> Proposition | None:
    if e.kind == EventKind.MOVE and e.actor_id and e.payload.get("to"):
        return Proposition.make(e.actor_id, "location", e.payload["to"])
    if e.kind == EventKind.KILL and e.payload.get("target"):
        return Proposition.make(e.payload["target"], "status", "dead")
    if e.kind == EventKind.GIVE and e.payload.get("to") and e.payload.get("item"):
        return Proposition.make(e.payload["to"], "holds", e.payload["item"])
    return None
