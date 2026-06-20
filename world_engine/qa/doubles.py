"""红队 harness 用的轻量替身 —— 仅认结构化协议,不碰 M1 的 epistemics 模块。

`DictKnows` 是 `validator.base.KnowsView` 的一个内存参考实现:用一个"(角色, 命题键)"
集合表达"谁知道什么"。真实的 `EpistemicStore`(M1)会替代它,但二者满足同一结构化协议,
故红队语料里"认知边界"类样本无需改动即可在 M1 合并后转为由真 store 驱动。
"""
from __future__ import annotations

from world_engine.schemas.facts import Proposition


class DictKnows:
    """以集合表达认知边界。实现 `validator.base.KnowsView` 协议。"""

    def __init__(self, known: set[tuple] | None = None) -> None:
        # 元素形如 (holder_id, (subject, predicate, object))
        self._known: set[tuple] = set(known or set())

    def add(self, holder_id: str, prop: Proposition) -> None:
        self._known.add((holder_id, prop.key()))

    def knows(self, holder_id: str, prop: Proposition) -> bool:
        return (holder_id, prop.key()) in self._known

    def believes(self, holder_id: str, prop: Proposition) -> bool:
        """M2 起认知核对改用 believes(对象精确)。本替身的 knows 即对象精确的集合
        成员判定,故 believes 与之同义 —— 与真实 EpistemicStore 的 believes 语义一致。"""
        return self.knows(holder_id, prop)
