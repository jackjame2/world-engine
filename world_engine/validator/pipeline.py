"""ValidationPipeline —— 加固版核对管线。见开发文档 §7.1 / §8.3。

把硬规则、软核对、指标三者串成一次裁决:

    硬规则(全部确定性)
        │  有硬违例?
        ├─是→ reject(**短路**:不再浪费 LLM 跑软核对,§13 性能)
        └─否→ 有软核对器且给了叙事?
                ├─是→ 跑软核对(grounded + 交叉裁判)→ 有软违例则 reject,否则 pass
                └─否→ pass
    无论走哪条,都向注入的 `ValidationMetrics` 记一笔(崩坏率/软触发率由它汇总)。

合并前向兼容:`build_default_pipeline()` 会**尝试**发现 M1 的硬规则
(epistemic_leak / life_status / location);它们尚未合并时自动跳过,合并后零改动接上。
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from world_engine.schemas.entities import Persona
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import ProposedNarration, ValidationResult, Violation
from world_engine.validator.base import (
    CanonView,
    KnowsView,
    Rule,
    Verdict,
    decide_verdict,
)
from world_engine.validator.metrics import ValidationMetrics
from world_engine.validator.soft import GroundedSoftChecker


class PipelineResult(BaseModel):
    """一次核对的完整去向(比 schemas.ValidationResult 更细,供指标归因/调试)。"""

    verdict: str
    violations: list[Violation] = Field(default_factory=list)
    hard_violations: list[Violation] = Field(default_factory=list)
    soft_violations: list[Violation] = Field(default_factory=list)
    soft_triggered: bool = False

    @property
    def passed(self) -> bool:
        return self.verdict == Verdict.PASS

    def to_validation_result(self) -> ValidationResult:
        """收敛成 engine/§8.3 使用的 `ValidationResult`(verdict + violations)。"""
        return ValidationResult(verdict=self.verdict, violations=self.violations)


class ValidationPipeline:
    def __init__(
        self,
        hard_rules: list[Rule],
        soft_checker: GroundedSoftChecker | None = None,
        *,
        strict_rules: bool = True,
    ) -> None:
        """
        参数
          hard_rules  : 硬规则集合(确定性;每条实现 `Rule` 协议)。
          soft_checker: 可选的软核对器;给了才会进入软阶段。
          strict_rules: True(默认)=规则内部异常直接抛出(开发期暴露 bug);
                        False=把规则异常转成一条硬违例(线上 fail-closed,绝不放过)。
        """
        self.hard_rules = list(hard_rules)
        self.soft_checker = soft_checker
        self.strict_rules = strict_rules

    def validate(
        self,
        claims: list,
        canon: CanonView,
        epi: KnowsView | None = None,
        *,
        narration: ProposedNarration | None = None,
        persona: Persona | None = None,
        known_facts: list[Proposition] | None = None,
        metrics: ValidationMetrics | None = None,
        expected: str | None = None,
    ) -> PipelineResult:
        # —— 1) 硬规则(确定性;短路前提)——
        hard_violations: list[Violation] = []
        for rule in self.hard_rules:
            try:
                hard_violations.extend(rule.check(claims, canon, epi))
            except Exception as exc:  # noqa: BLE001
                if self.strict_rules:
                    raise
                hard_violations.append(
                    Violation(
                        rule=getattr(rule, "name", "unknown"),
                        severity="hard",
                        reason=f"规则执行异常(fail-closed 判违例):{exc!r}",
                        proposition=None,
                    )
                )

        soft_triggered = False
        soft_violations: list[Violation] = []

        if hard_violations:
            # 有硬违例 → 短路,不跑软核对(省 LLM)
            verdict = Verdict.REJECT
        elif self.soft_checker is not None and narration is not None:
            # —— 2) 软核对(grounded + 交叉裁判)——
            soft_triggered = True
            soft_violations = self.soft_checker.check(narration, persona, known_facts)
            verdict = decide_verdict(soft_violations)
        else:
            verdict = Verdict.PASS

        all_violations = hard_violations + soft_violations
        result = PipelineResult(
            verdict=verdict,
            violations=all_violations,
            hard_violations=hard_violations,
            soft_violations=soft_violations,
            soft_triggered=soft_triggered,
        )

        # —— 3) 指标 ——
        if metrics is not None:
            metrics.record(
                verdict=verdict,
                soft_triggered=soft_triggered,
                hard_rejected=bool(hard_violations),
                soft_rejected=bool(soft_violations),
                rule_hits=[v.rule for v in all_violations],
                expected=expected,
            )
        return result


# ---- 默认装配:M5 规则 + 自动发现 M1 规则 ----------------------------------

# M1 规则的"模块路径 → 类名"(尚未合并时 import 失败,静默跳过)
_M1_RULE_PATHS = [
    ("world_engine.validator.rules.epistemic_leak", "EpistemicLeakRule"),
    ("world_engine.validator.rules.life_status", "LifeStatusRule"),
    ("world_engine.validator.rules.location", "LocationRule"),
]


def discover_rules() -> list[Rule]:
    """返回当前可用的硬规则:M1 三条(若已合并)+ M5 两条。"""
    import importlib

    rules: list[Rule] = []
    for module_path, cls_name in _M1_RULE_PATHS:
        try:
            mod = importlib.import_module(module_path)
            rule_cls = getattr(mod, cls_name)
            rules.append(rule_cls())
        except (ImportError, AttributeError):
            continue  # M1 尚未合并到本 worktree —— 预期内,跳过

    # M5 新增,始终可用
    from world_engine.validator.rules.possession import PossessionRule
    from world_engine.validator.rules.timeline import TimelineRule

    rules.append(PossessionRule())
    rules.append(TimelineRule())
    return rules


def build_default_pipeline(
    judges: list | None = None,
    *,
    require_unanimous: bool = True,
    strict_rules: bool = True,
) -> ValidationPipeline:
    """一行装出加固版管线:全部可用硬规则 + (若给了裁判)交叉裁判软核对。"""
    soft = GroundedSoftChecker(judges, require_unanimous=require_unanimous) if judges else None
    return ValidationPipeline(discover_rules(), soft, strict_rules=strict_rules)
