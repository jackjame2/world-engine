"""核对管线 `validator` —— 见开发文档 §7。

M5「加固核对」在此落地**增量**部分(M1 已铺好 base/pipeline 的最小版与
生死/位置/认知边界三条硬规则;此处只新增 M5 真正多出来的能力):

  - 扩硬规则面积:`rules.possession`(持有一致)、`rules.timeline`(时序一致)
  - 软核对带 grounding + 交叉裁判:`soft.GroundedSoftChecker`
  - 崩坏率 / 软核对触发率 指标看板:`metrics.ValidationMetrics`
  - 把上面串成的加固版管线:`pipeline.ValidationPipeline`

设计约束(为「多 worktree 并行、M1–M4 稍后合并」而生):
  本包**只依赖协议与 schemas 叶子层**,不 import M1 的 `epistemics` / 具体
  规则模块。认知边界以**结构化协议** `KnowsView` 表达(Python Protocol 是
  结构化的,真实 `EpistemicStore` 天然满足它),从而 M5 可独立编译、独立单测,
  待 M1 合并后零改动接上(`pipeline.build_default_pipeline` 会自动发现 M1 规则)。
"""
from __future__ import annotations

from world_engine.validator.base import (
    CanonView,
    HardRule,
    KnowsView,
    Rule,
    Severity,
    Verdict,
    decide_verdict,
)

__all__ = [
    "CanonView",
    "HardRule",
    "KnowsView",
    "Rule",
    "Severity",
    "Verdict",
    "decide_verdict",
]
