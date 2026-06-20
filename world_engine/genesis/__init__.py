"""涌现式生成(M7)—— 让世界自发长出新角色 / 新场景,而非只有作者预置的"死"设定。

见 ADR 0012(运行时生成下沉为事务化 SPAWN_* 提案)/ 开发文档 §6.3 / §13.6。
三铁律落点:LLM 提议、Canon 裁决(``Worldsmith`` 只 propose,``GenesisRule`` + 单写者落盘把关);
fail-closed(拿不准不生成 / 不相容即拒);涌现实体同样是"有认知边界的角色"(经 PERCEIVE
知识桥合法入见证者认知,sealed 涌现绝不投影)。
"""
from __future__ import annotations

from world_engine.genesis.base import (
    ExpansionConfig,
    GenesisProposal,
    GenesisRequest,
    Worldsmith,
)
from world_engine.genesis.claims import character_debut_events, claims_from_spawn
from world_engine.genesis.factory import Genesis, make_genesis, make_worldsmith
from world_engine.genesis.ids import genesis_id
from world_engine.genesis.policy import GenesisPolicy
from world_engine.genesis.stub import StubWorldsmith
from world_engine.genesis.worldsmith import LLMWorldsmith

__all__ = [
    "ExpansionConfig",
    "GenesisRequest",
    "GenesisProposal",
    "Worldsmith",
    "GenesisPolicy",
    "StubWorldsmith",
    "LLMWorldsmith",
    "Genesis",
    "make_genesis",
    "make_worldsmith",
    "genesis_id",
    "claims_from_spawn",
    "character_debut_events",
]
