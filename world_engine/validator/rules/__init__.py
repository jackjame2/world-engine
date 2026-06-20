"""硬规则插件 —— 见开发文档 §7.3。

每条规则把一类"矛盾判断"降维成对 Canon / 认知边界的关系/成员运算,
确定性、可单测、不需要"感觉"。

M1:生死 / 位置 / 持有 / 认知边界成员判定。
M2(脊柱做扎实):触及(`epistemic_reach`,状态变更的认知覆盖)。
M5(加固·扩硬规则面积):时序一致(`timeline`)。
"""
from world_engine.validator.rules.epistemic_leak import EpistemicLeakRule
from world_engine.validator.rules.epistemic_reach import EpistemicReachRule
from world_engine.validator.rules.genesis import GenesisRule
from world_engine.validator.rules.life_status import LifeStatusRule
from world_engine.validator.rules.location import LocationRule
from world_engine.validator.rules.possession import PossessionRule
from world_engine.validator.rules.timeline import TimelineRule

# 默认硬规则集合(认知边界最重要,放第一位)。
# M2 增补 EpistemicReachRule(状态变更的认知覆盖);M5 扩入 TimelineRule(时序一致);
# M7 末位扩入 GenesisRule(涌现实体的一致性收口 —— 只认 SPAWN 声明,对既有回合零干涉)。
DEFAULT_HARD_RULES = [
    EpistemicLeakRule(),
    EpistemicReachRule(),
    LifeStatusRule(),
    LocationRule(),
    PossessionRule(),
    TimelineRule(),
    GenesisRule(),
]

__all__ = [
    "EpistemicLeakRule",
    "EpistemicReachRule",
    "GenesisRule",
    "LifeStatusRule",
    "LocationRule",
    "PossessionRule",
    "TimelineRule",
    "DEFAULT_HARD_RULES",
]
