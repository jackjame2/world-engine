"""导演(director)—— 见开发文档 §6。

世界背后坐着一个玩家看不见的"导演"。它管三件事:
  1. **排队改世界**(单写者事务):一切写入只经导演 ``commit → canon.apply`` 串行落盘。
  2. **悄悄推剧情**(dramaturge):基于节奏/张力安排相遇、加张力。
  3. **生成连作者都不知道的秘密**(sealed 分区):懒生成 + 择机 reveal。

两套实现并存,共用 §6.1 的 ``Director`` / ``Transaction`` 协议:
  - **M1 最小版** ``SimpleDirector`` / ``SimpleTransaction``:单 NPC、无冲突检测、
    activate = 同场在世非 sealed 的 NPC。turn loop(engine)当前用它。
  - **M4 完整版** ``StoryDirector`` / ``StagedTransaction``:多 NPC FIFO 排队 + 写-写
    冲突决议、dramaturge 剧情推进、sealed 秘密懒生成/reveal。可直接顶替 M1 版接入 turn loop。
"""
from __future__ import annotations

from world_engine.director.base import Director, Transaction
from world_engine.director.director import SimpleDirector
from world_engine.director.dramaturge import Dramaturge, DramaturgeConfig, StoryState, StoryThread
from world_engine.director.secrets import Secret, SecretConstraint, SecretManager
from world_engine.director.story_director import DirectorConfig, StagedTransaction, StoryDirector
from world_engine.director.transaction import SimpleTransaction

__all__ = [
    # 协议
    "Director",
    "Transaction",
    # M1 最小版
    "SimpleDirector",
    "SimpleTransaction",
    # M4 完整版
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
