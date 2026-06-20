"""核对管线的契约层 —— 见开发文档 §7.3。

这里定义**所有规则共享的接口**,以及 M5 为「不强耦合 M1 实现」而采用的两个
**窄结构化协议**(`CanonView` / `KnowsView`)。

为什么用窄协议而不是 import `canon.Canon` / `epistemics.EpistemicStore`?
  - M5 与 M1–M4 在不同 worktree 并行开发,合并时序不定。
  - Python `Protocol` 是**结构化**的:只要对象有同名方法即满足,无需继承、无需 import。
  - 真实的 `MemoryCanon` 天然满足 `CanonView`(有 query/character/snapshot);
    真实的 `EpistemicStore` 天然满足 `KnowsView`(有 knows)。
  - 于是 M5 规则只认「能回答 query / 能回答 knows」这两件最小能力,
    既能在本 worktree 用 stub/真 Canon 单测,又能在 M1 合并后零改动接上。

裁决（verdict）口径与开发文档 §7.1 一致:
  - 只要有 **hard** 违例 → ``reject``(带理由重写;超过重试上限由 engine 升级为 stall)。
  - 无 hard 违例但有 **soft** 违例 → 同样 ``reject``(fail-closed;§1.3)。
  - 无任何违例 → ``pass``。
``stall`` 是 engine 在「重写仍不过」时的升级态(§8.3),不由单次 validate 直接产出。
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from world_engine.schemas.common import TruthValue
from world_engine.schemas.entities import Character
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, Violation
from world_engine.schemas.world import WorldState

# ---- 常量(用字符串而非枚举,与 schemas.generation 里 verdict/severity 的字符串口径一致)----


class Severity:
    HARD = "hard"
    SOFT = "soft"


class Verdict:
    PASS = "pass"
    REJECT = "reject"
    STALL = "stall"


# ---- 窄结构化协议:规则只认这两件最小能力 ----------------------------------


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
    """规则需要的最小认知边界读能力。真实 `EpistemicStore` 天然满足。

    认知边界把"泄密了吗"这道语义判断题降维成"命题 ∈ Known(角色)吗"的
    集合成员判定(开发文档 §4.5)。M5 不实现它(那是 M1/M2 脊柱),只依赖其契约。
    """

    def knows(self, holder_id: str, prop: Proposition) -> bool: ...


# ---- 规则插件接口 ----------------------------------------------------------


@runtime_checkable
class Rule(Protocol):
    """核对规则插件。硬规则确定性、可单测;软规则受限调用 LLM(见 `soft`)。

    签名与开发文档 §7.3 完全一致:``check(claims, canon, epi)``。
    M1 的 `EpistemicLeakRule` / `LifeStatusRule` / `LocationRule` 与
    M5 的 `PossessionRule` / `TimelineRule` 都实现本协议,可被同一管线统一调度。
    """

    name: str
    severity: str  # Severity.HARD | Severity.SOFT

    def check(
        self,
        claims: list[Claim],
        canon: CanonView,
        epi: KnowsView | None,
    ) -> list[Violation]: ...


class HardRule:
    """硬规则的便捷基类:固定 ``severity='hard'`` 并提供违例构造助手。

    继承它只是少写样板;直接实现 `Rule` 协议同样可被管线接受(结构化判定)。
    """

    name: str = "hard_rule"
    severity: str = Severity.HARD

    def check(
        self,
        claims: list[Claim],
        canon: CanonView,
        epi: KnowsView | None,
    ) -> list[Violation]:  # pragma: no cover - 抽象占位
        raise NotImplementedError

    def violation(self, reason: str, prop: Proposition | None = None) -> Violation:
        return Violation(rule=self.name, severity=self.severity, reason=reason, proposition=prop)


# ---- 裁决:违例集合 → verdict ----------------------------------------------


def decide_verdict(violations: list[Violation]) -> str:
    """把违例集合映射成单次核对的裁决(不含 stall 升级,见模块 docstring)。

    任何违例(hard 或 soft)都触发 ``reject``——fail-closed:宁可打回重写,
    也不放一条疑似矛盾过关(开发文档 §1.3 / §7.1)。
    """
    return Verdict.PASS if not violations else Verdict.REJECT
