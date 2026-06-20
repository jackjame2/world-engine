"""M2 回合编排集成:认知脊柱在 M1 的 Engine 里真的生效(多 NPC + 对话核对 + 传播)。

复用主线 M1 的 Engine/SimpleDirector/StubProvider,只验证 M2 叠加上去的行为:
- 玩家凭空断言远方事实 → fail-closed 打回;
- 被误导后同一断言 → 放行(false_belief);
- 同场可感知断言 → 放行;
- 多 NPC 同场各自回应;
- 见证一桩移动 → 在场者获得对象精确的知识(传播)。
"""
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine import scenarios
from world_engine.scenarios import ELDER, GUARD, LOC_FORGE, MERCHANT, PLAYER, build_village


def _say(actor, subject, predicate, obj):
    return Event(turn=0, kind=EventKind.SPEAK, actor_id=actor,
                 payload={"asserts": {"subject": subject, "predicate": predicate, "object": obj}})


def test_player_unfounded_assertion_rejected():
    w = build_village()
    res = w.engine.run_turn([_say(PLAYER, MERCHANT, "status", "dead")], None)
    assert res.accepted is False
    assert any(v.rule == "epistemic_leak" for v in res.violations)


def test_false_belief_assertion_accepted():
    w = build_village()
    w.epi.deceive(PLAYER, Proposition.make(MERCHANT, "status", "dead"), turn=0)
    res = w.engine.run_turn([_say(PLAYER, MERCHANT, "status", "dead")], None)
    assert res.accepted is True


def test_perceptible_assertion_accepted():
    w = build_village()
    # 更夫与玩家同场,玩家说"更夫活着"可感知 → 放行
    res = w.engine.run_turn([_say(PLAYER, GUARD, "status", "alive")], None)
    assert res.accepted is True


def test_multiple_co_located_npcs_respond():
    w = build_village()
    res = w.engine.run_turn([], "各位好。")
    names = {n for n, _ in res.npc_lines}
    assert {"更夫阿青", "村中长老"} <= names  # 同场多 NPC 各自回应


def test_witnessed_move_propagates_exact_knowledge():
    w = build_village()
    before = w.engine.clock.turn
    res = w.engine.run_turn([Event(turn=0, kind=EventKind.MOVE, actor_id=PLAYER, payload={"to": LOC_FORGE})], None)
    assert res.accepted is True
    assert w.engine.clock.turn == before + 1
    # 出发地的见证者(更夫、长老)从此精确地知道玩家去了铁匠铺
    moved = Proposition.make(PLAYER, "location", LOC_FORGE)
    assert w.epi.believes(GUARD, moved) is True
    assert w.epi.believes(ELDER, moved) is True
