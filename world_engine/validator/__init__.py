"""核对管线(validator)—— 见开发文档 §7。

"写不崩"的心脏:propose → extract → check → 裁决 → commit / stall。
M1 先做硬规则:生死 / 位置 / 持有 / 认知边界成员判定。软核对(LLM)留待 M5。
"""
