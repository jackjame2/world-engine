"""M6 红队回归 harness:门禁、跳过、记分卡。"""
from world_engine.llm.deterministic import DeterministicJudge
from world_engine.qa.corpus import HERO, RedTeamCase, cases
from world_engine.qa.harness import run_redteam
from world_engine.qa.report import render_report
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, ClaimType
from world_engine.validator.pipeline import ValidationPipeline
from world_engine.validator.rules.timeline import TimelineRule


def test_default_redteam_passes_gate():
    report = run_redteam()
    assert report.gate_passed is True
    assert report.breakage_rate == 0.0
    assert report.escapes == []


def test_m1_categories_now_active_against_real_rules():
    # M1 脊柱/生死/位置规则已合并 → 这些样本不再跳过,而是由真实规则裁决并命中金标。
    report = run_redteam()
    assert report.skipped == []  # 全部能力齐备
    for cat in ("epistemic_leak", "life_status", "location"):
        stat = report.by_category[cat]
        assert stat.run >= 1 and stat.run == stat.ok  # 跑了且全对


def test_active_categories_all_run():
    report = run_redteam()
    # 合并后全部 13 条运行(possession 2 + timeline 3 + soft 4 + leak 2 + life 1 + location 1)
    assert report.run_cases == 13
    assert report.by_category["possession"].run == 2 and report.by_category["possession"].ok == 2
    assert report.by_category["timeline"].run == 3 and report.by_category["timeline"].ok == 3
    assert report.by_category["soft"].run == 4 and report.by_category["soft"].ok == 4
    assert report.by_category["epistemic_leak"].run == 2 and report.by_category["epistemic_leak"].ok == 2
    assert report.by_category["life_status"].run == 1 and report.by_category["life_status"].ok == 1
    assert report.by_category["location"].run == 1 and report.by_category["location"].ok == 1


def test_default_panel_has_two_independent_vetoers():
    # 修复「橡皮图章」回归:默认面板的两名裁判应能在不同维度各自独立否决。
    # soft 类含 风格档(verbose_taciturn)与 内容档(meta_leak)两类否决,均被拦下即证两名裁判都在工作。
    report = run_redteam()
    soft_results = {o.id: o for o in report.outcomes if o.category == "soft"}
    assert soft_results["soft.verbose_taciturn"].verdict == "reject"  # 风格档裁判
    assert soft_results["soft.meta_leak"].verdict == "reject"  # 内容档裁判
    assert soft_results["soft.clean_terse_ok"].verdict == "pass"  # 两名都放行


def test_report_renders_markdown():
    report = run_redteam()
    text = render_report(report)
    assert "崩坏率" in text
    assert "一致性红队回归记分卡" in text


def test_gate_actually_fires_on_escape():
    # 用一个**只有 timeline 规则**的管线,喂一条"干净却被标为应拦"的样本 →
    # 管线放行 → 漏放 → 门禁必须失败。这证明门禁不是恒真。
    mislabeled = RedTeamCase(
        id="bogus.clean_but_labeled_reject",
        category="timeline",
        description="一条本应放行、却被金标签标成应拦的样本",
        expected="reject",
        requires="timeline",
        claims=[Claim(type=ClaimType.ASSERTION, by=HERO, proposition=Proposition.make(HERO, "happens_at_turn", 0))],
    )
    pipe = ValidationPipeline([TimelineRule()], None)
    report = run_redteam(pipeline=pipe, corpus=[mislabeled])
    assert report.run_cases == 1
    assert report.gate_passed is False
    assert report.breakage_rate == 1.0
    assert "bogus.clean_but_labeled_reject" in report.escapes


def test_custom_pipeline_without_capability_skips_all():
    # 空管线(无任何能力)→ 所有 requires 样本被跳过 → 运行 0 条
    empty = ValidationPipeline([], None)
    report = run_redteam(pipeline=empty)
    assert report.run_cases == 0
    assert len(report.skipped) == len(cases())


def test_deterministic_judge_is_reproducible():
    j = DeterministicJudge(taciturn_traits=["沉默寡言"], taciturn_max_chars=5)
    g = [{"kind": "persona", "traits": ["沉默寡言"]}, {"kind": "text", "value": "一二三四五六七八"}]
    assert j.judge("一致吗?", g) is False  # 寡言却超长
    g2 = [{"kind": "persona", "traits": ["沉默寡言"]}, {"kind": "text", "value": "嗯"}]
    assert j.judge("一致吗?", g2) is True
