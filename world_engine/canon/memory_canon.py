"""Canon 的内存实现(M0)—— 见开发文档 §3.5、路线图 M0。

持有一个 `WorldState`,以账本折叠维护它;`query` 对状态做关系运算,
返回三值结果。这是 §7 硬核对得以"降维成集合/关系运算"的地基。
"""
from __future__ import annotations

from world_engine.schemas.common import LifeStatus, TruthValue
from world_engine.schemas.entities import Character
from world_engine.schemas.events import Event
from world_engine.schemas.facts import Proposition
from world_engine.schemas.world import WorldState

# query() 当前能确定性裁决的"封闭"谓词。其余谓词一律 UNKNOWN(fail-safe)。
_CLOSED_PREDICATES = frozenset({"status", "location", "holds"})


class MemoryCanon:
    """内存版事实权威。实现 `canon.base.Canon` 协议。"""

    def __init__(self, state: WorldState | None = None) -> None:
        self._state: WorldState = state if state is not None else WorldState()

    # ---- 构造助手 ----------------------------------------------------------

    @classmethod
    def from_events(cls, events: list[Event]) -> "MemoryCanon":
        """直接由账本回放出一个 Canon —— 与 Store.replay 同源,保证一致。"""
        return cls(WorldState.replay(events))

    # ---- 读 ----------------------------------------------------------------

    def character(self, cid: str) -> Character:
        try:
            return self._state.characters[cid]
        except KeyError as exc:  # 显式失败,绝不返回"空角色"蒙混过关
            raise KeyError(f"未知角色 id: {cid}") from exc

    def has_character(self, cid: str) -> bool:
        return cid in self._state.characters

    def query(self, prop: Proposition) -> TruthValue:
        """三值查询:真 / 假 / 未知。

        - 封闭谓词(status/location/holds)对存在的主体给出 真/假;
        - 主体不存在、或谓词超出当前可裁决范围 → 一律 **UNKNOWN**。
          (fail-safe:拿不准就说"不知道",绝不假装"为假"。)
        """
        if prop.predicate not in _CLOSED_PREDICATES:
            return TruthValue.UNKNOWN

        ch = self._state.characters.get(prop.subject)
        if ch is None:
            return TruthValue.UNKNOWN

        if prop.predicate == "status":
            if ch.life is LifeStatus.UNKNOWN:
                return TruthValue.UNKNOWN  # 生死未知 ≠ "为假"(第三铁律,开发文档 §1.3/§3.3)
            return _bool_to_tv(ch.life.value == prop.object)

        if prop.predicate == "location":
            if ch.location_id is None:
                return TruthValue.UNKNOWN  # 位置未知 ≠ "不在那里"
            return _bool_to_tv(ch.location_id == prop.object)

        if prop.predicate == "holds":
            # 权威以 item.holder_id 为准;Character.inventory 只是派生缓存,可能滞后。
            item = self._state.items.get(prop.object) if isinstance(prop.object, str) else None
            if item is None:
                return TruthValue.UNKNOWN  # 不认识这个物品 → 未知(fail-safe)
            return _bool_to_tv(item.holder_id == prop.subject)

        return TruthValue.UNKNOWN  # 理论不可达,守门

    def snapshot(self) -> WorldState:
        """当前状态的独立深拷贝(含 sealed)。"""
        return self._state.copy_deep()

    # ---- 写(唯一入口)-----------------------------------------------------

    def apply(self, events: list[Event]) -> None:
        """追加事件并更新状态。

        M0 直接调用即可;M4 起此方法只应由导演事务 `commit` 触达(单写者)。
        """
        for e in events:
            self._state.apply_event(e)


def _bool_to_tv(value: bool) -> TruthValue:
    return TruthValue.TRUE if value else TruthValue.FALSE
