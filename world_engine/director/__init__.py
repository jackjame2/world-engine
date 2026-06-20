"""导演系统(M4)—— 见开发文档 §6。

世界背后坐着一个玩家看不见的"导演"。它管三件事:
  1. **排队改世界**(单写者事务):一切写入只经导演串行落盘。
  2. **悄悄推剧情**(dramaturge):基于节奏/张力安排相遇、加张力。
  3. **生成连作者都不知道的秘密**(sealed 分区):懒生成 + 择机 reveal。

本模块自包含,只依赖 M0 的 canon / store / schemas / llm,
不反向依赖 engine / cli(满足开发文档 §2.3 的有向无环)。
"""
from __future__ import annotations

from world_engine.director.base import Director, Transaction
from world_engine.director.dramaturge import Dramaturge, DramaturgeConfig, StoryState, StoryThread
from world_engine.director.secrets import Secret, SecretConstraint, SecretManager
from world_engine.director.story_director import DirectorConfig, StagedTransaction, StoryDirector

__all__ = [
    "Director",
    "Transaction",
    "StoryDirector",
    "StagedTransaction",
    "DirectorConfig",
    "Dramaturge",
    "DramaturgeConfig",
    "StoryState",
    "StoryThread",
    "SecretManager",
    "SecretConstraint",
    "Secret",
]
