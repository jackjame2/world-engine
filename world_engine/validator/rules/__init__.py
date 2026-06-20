"""硬规则插件 —— 见开发文档 §7.3 / §11。

M1 负责:`epistemic_leak`(认知边界,★最重要)、`life_status`(生死)、`location`(位置)。
M5 新增:`possession`(持有一致)、`timeline`(时序一致)。

各规则互相独立、都实现 `validator.base.Rule` 协议,由 `pipeline` 统一调度。
"""
from __future__ import annotations

from world_engine.validator.rules.possession import PossessionRule
from world_engine.validator.rules.timeline import TimelineRule

__all__ = ["PossessionRule", "TimelineRule"]
