"""ValidationMetrics:崩坏率 / 软核对触发率 等派生指标。"""
import pytest

from world_engine.validator.metrics import ValidationMetrics


def test_empty_metrics_all_zero():
    m = ValidationMetrics()
    assert m.total == 0
    assert m.soft_trigger_rate == 0.0
    assert m.breakage_rate == 0.0  # 无可崩之处


def test_basic_rates():
    m = ValidationMetrics()
    m.record(verdict="pass", soft_triggered=False, hard_rejected=False, soft_rejected=False)
    m.record(verdict="reject", soft_triggered=False, hard_rejected=True, soft_rejected=False, rule_hits=["possession"])
    m.record(verdict="pass", soft_triggered=True, hard_rejected=False, soft_rejected=False)
    m.record(verdict="reject", soft_triggered=True, hard_rejected=False, soft_rejected=True, rule_hits=["soft_persona"])
    assert m.total == 4
    assert m.final_pass == 2 and m.final_reject == 2
    assert m.reject_rate == 0.5
    assert m.hard_hit_rate == 0.25
    assert m.soft_trigger_rate == 0.5
    assert m.soft_reject_rate == 0.5  # 2 触发,1 拒
    assert m.rule_hits["possession"] == 1


def test_labeled_breakage_and_false_alarm():
    m = ValidationMetrics()
    # 应拦却放行 → 崩坏
    m.record(verdict="pass", soft_triggered=False, hard_rejected=False, soft_rejected=False, expected="reject")
    # 应拦且拦住 → 正确
    m.record(verdict="reject", soft_triggered=False, hard_rejected=True, soft_rejected=False, expected="reject")
    # 应放却拦截 → 误伤
    m.record(verdict="reject", soft_triggered=False, hard_rejected=True, soft_rejected=False, expected="pass")
    # 应放且放行 → 正确
    m.record(verdict="pass", soft_triggered=False, hard_rejected=False, soft_rejected=False, expected="pass")
    assert m.labeled_total == 4
    assert m.escapes == 1 and m.false_alarms == 1
    assert m.breakage_rate == 0.5  # 1 漏放 / 2 应拦
    assert m.false_alarm_rate == 0.5  # 1 误拦 / 2 应放
    assert m.labeled_accuracy == 0.5


def test_merge_accumulates():
    a = ValidationMetrics()
    a.record(verdict="reject", soft_triggered=True, hard_rejected=False, soft_rejected=True, rule_hits=["soft_persona"], expected="reject")
    b = ValidationMetrics()
    b.record(verdict="pass", soft_triggered=False, hard_rejected=False, soft_rejected=False, expected="reject")
    a.merge(b)
    assert a.total == 2
    assert a.soft_triggered == 1
    assert a.labeled_expect_reject == 2
    assert a.escapes == 1
    assert a.breakage_rate == 0.5


def test_unknown_label_raises_loudly():
    # 未识别的金标签多半是语料笔误;应 fail-loud,而非默默压低准确率分母
    m = ValidationMetrics()
    with pytest.raises(ValueError):
        m.record(verdict="pass", soft_triggered=False, hard_rejected=False, soft_rejected=False, expected="stall")
    assert m.labeled_total == 0  # 抛错前不应污染分母


def test_dashboard_contains_key_metrics():
    m = ValidationMetrics()
    m.record(verdict="reject", soft_triggered=True, hard_rejected=False, soft_rejected=True, rule_hits=["soft_persona"], expected="reject")
    text = m.render_dashboard()
    assert "软核对触发率" in text
    assert "崩坏率" in text  # 有标签 → 渲染红队段
