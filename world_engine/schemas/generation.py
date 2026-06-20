"""Claim / ProposedNarration / Violation / ValidationResult —— 见开发文档 §7 / §9.2。

注:生成与核对的实现分别在 M1 落地;此处先定义贯穿核对管线的数据结构。
"""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from world_engine.schemas.events import Event
from world_engine.schemas.facts import Proposition


class ClaimType(str, Enum):
    STATE_CHANGE = "state_change"  # 声称发生的状态变更
    KNOWS = "knows"  # 角色表现得"知道"某命题
    ASSERTION = "assertion"  # 文本陈述的事实
    DIALOGUE = "dialogue"  # 台词
    # M7 涌现式生成:运行时自发铸造新实体的存在性 / 引用 / 降生声明(只供 GenesisRule 裁决,
    # 其余硬规则按 type 一律跳过;见 ADR 0012)。
    SPAWN = "spawn"  # (id, "exists"/"at_location"/"connects"/"held_by"/"born_life"/"sealed", …)
    SPAWN_INTRODUCED = "spawn_introduced"  # 某在场角色"引荐"新实体(by=引荐者, object=新实体 id)


class Claim(BaseModel):
    type: ClaimType
    by: str | None = None  # 哪个角色作出/表现
    proposition: Proposition


class ProposedNarration(BaseModel):
    actor_id: str
    text: str  # 生成的叙事/台词
    intent: list[Event] = Field(default_factory=list)  # 这段叙事"声称发生"的状态变更


class Violation(BaseModel):
    """一条核对违例。带结构化理由,供"带理由重写"(开发文档 §7.1)。"""

    rule: str  # 触发的规则名
    severity: str  # "hard" | "soft"
    reason: str
    proposition: Proposition | None = None


class ValidationResult(BaseModel):
    verdict: str  # "pass" | "reject" | "stall"
    violations: list[Violation] = Field(default_factory=list)
