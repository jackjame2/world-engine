"""ValidationPipeline:硬→短路→软→裁决 + 指标 + 默认装配(M5)。"""
import pytest

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.schemas.entities import Character, Item, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, ClaimType, ProposedNarration, Violation
from world_engine.validator.metrics import ValidationMetrics
from world_engine.validator.pipeline import ValidationPipeline, build_default_pipeline
from world_engine.validator.rules.possession import PossessionRule
from world_engine.validator.soft import GroundedSoftChecker

HERO = "char_hero"
FOE = "char_foe"
SWORD = "item_sword"
LOC = "loc_a"
PERSONA = Persona(summary="勇者", traits=["沉默寡言"])


@pytest.fixture
def canon() -> MemoryCanon:
    hero = Character(id=HERO, name="勇者", persona=PERSONA, location_id=LOC)
    foe = Character(id=FOE, name="恶徒", persona=Persona(summary="凶狠"), location_id=LOC)
    sword = Item(id=SWORD, name="铁剑", holder_id=HERO)
    return MemoryCanon.from_events(
        [
            Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC, name="甲地").model_dump()),
            Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=hero.model_dump()),
            Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=foe.model_dump()),
            Event(turn=0, kind=EventKind.SPAWN_ITEM, payload=sword.model_dump()),
        ]
    )


class CountingJudge:
    def __init__(self, vote: bool):
        self.vote = vote
        self.calls = 0

    def narrate(self, p):  # pragma: no cover
        return ""

    def extract(self, t, s):  # pragma: no cover
        return []

    def judge(self, q, g):
        self.calls += 1
        return self.vote


def _give(giver, item):
    # M1 possession 约定:STATE_CHANGE + 谓词 "holds" + by=给出者
    return Claim(type=ClaimType.STATE_CHANGE, by=giver, proposition=Proposition.make(giver, "holds", item))


def _nar(text="在下告辞。"):
    return ProposedNarration(actor_id=HERO, text=text)


def test_hard_failure_short_circuits_soft(canon):
    judge = CountingJudge(True)
    pipe = ValidationPipeline([PossessionRule()], GroundedSoftChecker([judge]))
    r = pipe.validate([_give(FOE, SWORD)], canon, narration=_nar(), persona=PERSONA)
    assert r.verdict == "reject"
    assert r.soft_triggered is False
    assert judge.calls == 0  # 硬规则已拒 → 不浪费 LLM


def test_hard_pass_soft_pass(canon):
    pipe = ValidationPipeline([PossessionRule()], GroundedSoftChecker([CountingJudge(True)]))
    r = pipe.validate([_give(HERO, SWORD)], canon, narration=_nar(), persona=PERSONA)
    assert r.verdict == "pass"
    assert r.soft_triggered is True


def test_hard_pass_soft_fail(canon):
    pipe = ValidationPipeline([PossessionRule()], GroundedSoftChecker([CountingJudge(False)]))
    r = pipe.validate([_give(HERO, SWORD)], canon, narration=_nar(), persona=PERSONA)
    assert r.verdict == "reject"
    assert r.soft_triggered is True
    assert r.soft_violations and r.soft_violations[0].rule == "soft_persona"


def test_no_soft_checker_passes_after_hard(canon):
    pipe = ValidationPipeline([PossessionRule()], None)
    r = pipe.validate([_give(HERO, SWORD)], canon)
    assert r.verdict == "pass"
    assert r.soft_triggered is False


def test_metrics_recorded(canon):
    m = ValidationMetrics()
    pipe = ValidationPipeline([PossessionRule()], None)
    pipe.validate([_give(FOE, SWORD)], canon, metrics=m, expected="reject")
    pipe.validate([_give(HERO, SWORD)], canon, metrics=m, expected="pass")
    assert m.total == 2
    assert m.hard_reject == 1
    assert m.breakage_rate == 0.0


class RaisingRule:
    name = "boom"
    severity = "hard"

    def check(self, claims, canon, epi):
        raise RuntimeError("规则炸了")


def test_strict_rules_reraise(canon):
    pipe = ValidationPipeline([RaisingRule()], None, strict_rules=True)
    with pytest.raises(RuntimeError):
        pipe.validate([], canon)


def test_non_strict_rules_fail_closed(canon):
    pipe = ValidationPipeline([RaisingRule()], None, strict_rules=False)
    r = pipe.validate([], canon)
    assert r.verdict == "reject"
    assert r.violations[0].rule == "boom"


def test_to_validation_result(canon):
    pipe = ValidationPipeline([PossessionRule()], None)
    r = pipe.validate([_give(FOE, SWORD)], canon)
    vr = r.to_validation_result()
    assert vr.verdict == "reject"
    assert all(isinstance(v, Violation) for v in vr.violations)
    # pass 路径也要往返正确:verdict=pass 且无违例
    vr_pass = pipe.validate([_give(HERO, SWORD)], canon).to_validation_result()
    assert vr_pass.verdict == "pass" and vr_pass.violations == []


def test_build_default_pipeline_has_m5_rules():
    pipe = build_default_pipeline()
    names = {r.name for r in pipe.hard_rules}
    assert {"possession", "timeline"} <= names
    assert pipe.soft_checker is None  # 没给裁判 → 无软核对


def test_build_default_pipeline_with_judges():
    pipe = build_default_pipeline(judges=[CountingJudge(True), CountingJudge(True)])
    assert pipe.soft_checker is not None
    assert pipe.soft_checker.panel_size == 2
