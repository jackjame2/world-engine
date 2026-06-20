"""涌现实体的确定性 id 派生 —— 见 ADR 0012 / 开发文档 §3.3 / §10.2。

运行期涌现(M7)绝不能用 ``schemas.common.new_id()`` 的 uuid4:那会让"同一提案在重试 /
账本回放下落到不同 id",破坏「账本回放 == Canon 快照」这条核心不变量,也破坏单写者写入格
``(("exists", id))`` 的幂等。改用对 (回合, 触发源, 种类, 名字) 的内容散列,使**同一内容恒得
同一 id**;跨回合因 turn 不同而自然不同(不做跨回合身份去重,显式 out-of-scope)。运行期零熵
——不触碰 random / uuid / os.urandom。
"""
from __future__ import annotations

from hashlib import blake2s

from world_engine.schemas.events import EventKind

_PREFIX_BY_KIND = {
    EventKind.SPAWN_CHARACTER.value: "char",
    EventKind.SPAWN_LOCATION.value: "loc",
    EventKind.SPAWN_ITEM.value: "item",
}


def genesis_id(turn: int, trigger: str, kind: str, name: str) -> str:
    """对涌现实体取确定性 id:``{前缀}_{blake2s(种子)[:12]}``。

    种子串含全部决定性输入,确保纯函数性(同入参恒等、异入参极大概率不同)。
    前缀按实体种类取(char/loc/item),与 ``new_id`` 的可读前缀风格一致。
    """
    prefix = _PREFIX_BY_KIND.get(kind, "ent")
    seed = f"{turn}|{trigger}|{kind}|{name}"
    digest = blake2s(seed.encode("utf-8"), digest_size=6).hexdigest()
    return f"{prefix}_{digest}"
