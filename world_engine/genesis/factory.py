"""涌现装配 —— ``make_worldsmith`` / ``make_genesis``(镜像 ``llm/factory.py``)。

默认 ``protocol='stub'`` 返回离线 ``StubWorldsmith``,使既有装配 / 测试保持离线确定;
``protocol='llm'`` 返回复用真实 provider 的 ``LLMWorldsmith``。``Genesis`` 是注入 ``Engine`` 的
小门面:把"确定性决策(policy)+ LLM 措辞(worldsmith)"打成一束。
"""
from __future__ import annotations

from dataclasses import dataclass

from world_engine.genesis.base import ExpansionConfig, Worldsmith
from world_engine.genesis.policy import GenesisPolicy
from world_engine.genesis.stub import StubWorldsmith
from world_engine.genesis.worldsmith import LLMWorldsmith


def make_worldsmith(provider=None, protocol: str = "stub") -> Worldsmith:
    proto = (protocol or "stub").lower()
    if proto == "stub" or provider is None:
        return StubWorldsmith()
    if proto == "llm":
        return LLMWorldsmith(provider)
    raise ValueError(f"未知 worldsmith protocol: {protocol!r}(可选:stub | llm)")


@dataclass
class Genesis:
    """注入 ``Engine`` 的涌现门面:policy(何时 / 造什么)+ worldsmith(造成什么样)。"""

    policy: GenesisPolicy
    worldsmith: Worldsmith


def make_genesis(
    provider=None,
    config: ExpansionConfig | None = None,
    protocol: str = "stub",
) -> Genesis:
    """一行装出一束涌现能力:确定性 policy + 指定 worldsmith。"""
    return Genesis(policy=GenesisPolicy(config), worldsmith=make_worldsmith(provider, protocol))
