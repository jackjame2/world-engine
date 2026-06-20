"""EpistemicStore 协议 —— 见开发文档 §4.2。

注:文档里 `project(self, view_for)` 的签名隐含"能读到世界"。本实现让
EpistemicStore 依赖 `canon`(符合 §2.3 的 epistemics → canon 方向),
因此 `knows`/`project` 可从 Canon 读取在场/位置等可感知事实。
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from world_engine.schemas.events import Event
from world_engine.schemas.facts import Proposition
from world_engine.schemas.knowledge import Knowledge
from world_engine.schemas.view import WorldView


@runtime_checkable
class EpistemicStore(Protocol):
    def knows(self, holder_id: str, prop: Proposition) -> bool:
        """集合成员判定:命题是否在该角色的认知边界内(开发文档 §4.5)。

        M1/M2 语义为**对象无关**的"够得着"(按 主体+谓词 的可达性);命题对不对
        交给 §7 的 Location/LifeStatus 规则。判"会不会主张某条精确命题"用 ``believes``。
        """
        ...

    def believes(self, holder_id: str, prop: Proposition) -> bool:
        """该角色会不会**主张**这条精确命题(真知道 ∪ false_belief ∪ 当场可感知)。

        M2 新增。认知核对(EpistemicLeakRule)以此判泄密:说自己真心相信(哪怕错)
        的事不算泄密,说自己根本没接触过的事才算(开发文档 §4.1 / §4.4)。
        """
        ...

    def add(self, k: Knowledge) -> None:
        """登记一条知识(显式获得 / 传播而来)。"""
        ...

    def forget(self, kid: str, turn: int, reason: str) -> None:
        """盖章遗忘(tombstone),不删除(开发文档 §5.2)。"""
        ...

    def project(self, view_for: str, perceivable_now: list[Event] | None = None) -> WorldView:
        """★ 玩家与 NPC 共用的视角投影。sealed 与他人私有知识永不出现。"""
        ...

    def propagate(self, events: list[Event]) -> list[Knowledge]:
        """谁感知 → 新增知识(开发文档 §4.2)。M1 为最小版。"""
        ...
