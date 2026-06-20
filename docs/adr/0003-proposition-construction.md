# ADR 0003:Proposition 的构造方式

- 状态:已接受
- 日期:2026-06-20

## 背景

开发文档 §7.3 的规则示例里用**位置参数**构造命题,如
`Proposition(c.by, "status", "dead")`。但 Pydantic v2 的 `BaseModel` 默认
**只接受关键字参数**,位置参数会直接报错。

## 决策

- `Proposition`/`Fact` 保持标准 Pydantic 关键字构造:
  `Proposition(subject=..., predicate=..., object=...)`。
- 额外提供类方法 `Proposition.make(subject, predicate, object=None)` 作为
  简短等价物,供规则等高频构造点使用,保持与文档示例近似的简洁度。
- 额外提供 `Proposition.key()` 返回可哈希三元组,供 §4.5 认知边界的
  **集合成员判定**(`proposition ∈ Known(NPC)`)使用。

## 后果

- 好:既符合 Pydantic 规范,又保留文档示例的书写手感;为 M1 的硬规则与
  M2 的认知集合运算铺好底座。
- 注意:M1 落地规则时,统一使用 `Proposition.make(...)`,不要写位置参数。
