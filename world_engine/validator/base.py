"""Rule 协议与裁决类型 —— 见开发文档 §7.3。

Violation / ValidationResult 定义在 schemas/generation.py(叶子层);此处只定义
规则插件接口、裁决常量,以及 M5 为「不强耦合 epistemics 具体实现」而采用的两个
**窄结构化协议**(CanonView / KnowsView)。

为什么用窄协议而不是直接 import `canon.Canon` / `epistemics.EpistemicStore`?
  Python `Protocol` 是**结构化**的:只要对象有同名方法即满足,无需继承、无需 import。
  真实 `MemoryCanon` 天然满足 `CanonView`(有 query/character/snapshot);
  真实 `EpistemicStore` 天然满足 `KnowsView`(有 knows)。M5 的新规则/软核对只认这两件
  最小能力,既能独立单测,又能与脊柱实现零改动接上。
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from world_engine.schemas.common import TruthValue
from world_engine.schemas.entities import Character
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, Violation
from world_engine.schemas.world import WorldState

# 裁决(模块级常量;engine.loop 依赖 PASS/REJECT/STALL)
PASS = "pass"
REJECT = "reject"
STALL = "stall"


class Severity:
    HARD = "hard"
    SOFT = "soft"


class Verdict:
    """裁决常量的命名空间形式(与模块级 PASS/REJECT/STALL 同值,便于 M5 代码引用)。"""

    PASS = PASS
    REJECT = REJECT
    STALL = STALL


@runtime_checkable
class Rule(Protocol):
    name: str
    severity: str  # "hard" | "soft"

    def check(self, claims: list[Claim], canon, epi) -> list[Violation]:
        """对一批声明做核对,返回违例列表(空 = 通过)。"""
        ...


# ---- 窄结构化协议:M5 规则/软核对只认这两件最小能力 ------------------------


@runtime_checkable
class CanonView(Protocol):
    """规则需要的最小 Canon 读能力。真实 `MemoryCanon` 天然满足。"""

    def query(self, prop: Proposition) -> TruthValue:
        """三值查询:真 / 假 / 未知。"未知"绝不等同"为假"(第三铁律)。"""
        ...

    def character(self, cid: str) -> Character: ...

    def snapshot(self) -> WorldState:
        """当前世界状态的独立拷贝(时序规则借此读当前回合)。"""
        ...


@runtime_checkable
class KnowsView(Protocol):
    """规则需要的最小认知边界读能力。真实 `EpistemicStore` 天然满足。"""

    def knows(self, holder_id: str, prop: Proposition) -> bool: ...

    def believes(self, holder_id: str, prop: Proposition) -> bool:
        """对象精确 + false_belief 的"会不会主张"判定(M2 起 EpistemicLeakRule 用它)。"""
        ...


# ---- 硬规则便捷基类(可选;直接实现 Rule 协议同样被管线接受)----------------


class HardRule:
    """硬规则便捷基类:固定 ``severity='hard'`` 并提供违例构造助手。"""

    name: str = "hard_rule"
    severity: str = Severity.HARD

    def check(self, claims: list[Claim], canon, epi) -> list[Violation]:  # pragma: no cover
        raise NotImplementedError

    def violation(self, reason: str, prop: Proposition | None = None) -> Violation:
        return Violation(rule=self.name, severity=self.severity, reason=reason, proposition=prop)


def decide_verdict(violations: list[Violation]) -> str:
    """违例集合 → 单次裁决(不含 stall 升级,那是 engine 在重试耗尽时给出)。

    任何违例(hard 或 soft)都触发 ``reject``——fail-closed(§1.3 / §7.1)。
    """
    return PASS if not violations else REJECT
