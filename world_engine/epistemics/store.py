"""认知边界的内存实现 —— 见开发文档 §4。

M1 落地最薄切片(可见性 + 集合成员判定);M2 在其上把脊柱做扎实:
- 完整的、**对象精确**的信念图谱;
- false_belief 一等公民(角色可真心相信一件与 Canon 矛盾的事,§4.1);
- 信念修正:见证到真相会盖章撤销同一 (主体, 谓词) 的旧信念(含假信念)。
并顺带满足 `memory.KnowledgeBackend` 窄端口(§5.5),让 M3 记忆可挂在真实脊柱上。

两个判定,分工明确:
- ``knows``(沿用 M1 语义,**对象无关**的"够得着"):按 (主体, 谓词) 的可达性,
  把"泄密了吗"降维成集合运算(§4.5)。命题对不对(object)交给 §7 的
  LocationRule/LifeStatusRule。
- ``believes``(M2 新增,**对象精确**,含 false_belief 与当场可感知的真相):
  "这个角色会不会**主张**这条命题"。认知核对(EpistemicLeakRule)用它 ——
  于是"说了自己真心相信(哪怕是错)的事"不算泄密,"说了自己根本没接触过的事"才算。

判定优先级(`belief_status`):**当场可感知的真相 > 显式信念 > 同主谓的竞争信念**。
你能直接看见的,总能主张(哪怕先前被灌过别的);看不见的远处/过去事实才由显式信念
(含固执的 false_belief)说了算。对**单值**谓词(location/status,每主体只有一个)才有
"持别的对象 ⇒ 不主张本命题"的竞争veto;**多值**谓词(holds,可同时持多物)不设此veto,
兄弟信念并存。
"""
from __future__ import annotations

from world_engine.epistemics.projection import build_world_view, proposition_touches_sealed
from world_engine.schemas.common import TruthValue
from world_engine.schemas.entities import MemoryProfile
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.knowledge import Knowledge, KnowledgeStatus
from world_engine.schemas.view import WorldView

_PERCEPTIBLE = frozenset({"location", "status"})  # 当场可感知的谓词
_FUNCTIONAL = frozenset({"location", "status"})    # 单值谓词:每主体至多一个对象
_BELIEF = frozenset({KnowledgeStatus.KNOWN, KnowledgeStatus.FALSE})


class InMemoryEpistemics:
    """实现 `epistemics.base.EpistemicStore` 协议。依赖 canon(epistemics → canon)。"""

    def __init__(self, canon) -> None:
        self._canon = canon
        self._records: dict[str, Knowledge] = {}  # kid -> Knowledge(含 tombstone)
        # holder -> 该角色 KNOWN 的命题(显式获得);遗忘即从此移除。沿用 M1,供 knows/投影。
        self._known: dict[str, list[Proposition]] = {}
        # holder -> propkey -> kid:对象精确的"活跃信念"索引(KNOWN 与 FALSE),M2 新增。
        # 不变量:每个 (holder, propkey) 至多一条活跃记录(由 _revise 维护)。
        self._beliefs: dict[str, dict[tuple, str]] = {}

    # ---- 集合成员判定(M1 语义:对象无关的"够得着")------------------------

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

    # ---- 信念判定(M2:对象精确,含 false_belief 与当场可感知真相)----------

    def belief_status(self, holder_id: str, prop: Proposition) -> KnowledgeStatus | None:
        """该角色对**这条精确命题**的信念状态:KNOWN / FALSE / None(不主张)。"""
        snap = self._canon.snapshot()
        holder = snap.characters.get(holder_id)
        if holder is None:
            return None
        if proposition_touches_sealed(snap, prop):
            return None  # sealed(主体/物品/被持有物)永不形成可主张的信念(防泄密,纵深防御)
        subj = snap.characters.get(prop.subject)

        # 1) 当场可感知的真相(对象与 Canon 一致)优先 —— 你能直接看见的,总能主张
        if self._perceptible_truth(holder, subj, prop):
            return KnowledgeStatus.KNOWN

        # 2) 显式信念,对象精确匹配(含固执的 false_belief)
        kid = self._beliefs.get(holder_id, {}).get(prop.key())
        if kid is not None:
            return self._records[kid].status

        # 3) 同 (主体, 谓词) 持别的对象信念 → 不主张本命题。**仅限单值谓词**
        #    (holds 多值:持别的物不代表不持本物,兄弟信念并存)
        if prop.predicate in _FUNCTIONAL:
            for key in self._beliefs.get(holder_id, {}):
                if key[0] == prop.subject and key[1] == prop.predicate:
                    return None
        return None

    def believes(self, holder_id: str, prop: Proposition) -> bool:
        """该角色会不会**主张**这条命题(真知道 ∪ 真心错信 ∪ 当场可感知)。"""
        return self.belief_status(holder_id, prop) is not None

    def _perceptible_truth(self, holder, subj, prop: Proposition) -> bool:
        # 自身:位置 / 生死 / 持有
        if prop.subject == holder.id and prop.predicate in (_PERCEPTIBLE | {"holds"}):
            return self._canon.query(prop) == TruthValue.TRUE
        # 同场他人:位置 / 生死(对象需与 Canon 一致)
        if (
            prop.predicate in _PERCEPTIBLE
            and subj is not None
            and not subj.sealed
            and holder.location_id is not None
            and subj.location_id == holder.location_id
        ):
            return self._canon.query(prop) == TruthValue.TRUE
        return False

    # ---- 知识增改 ----------------------------------------------------------

    def add(self, k: Knowledge) -> None:
        self._records[k.id] = k
        if k.status in _BELIEF:
            self._revise(k)  # 撤销它所替代的旧活跃信念,维护"每键至多一条活跃记录"
            self._beliefs.setdefault(k.holder_id, {})[k.proposition.key()] = k.id
            if k.status == KnowledgeStatus.KNOWN:
                lst = self._known.setdefault(k.holder_id, [])
                if all(p.key() != k.proposition.key() for p in lst):
                    lst.append(k.proposition)

    def _revise(self, k: Knowledge) -> None:
        """新信念到来 → 盖章撤销它所**替代**的旧活跃信念(tombstone 保留,可审计,§5.2)。

        - 完全相同的命题被重新登记 → 撤销旧的孤儿记录(避免重复活跃记录,保证
          `active_knowledge`/索引一致);
        - **单值**谓词(location/status)同主体的不同对象 → 旧值被新值取代(信念修正:
          见证真相自动盖掉相矛盾的旧 false_belief);
        - **多值**谓词(holds 等)的不同对象是并存的兄弟信念 → 保留,绝不撤销。
        """
        beliefs = self._beliefs.get(k.holder_id)
        if not beliefs:
            return
        key = k.proposition.key()
        sp = (k.proposition.subject, k.proposition.predicate)
        functional = k.proposition.predicate in _FUNCTIONAL
        stale = [
            ok
            for ok in list(beliefs)
            if ok == key or (functional and (ok[0], ok[1]) == sp and ok != key)
        ]
        for ok in stale:
            old_kid = beliefs.pop(ok)
            old = self._records.get(old_kid)
            if old is not None and old.id != k.id and old.status != KnowledgeStatus.FORGOTTEN:
                old.status = KnowledgeStatus.FORGOTTEN
                old.forgotten_turn = k.acquired_turn
                old.forget_reason = f"superseded_by:{k.id}"
            lst = self._known.get(k.holder_id)
            if lst is not None:
                self._known[k.holder_id] = [p for p in lst if p.key() != ok]

    def forget(self, kid: str, turn: int, reason: str) -> None:
        k = self._records.get(kid)
        if k is None:
            return
        key = k.proposition.key()
        # 仅当本记录确为该键的活跃支撑时才动索引 —— 否则它早被替代/盖章,索引已指向活的那条
        backer = self._beliefs.get(k.holder_id, {}).get(key) == kid
        k.status = KnowledgeStatus.FORGOTTEN  # 盖章,不删除(§5.2)
        k.forgotten_turn = turn
        k.forget_reason = reason
        if backer:
            del self._beliefs[k.holder_id][key]
            lst = self._known.get(k.holder_id)
            if lst is not None:
                self._known[k.holder_id] = [p for p in lst if p.key() != key]

    def known_propositions(self, holder_id: str) -> list[Proposition]:
        """该角色显式 KNOWN 的命题(供投影 / M1 knows)。已剔除 sealed 主体,不含 false_belief。"""
        snap = self._canon.snapshot()
        return [p for p in self._known.get(holder_id, ()) if not proposition_touches_sealed(snap, p)]

    def believed_propositions(self, holder_id: str) -> list[Proposition]:
        """该角色会主张的全部命题(KNOWN ∪ FALSE)。已剔除 sealed 主体。"""
        snap = self._canon.snapshot()
        return [
            self._records[kid].proposition
            for kid in self._beliefs.get(holder_id, {}).values()
            if not proposition_touches_sealed(snap, self._records[kid].proposition)
        ]

    def false_beliefs(self, holder_id: str) -> list[Proposition]:
        """该角色当前持有的 false_belief(误信)。已剔除 sealed 主体。"""
        snap = self._canon.snapshot()
        return [
            self._records[kid].proposition
            for kid in self._beliefs.get(holder_id, {}).values()
            if self._records[kid].status == KnowledgeStatus.FALSE
            and not proposition_touches_sealed(snap, self._records[kid].proposition)
        ]

    # ---- 构造助手:显式登记真知 / 植入假信念 -------------------------------

    def learn(
        self,
        holder_id: str,
        prop: Proposition,
        *,
        turn: int = 0,
        confidence: float = 1.0,
        source_event_id: str | None = None,
    ) -> Knowledge:
        """显式登记一条 KNOWN 真知(等价于"被可信地告知/确认")。"""
        k = Knowledge(
            holder_id=holder_id,
            proposition=prop,
            confidence=confidence,
            status=KnowledgeStatus.KNOWN,
            source_event_id=source_event_id,
            acquired_turn=turn,
            last_accessed_turn=turn,
        )
        self.add(k)
        return k

    def deceive(
        self,
        holder_id: str,
        prop: Proposition,
        *,
        turn: int = 0,
        confidence: float = 1.0,
        source_event_id: str | None = None,
    ) -> Knowledge:
        """植入一条 false_belief(被骗 / 误解)—— 与 Canon 矛盾也照存(§4.1)。"""
        k = Knowledge(
            holder_id=holder_id,
            proposition=prop,
            confidence=confidence,
            status=KnowledgeStatus.FALSE,
            source_event_id=source_event_id,
            acquired_turn=turn,
            last_accessed_turn=turn,
        )
        self.add(k)
        return k

    # ---- KnowledgeBackend 端口(供 memory 挂接,开发文档 §5.5 / ADR 0006)----

    def active_knowledge(self) -> list[Knowledge]:
        """所有未盖章的知识(status != FORGOTTEN),含 false_belief。

        返回**实时引用**(条目即对象,记忆就地改写其 salience 等字段);插入序稳定。
        `_revise` 保证每键至多一条活跃记录,故此处不含重复活跃幻影。
        """
        return [k for k in self._records.values() if k.status is not KnowledgeStatus.FORGOTTEN]

    def get(self, kid: str) -> Knowledge | None:
        """按 id 取知识;不存在返回 None(区别于"被盖章遗忘",§5.2 的 A/B 两态)。"""
        return self._records.get(kid)

    def memory_profile(self, holder_id: str) -> MemoryProfile:
        """某角色的记忆参数(主角/龙套分层,§5.4)。取自 Canon 里的角色档案。"""
        ch = self._canon.snapshot().characters.get(holder_id)
        return ch.memory if ch is not None else MemoryProfile()

    # ---- 投影 --------------------------------------------------------------

    def project(self, view_for: str, perceivable_now: list[Event] | None = None) -> WorldView:
        return build_world_view(self._canon, self, view_for, perceivable_now)

    # ---- 传播 --------------------------------------------------------------

    def propagate(self, events: list[Event]) -> list[Knowledge]:
        """谁感知 → 新增知识。覆盖 move/kill/give 的核心命题;见证真相会经
        `add` 的信念修正自动盖掉相矛盾的旧信念(含 false_belief)。
        """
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
    # M7 涌现知识桥:公开涌现时与 SPAWN_* 同批落一条 PERCEIVE,使见证者经既有 witness→knowledge
    # 机制合法 knows 新实体(远处角色无此事件故不泄露;sealed 涌现 witnesses=[] 不发桥)。见 ADR 0012。
    if e.kind == EventKind.PERCEIVE and e.payload.get("perceived"):
        return Proposition.make(
            e.payload["perceived"], e.payload.get("predicate", "location"), e.payload.get("object")
        )
    return None
