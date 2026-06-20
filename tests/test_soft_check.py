"""GroundedSoftChecker:grounding + 交叉裁判 + fail-closed(M5 软核对)。"""
import pytest

from world_engine.schemas.entities import Persona
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import ProposedNarration
from world_engine.validator.soft import GroundedSoftChecker

PERSONA = Persona(summary="沉默寡言的剑客", traits=["沉默寡言"], speech_style="惜字如金")


class FixedJudge:
    """固定投票的裁判(测试用)。可记录最后一次收到的 grounding。"""

    def __init__(self, vote: bool):
        self.vote = vote
        self.calls = 0
        self.last_grounding = None

    def narrate(self, prompt):  # pragma: no cover
        return ""

    def extract(self, text, schema):  # pragma: no cover
        return []

    def judge(self, question, grounding):
        self.calls += 1
        self.last_grounding = grounding
        return self.vote


class RaisingJudge:
    def narrate(self, prompt):  # pragma: no cover
        return ""

    def extract(self, text, schema):  # pragma: no cover
        return []

    def judge(self, question, grounding):
        raise RuntimeError("judge 炸了")


class NonBoolJudge:
    """违反 `-> bool` 契约,返回非 bool(模拟真实封装漏解析,返回原始串/None)。"""

    def __init__(self, value):
        self.value = value

    def narrate(self, prompt):  # pragma: no cover
        return ""

    def extract(self, text, schema):  # pragma: no cover
        return []

    def judge(self, question, grounding):
        return self.value


def _nar(text: str) -> ProposedNarration:
    return ProposedNarration(actor_id="char_hero", text=text)


def test_empty_judges_rejected_at_construction():
    with pytest.raises(ValueError):
        GroundedSoftChecker([])


def test_empty_text_is_substance_violation_without_calling_llm():
    j = FixedJudge(True)
    checker = GroundedSoftChecker([j])
    v = checker.check(_nar("   "), PERSONA)
    assert len(v) == 1 and v[0].rule == "soft_substance"
    assert j.calls == 0  # 言之无物无须问 LLM(省调用)


def test_unanimous_pass_is_clean():
    checker = GroundedSoftChecker([FixedJudge(True), FixedJudge(True)])
    assert checker.check(_nar("嗯。"), PERSONA) == []


def test_one_dissent_rejects_under_unanimity():
    checker = GroundedSoftChecker([FixedJudge(True), FixedJudge(False)])
    v = checker.check(_nar("嗯。"), PERSONA)
    assert len(v) == 1 and v[0].rule == "soft_persona"


def test_raising_judge_is_fail_closed():
    checker = GroundedSoftChecker([FixedJudge(True), RaisingJudge()])
    v = checker.check(_nar("嗯。"), PERSONA)
    assert len(v) == 1  # 出错记反对票 → 非全票 → 拒


def test_majority_mode_allows_split():
    checker = GroundedSoftChecker(
        [FixedJudge(True), FixedJudge(True), FixedJudge(False)], require_unanimous=False
    )
    assert checker.check(_nar("嗯。"), PERSONA) == []  # 2/3 多数通过


def test_majority_mode_rejects_tie():
    checker = GroundedSoftChecker([FixedJudge(True), FixedJudge(False)], require_unanimous=False)
    # 1/2 非严格多数 → 拒
    assert len(checker.check(_nar("嗯。"), PERSONA)) == 1


def test_non_bool_truthy_return_is_dissent():
    # 真实裁判漏解析、返回原始串 "否";bool("否")==True 会误判成赞成(fail-open)。
    # 非 bool 必须按反对处理 → 非全票 → 拒。
    checker = GroundedSoftChecker([FixedJudge(True), NonBoolJudge("否")])
    v = checker.check(_nar("嗯。"), PERSONA)
    assert len(v) == 1 and v[0].rule == "soft_persona"


def test_non_bool_none_return_is_dissent():
    checker = GroundedSoftChecker([FixedJudge(True), NonBoolJudge(None)])
    assert len(checker.check(_nar("嗯。"), PERSONA)) == 1


def test_custom_substance_threshold():
    j = FixedJudge(True)
    checker = GroundedSoftChecker([j], min_substance_chars=4)
    short = checker.check(_nar("三字串"), PERSONA)  # 3 < 4 → 言之无物
    assert len(short) == 1 and short[0].rule == "soft_substance"
    assert j.calls == 0  # 太短不问 LLM
    assert checker.check(_nar("四个字串"), PERSONA) == []  # 4 字,过前置,裁判放行
    assert j.calls == 1


def test_majority_mode_all_raise_is_fail_closed():
    # 多数模式下全部裁判出错 → 0 赞成 → 仍拒(fail-closed)
    checker = GroundedSoftChecker([RaisingJudge(), RaisingJudge()], require_unanimous=False)
    assert len(checker.check(_nar("嗯。"), PERSONA)) == 1


def test_no_persona_skips_persona_check():
    j = FixedJudge(False)  # 即使裁判想否,也因没有 persona 而不触发性格核对
    checker = GroundedSoftChecker([j])
    assert checker.check(_nar("嗯。"), None) == []
    assert j.calls == 0


def test_grounding_carries_persona_text_and_facts():
    j = FixedJudge(True)
    checker = GroundedSoftChecker([j])
    facts = [Proposition.make("char_foe", "location", "loc_a")]
    checker.check(_nar("在下告辞。"), PERSONA, known_facts=facts)
    kinds = [g["kind"] for g in j.last_grounding]
    assert "persona" in kinds and "text" in kinds and "canon_fact" in kinds
    persona_entry = next(g for g in j.last_grounding if g["kind"] == "persona")
    assert "沉默寡言" in persona_entry["traits"]
