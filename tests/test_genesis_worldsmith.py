"""M7:StubWorldsmith 离线确定性 + LLMWorldsmith 解析 / fail-safe —— 见 ADR 0012。"""
from __future__ import annotations

from world_engine.genesis.base import GenesisRequest, Worldsmith
from world_engine.genesis.stub import StubWorldsmith
from world_engine.genesis.worldsmith import LLMWorldsmith
from world_engine.schemas.events import EventKind


def _req(seed="s1"):
    return GenesisRequest(
        turn=1,
        trigger="stage_empty",
        kind=EventKind.SPAWN_CHARACTER.value,
        anchor_location_id="loc_a",
        witnesses=["char_player"],
        seed=seed,
    )


def test_stub_deterministic_same_req():
    s = StubWorldsmith(seed=7)
    a, b = s.propose(_req()), s.propose(_req())
    assert a is not None and b is not None
    assert [e.payload.get("id") for e in a.events] == [e.payload.get("id") for e in b.events]
    assert a.events[0].payload["name"] == b.events[0].payload["name"]


def test_stub_never_sealed():
    a = StubWorldsmith().propose(_req())
    assert a.events[0].payload["sealed"] is False and a.events[0].sealed is False


def test_stub_satisfies_protocol():
    assert isinstance(StubWorldsmith(), Worldsmith)


class _FakeProvider:
    def __init__(self, rows=None, boom=False):
        self._rows = rows if rows is not None else [
            {"name": "墨衣客", "summary": "夜行的剑客", "traits": ["冷峻"], "speech_style": "简短"}
        ]
        self._boom = boom

    def narrate(self, prompt):
        if self._boom:
            raise RuntimeError("boom")
        return "一位夜行剑客自暗处走出。"

    def extract(self, text, schema):
        if self._boom:
            raise RuntimeError("boom")
        return self._rows

    def judge(self, question, grounding):
        return True


def test_llm_parses_character():
    a = LLMWorldsmith(_FakeProvider()).propose(_req())
    assert a is not None and a.events[0].payload["name"] == "墨衣客"
    assert a.events[0].payload["persona"]["traits"] == ["冷峻"]


def test_llm_failure_returns_none():
    assert LLMWorldsmith(_FakeProvider(boom=True)).propose(_req()) is None


def test_llm_empty_name_returns_none():
    assert LLMWorldsmith(_FakeProvider(rows=[{}])).propose(_req()) is None
