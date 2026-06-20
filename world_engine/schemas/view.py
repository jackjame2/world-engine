"""WorldView:某个角色"眼中的世界" —— 见开发文档 §4.2。

这是生成与渲染的唯一上下文来源。
关键:sealed 内容 与 他人私有知识,永不出现在这里。

注:`project()` 的实现属于脊柱 `epistemics`,在 M1 落地;
M0 仅定义此投影结果的数据结构。
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from world_engine.schemas.entities import Character
from world_engine.schemas.events import Event
from world_engine.schemas.facts import Proposition


class WorldView(BaseModel):
    viewer_id: str
    visible_self: Character
    location_name: str | None = None  # 当前所在地点的名字(投影时填入,便于渲染)
    visible_others: list[Character] = Field(default_factory=list)  # 只含感知范围内的他人
    known_facts: list[Proposition] = Field(default_factory=list)  # 只含该角色 KNOWN 的命题
    perceivable_now: list[Event] = Field(default_factory=list)  # 此刻当场可感知的事件

    def render(self) -> str:
        """把视角投影渲染成给玩家看的朴素文字(M0 占位实现,M1 起逐步丰富)。"""
        lines: list[str] = []
        me = self.visible_self
        loc = self.location_name or me.location_id or "(无名之地)"
        lines.append(f"你是 {me.name},此刻位于 {loc}。")
        if self.visible_others:
            names = "、".join(o.name for o in self.visible_others)
            lines.append(f"在场的还有:{names}。")
        else:
            lines.append("四下无人。")
        if self.known_facts:
            lines.append(f"你知道的事:{len(self.known_facts)} 条。")
        return "\n".join(lines)
