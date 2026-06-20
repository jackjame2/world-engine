"""Rule 协议与裁决类型 —— 见开发文档 §7.3。

Violation / ValidationResult 定义在 schemas/generation.py(叶子层);此处只定义
规则插件接口与裁决常量,避免领域模型与业务规则纠缠。
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from world_engine.schemas.generation import Claim, Violation

# 裁决
PASS = "pass"
REJECT = "reject"
STALL = "stall"


@runtime_checkable
class Rule(Protocol):
    name: str
    severity: str  # "hard" | "soft"

    def check(self, claims: list[Claim], canon, epi) -> list[Violation]:
        """对一批声明做核对,返回违例列表(空 = 通过)。"""
        ...
