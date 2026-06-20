"""核对管线(validator)—— 见开发文档 §7。

"写不崩"的心脏:propose → extract → check → 裁决 → commit / stall。
M1 做硬规则:生死 / 位置 / 持有 / 认知边界成员判定。
M5 加固:扩硬规则面积(时序 `rules.timeline`)、软核对带 grounding + 交叉裁判
(`soft.GroundedSoftChecker`)、崩坏率/软核对触发率指标看板(`metrics.ValidationMetrics`),
并由 `pipeline.ValidationPipeline` 把硬→短路→软→裁决串成加固版管线。
"""
