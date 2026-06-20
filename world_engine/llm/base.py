"""LLMProvider 协议 —— 见开发文档 §9.1 / §9.2。

三类调用,职责分明:
  - narrate:产出给玩家看的文字 / NPC 的言行。
  - extract:把生成文本拆成结构化声明(硬核对的前提)。
  - judge:只问窄问题,且必须带 grounding 事实(受限软核对)。
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class LLMProvider(Protocol):
    def narrate(self, prompt: str) -> str: ...

    def extract(self, text: str, schema: dict) -> list[dict]:
        """文本 → 结构化声明。"""
        ...

    def judge(self, question: str, grounding: list[dict]) -> bool:
        """受限软核对:窄问题 + grounding,返回是否通过。"""
        ...
