"""Proposition / Fact —— 见开发文档 §3.3 / §3.4。

命题尽量三元组化 (subject, predicate, object),以便做"硬核对"(集合/关系运算)。
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from world_engine.schemas.common import new_id

# object 允许的标量类型
PropObject = str | int | bool | None


class Proposition(BaseModel):
    """一条可判定的命题,尽量三元组化,以便做硬核对。"""

    subject: str  # entity id
    predicate: str  # "status" | "location" | "holds" | "relation:trust" ...
    object: PropObject = None

    model_config = {"frozen": False}

    @classmethod
    def make(cls, subject: str, predicate: str, object: PropObject = None) -> "Proposition":
        """便捷构造。

        开发文档示例里用位置参数 ``Proposition(a, b, c)`` 构造,但 Pydantic
        模型默认只接受关键字参数;此处提供 ``make`` 作为简短等价物
        (决策见 docs/adr/0003)。
        """
        return cls(subject=subject, predicate=predicate, object=object)

    def key(self) -> tuple[str, str, PropObject]:
        """值相等的可哈希键 —— 供认知边界的集合成员判定使用(开发文档 §4.5)。"""
        return (self.subject, self.predicate, self.object)


class Fact(Proposition):
    """落进 Canon 的、有来源的命题。"""

    id: str = Field(default_factory=lambda: new_id("fact"))
    source_event_id: str | None = None
    sealed: bool = False
