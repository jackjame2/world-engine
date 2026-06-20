"""StubProvider —— 先跑通闭环的占位实现(开发文档 §9.1)。

不联网、确定性、可单测。真实模型在后续里程碑替换,业务代码无需改动。
"""
from __future__ import annotations


class StubProvider:
    """确定性桩。实现 `llm.base.LLMProvider` 协议。"""

    def narrate(self, prompt: str) -> str:
        # 回声式占位:返回固定模板,绝不"脑补"出边界外的事实。
        return "(桩叙事) 一切如常,没有新的事情发生。"

    def extract(self, text: str, schema: dict) -> list[dict]:
        # M0 不做真实抽取:返回空声明列表(保守:宁可不抽,也不乱抽)。
        return []

    def judge(self, question: str, grounding: list[dict]) -> bool:
        # 软核对的 fail-closed 默认:桩一律放行(M0 无软核对场景);
        # 真实实现里"拿不准"应判拒绝(开发文档 §7.4)。
        return True
