"""Worldsmith 端口 + 涌现请求/提案数据模型 —— 见 ADR 0012 / 开发文档 §6 / §9。

把"运行时自发生成新角色 / 新场景"拆成两段、各归其位(镜像既有 ``Dramaturge.decide``
的确定性 vs ``produce`` 的 LLM 措辞):
  - ``GenesisRequest``:由确定性 ``GenesisPolicy`` 产出的"何时 / 造什么(结构与拓扑)"。
  - ``GenesisProposal``:由 ``Worldsmith`` 产出的"具体内容"(SPAWN_* 事件 + 供核对的声明)。

``Worldsmith`` 是**提议者**而非写者:它只 ``propose``,真正落盘仍只经 ``director.commit``
单写者门、且先过含 ``GenesisRule`` 的核对管线(第一 / 第二铁律)。``propose`` 永不抛异常,
"无相容候选 / 生成失败"一律返回 ``None``(fail-safe,镜像 ``secrets.lazy_generate``)。
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field

from world_engine.schemas.events import Event
from world_engine.schemas.generation import Claim


class ExpansionConfig(BaseModel):
    """涌现节奏旋钮(默认**关闭**:不显式开启则世界行为与 M1–M6 字节级一致)。"""

    enabled: bool = False
    min_expansion_interval: int = 3        # 两次涌现之间至少隔几回合(防"凭空冒人"刷屏)
    populate_when_stage_empty: bool = True  # 玩家身处空场时,自发引入一位新人物
    max_population: int = 12                # 涌现产出的实体总数上限(防无限膨胀)


class GenesisRequest(BaseModel):
    """一次涌现的确定性"工单":由 policy 决定,交给 Worldsmith 填内容。"""

    turn: int
    trigger: str                            # "stage_empty" | ...(确定性触发源,可审计)
    kind: str                               # EventKind.SPAWN_* 之一
    anchor_location_id: str | None = None   # 落点 / 回连的真实已知地点
    witnesses: list[str] = Field(default_factory=list)  # 公开涌现的见证者(玩家 + 在场)
    context_hint: str | None = None         # 给 LLM 的投影邻域摘要(绝不含 Canon 全量)
    seed: str = ""                          # 确定性种子(含 turn/trigger/anchor/population)
    sealed: bool = False                    # True=秘密涌现(M7 主路径恒 False)
    introducer_id: str | None = None        # 若由某在场角色"引荐"则记之(可选)


class GenesisProposal(BaseModel):
    """Worldsmith 的产物:待核对、待单写者落盘的一批涌现事件 + 其存在性声明。"""

    events: list[Event] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    reason: str = ""


@runtime_checkable
class Worldsmith(Protocol):
    """涌现内容生成端口。真实 ``LLMWorldsmith`` 与离线 ``StubWorldsmith`` 各实现之。"""

    def propose(self, req: GenesisRequest, canon) -> GenesisProposal | None: ...
