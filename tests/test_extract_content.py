"""M2 抽取增强:SPEAK 的台词内容(asserts / knows)被抽成可核对的声明。

M1 的 claims_from_intent 对 SPEAK 只产出"行动者在世"的存活声明;M2 追加:台词若
主张事实/知识,补一条 DIALOGUE/KNOWS 内容声明,让认知核对真正覆盖**对话内容**。
存活声明仍保留(向后兼容 M1)。
"""
from world_engine.generation.extract import claims_from_intent
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import ClaimType

A, V = "char_a", "char_v"


def _props(claims, ctype):
    return {c.proposition.key() for c in claims if c.type == ctype}


def test_speak_still_emits_liveness():
    claims = claims_from_intent([Event(turn=1, kind=EventKind.SPEAK, actor_id=A, payload={"text": "你好"})])
    assert Proposition.make(A, "status", "alive").key() in _props(claims, ClaimType.DIALOGUE)


def test_speak_asserts_becomes_dialogue_content():
    ev = Event(turn=1, kind=EventKind.SPEAK, actor_id=A,
               payload={"asserts": {"subject": V, "predicate": "status", "object": "dead"}})
    claims = claims_from_intent([ev])
    # 存活声明 + 内容声明都在
    assert Proposition.make(A, "status", "alive").key() in _props(claims, ClaimType.DIALOGUE)
    assert Proposition.make(V, "status", "dead").key() in _props(claims, ClaimType.DIALOGUE)


def test_speak_knows_becomes_knows_claim():
    ev = Event(turn=1, kind=EventKind.SPEAK, actor_id=A,
               payload={"knows": {"subject": V, "predicate": "location", "object": "loc_b"}})
    claims = claims_from_intent([ev])
    assert Proposition.make(V, "location", "loc_b").key() in _props(claims, ClaimType.KNOWS)


def test_malformed_asserts_ignored():
    ev = Event(turn=1, kind=EventKind.SPEAK, actor_id=A, payload={"asserts": {"subject": V}})  # 缺谓词
    claims = claims_from_intent([ev])
    # 只剩存活声明,不臆造内容声明
    assert _props(claims, ClaimType.DIALOGUE) == {Proposition.make(A, "status", "alive").key()}


def test_malformed_knows_ignored():
    # 评审 test-gap-2:knows 分支缺谓词 → 不产出 KNOWS 声明(避免将来 fail-open 泄密)
    ev = Event(turn=1, kind=EventKind.SPEAK, actor_id=A, payload={"knows": {"subject": V}})
    claims = claims_from_intent([ev])
    assert _props(claims, ClaimType.KNOWS) == set()
    assert Proposition.make(A, "status", "alive").key() in _props(claims, ClaimType.DIALOGUE)
