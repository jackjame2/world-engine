"""全局配置 —— 见开发文档 §11。

集中存放可调参数。M0 只需最少几项,后续里程碑逐步扩充
(记忆衰减阈值、核对重试上限、导演节奏参数等)。
"""
from __future__ import annotations

from pydantic import BaseModel


class Settings(BaseModel):
    # 核对:带理由重写的最大次数(开发文档 §8.3,M1 起生效)
    max_validation_retries: int = 2

    # 记忆:遗忘候选阈值与宽限窗口(开发文档 §5,M3 起生效)
    forget_salience_threshold: float = 0.1
    forget_grace_turns: int = 5

    # 存储:账本文件默认路径(None = 纯内存)
    ledger_path: str | None = None


DEFAULT_SETTINGS = Settings()
