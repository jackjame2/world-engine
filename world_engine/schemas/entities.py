"""实体:Persona / MemoryProfile / Character / Location / Item —— 见开发文档 §3.3。"""
from __future__ import annotations

from pydantic import BaseModel, Field

from world_engine.schemas.common import LifeStatus, new_id


class Persona(BaseModel):
    """性格档案 —— 软核对的权威。生成的言行需与此一致(开发文档 §3.3 / §7.2)。"""

    summary: str
    traits: list[str] = Field(default_factory=list)  # ["谨慎", "记仇", "护短"]
    speech_style: str = ""
    values: list[str] = Field(default_factory=list)


class MemoryProfile(BaseModel):
    """记忆参数 —— 区分主角与龙套(开发文档 §5.4)。"""

    retention: float = 0.5  # 0..1,越高越不易忘
    capacity: int = 200  # 活跃知识条目软上限
    decay_rate: float = 0.05  # 每回合 salience 衰减


class Character(BaseModel):
    id: str = Field(default_factory=lambda: new_id("char"))
    name: str
    persona: Persona
    life: LifeStatus = LifeStatus.ALIVE
    location_id: str | None = None
    inventory: list[str] = Field(default_factory=list)  # item ids
    is_player: bool = False
    memory: MemoryProfile = Field(default_factory=MemoryProfile)
    sealed: bool = False  # 是否属于"尚未揭示的秘密"(开发文档 §6.3)


class Location(BaseModel):
    id: str = Field(default_factory=lambda: new_id("loc"))
    name: str
    parent_id: str | None = None
    connections: list[str] = Field(default_factory=list)  # 相邻 location ids


class Item(BaseModel):
    id: str = Field(default_factory=lambda: new_id("item"))
    name: str
    holder_id: str | None = None  # 角色 id
    location_id: str | None = None  # 或落在某地
    sealed: bool = False
