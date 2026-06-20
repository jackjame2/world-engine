"""ids、枚举、三值逻辑 —— 见开发文档 §3.3。"""
from __future__ import annotations

import uuid
from enum import Enum


def new_id(prefix: str) -> str:
    """生成带前缀的短 id,例:``char_1a2b3c4d5e6f``。"""
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class LifeStatus(str, Enum):
    ALIVE = "alive"
    DEAD = "dead"
    UNKNOWN = "unknown"


class TruthValue(str, Enum):
    """三值逻辑:Canon 查询的返回。

    关键:**"未知" 与 "为假" 必须区分**(开发文档 §3.3)。
    "不知道某命题成立" ≠ "知道某命题不成立"。
    """

    TRUE = "true"
    FALSE = "false"
    UNKNOWN = "unknown"
