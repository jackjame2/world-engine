"""回合时钟 —— 见开发文档 §8.3。"""
from __future__ import annotations


class Clock:
    """单调递增的回合计数器。"""

    def __init__(self, turn: int = 0) -> None:
        self._turn = turn

    @property
    def turn(self) -> int:
        return self._turn

    def tick(self) -> int:
        """推进一回合,返回新的回合数。"""
        self._turn += 1
        return self._turn
