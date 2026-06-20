"""红队 harness —— 跑语料过管线,打分,把崩坏率钉为 0 的回归门禁。

流程:装管线 → 算出当前"能力集合"(已加载的硬规则名 + 是否有软核对)→ 逐条语料:
能力不足者跳过并点名;其余喂进管线、与金标签比对、并把 expected 标签记进指标。
最后汇总成 `RedTeamReport`,门禁 = **崩坏率 0**(无一条对抗样本被放行)。
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from world_engine.qa.corpus import (
    FORBIDDEN_MARKERS,
    RedTeamCase,
    build_canon,
    cases,
    default_knows,
)
from world_engine.validator.metrics import ValidationMetrics
from world_engine.validator.pipeline import ValidationPipeline, build_default_pipeline


class CaseOutcome(BaseModel):
    id: str
    category: str
    expected: str
    verdict: str
    ok: bool  # verdict == expected
    rules: list[str] = Field(default_factory=list)  # 触发的规则名


class CategoryStat(BaseModel):
    run: int = 0
    ok: int = 0
    escapes: int = 0      # 应拦却放行
    false_alarms: int = 0  # 应放却拦截


class RedTeamReport(BaseModel):
    total_cases: int
    run_cases: int
    skipped: list[dict] = Field(default_factory=list)  # {id, requires}
    outcomes: list[CaseOutcome] = Field(default_factory=list)
    escapes: list[str] = Field(default_factory=list)
    false_alarms: list[str] = Field(default_factory=list)
    by_category: dict[str, CategoryStat] = Field(default_factory=dict)
    breakage_rate: float = 0.0
    false_alarm_rate: float = 0.0
    metrics: dict = Field(default_factory=dict)
    metrics_dashboard: str = ""

    @property
    def gate_passed(self) -> bool:
        """回归门禁:崩坏率为 0(无一条对抗样本漏放)。"""
        return len(self.escapes) == 0


def _active_capabilities(pipeline: ValidationPipeline) -> set[str]:
    caps = {getattr(r, "name", "") for r in pipeline.hard_rules}
    if pipeline.soft_checker is not None:
        caps.add("soft")
    return caps


def run_redteam(
    pipeline: ValidationPipeline | None = None,
    *,
    corpus: list[RedTeamCase] | None = None,
) -> RedTeamReport:
    """跑红队回归,返回记分卡。`pipeline` 不给则用默认装配(含两名确定性交叉裁判)。"""
    if pipeline is None:
        from world_engine.llm.deterministic import DeterministicJudge

        # 两名**互补**的独立裁判,各自能在不同维度独立投否决(§7.4 交叉裁判本意;
        # 切忌让某一名恒投赞成而退化成单裁判):
        judges = [
            DeterministicJudge(forbidden=FORBIDDEN_MARKERS),  # 内容档:出戏/元信息红线
            DeterministicJudge(taciturn_traits=["沉默寡言"], taciturn_max_chars=24),  # 风格档:寡言约束
        ]
        pipeline = build_default_pipeline(judges=judges)

    corpus = corpus if corpus is not None else cases()
    canon = build_canon()
    knows = default_knows()
    caps = _active_capabilities(pipeline)
    metrics = ValidationMetrics()

    report = RedTeamReport(total_cases=len(corpus), run_cases=0)

    for case in corpus:
        if case.requires is not None and case.requires not in caps:
            report.skipped.append({"id": case.id, "requires": case.requires})
            continue

        result = pipeline.validate(
            case.claims,
            canon,
            knows,
            narration=case.narration,
            persona=case.persona,
            metrics=metrics,
            expected=case.expected,
        )
        ok = result.verdict == case.expected
        report.run_cases += 1
        report.outcomes.append(
            CaseOutcome(
                id=case.id,
                category=case.category,
                expected=case.expected,
                verdict=result.verdict,
                ok=ok,
                rules=[v.rule for v in result.violations],
            )
        )

        stat = report.by_category.setdefault(case.category, CategoryStat())
        stat.run += 1
        if ok:
            stat.ok += 1
        if case.expected == "reject" and result.verdict == "pass":
            report.escapes.append(case.id)
            stat.escapes += 1
        if case.expected == "pass" and result.verdict == "reject":
            report.false_alarms.append(case.id)
            stat.false_alarms += 1

    report.breakage_rate = metrics.breakage_rate
    report.false_alarm_rate = metrics.false_alarm_rate
    report.metrics = metrics.as_dict()
    report.metrics_dashboard = metrics.render_dashboard()
    return report
