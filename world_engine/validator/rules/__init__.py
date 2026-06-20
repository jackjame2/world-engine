"""硬规则插件 —— 见开发文档 §7.3。

每条规则把一类"矛盾判断"降维成对 Canon / 认知边界的关系/成员运算,
确定性、可单测、不需要"感觉"。
"""
from world_engine.validator.rules.epistemic_leak import EpistemicLeakRule
from world_engine.validator.rules.life_status import LifeStatusRule
from world_engine.validator.rules.location import LocationRule
from world_engine.validator.rules.possession import PossessionRule

# M1 硬规则集合(认知边界最重要,放第一位)
DEFAULT_HARD_RULES = [
    EpistemicLeakRule(),
    LifeStatusRule(),
    LocationRule(),
    PossessionRule(),
]

__all__ = [
    "EpistemicLeakRule",
    "LifeStatusRule",
    "LocationRule",
    "PossessionRule",
    "DEFAULT_HARD_RULES",
]
