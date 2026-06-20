"""核对管线:extract → hard → 裁决 —— 见开发文档 §7.1。

M1 只跑硬规则(确定性)。软核对(受限 LLM + grounding + 交叉裁判)留待 M5。
裁决:有硬违例 → reject(带结构化理由,供"带理由重写");否则 pass。
STALL 由编排层在重试耗尽时给出(见 engine.loop)。
"""
from __future__ import annotations

from world_engine.schemas.generation import Claim, ValidationResult
from world_engine.validator.base import PASS, REJECT
from world_engine.validator.rules import DEFAULT_HARD_RULES


def validate(claims: list[Claim], canon, epi, rules=None) -> ValidationResult:
    rules = DEFAULT_HARD_RULES if rules is None else rules
    violations = []
    for rule in rules:
        violations.extend(rule.check(claims, canon, epi))
    verdict = PASS if not violations else REJECT
    return ValidationResult(verdict=verdict, violations=violations)
