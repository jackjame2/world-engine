"""M3 记忆与遗忘:确定性单测 —— 覆盖开发文档 §5 的全部行为。

无 LLM、无随机:salience 初始打分 / 衰减 / 延迟遗忘(候选→宽限→盖章)/
回溯重评救回 / 主角龙套分层 / 容量超限 / tombstone 可区分 A-B。
"""
from __future__ import annotations

import pydantic
import pytest

from world_engine.config.settings import Settings
from world_engine.memory.base import KnowledgeBackend, MemoryManager
from world_engine.memory.consolidation import MemoryConsolidator
from world_engine.memory.inmemory import InMemoryKnowledgeBackend
from world_engine.memory.policy import MemoryPolicy, clamp01
from world_engine.schemas.entities import MemoryProfile
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.knowledge import KnowledgeStatus

# 短窗口策略:让候选→盖章在几回合内发生,便于精确断言
SHORT = MemoryPolicy(
    forget_salience_threshold=0.1,
    forget_grace_turns=2,
    candidate_staleness_turns=1,
    rescue_salience=0.2,
    retro_bump=0.4,
)


def _mk(backend: InMemoryKnowledgeBackend | None = None, policy: MemoryPolicy = SHORT):
    backend = backend or InMemoryKnowledgeBackend()
    return backend, MemoryConsolidator(backend, policy)


# --------------------------------------------------------------------- policy 纯函数
def test_clamp01():
    assert clamp01(-1) == 0.0
    assert clamp01(2) == 1.0
    assert clamp01(0.3) == 0.3


def test_initial_salience_kind_ordering_and_retention_monotonic():
    p = MemoryPolicy()
    kill = p.initial_salience(EventKind.KILL.value, 0.5)
    give = p.initial_salience(EventKind.GIVE.value, 0.5)
    move = p.initial_salience(EventKind.MOVE.value, 0.5)
    assert kill > give > move  # 生死刻骨,挪步过耳
    # retention 越高,入账越"刻骨"
    assert p.initial_salience(EventKind.MOVE.value, 0.9) > p.initial_salience(EventKind.MOVE.value, 0.1)
    # 一切落在 [0,1]
    assert 0.0 <= p.initial_salience(EventKind.KILL.value, 1.0) <= 1.0


def test_decayed_multiplicative_and_clamped():
    p = MemoryPolicy()
    assert p.decayed(0.5, 0.5) == pytest.approx(0.25)
    assert p.decayed(1.0, 0.0) == 1.0
    assert p.decayed(0.0, 0.9) == 0.0
    assert 0.0 <= p.decayed(0.5, 2.0) <= 1.0  # decay_rate 越界也被夹住


def test_policy_from_settings_bridges_and_overrides():
    s = Settings()  # threshold=0.1, grace=5
    p = MemoryPolicy.from_settings(s)
    assert p.forget_salience_threshold == s.forget_salience_threshold
    assert p.forget_grace_turns == s.forget_grace_turns
    # 桥接不应扰动未桥接的旋钮 —— 它们保持 MemoryPolicy 默认
    defaults = MemoryPolicy()
    assert p.rescue_salience == defaults.rescue_salience
    assert p.candidate_staleness_turns == defaults.candidate_staleness_turns
    assert p.retro_bump == defaults.retro_bump
    p2 = MemoryPolicy.from_settings(s, forget_grace_turns=99)
    assert p2.forget_grace_turns == 99


def test_policy_and_settings_defaults_agree():
    """policy.py 自称"默认对齐 config.Settings",把这条契约钉死,防默认漂移。"""
    p, s = MemoryPolicy(), Settings()
    assert p.forget_grace_turns == s.forget_grace_turns
    assert p.forget_salience_threshold == s.forget_salience_threshold


def test_grace_must_be_at_least_one():
    """守住 §5.3 铁律"绝不当场就忘":grace=0(或负)在构造期就被拒。"""
    with pytest.raises(pydantic.ValidationError):
        MemoryPolicy(forget_grace_turns=0)
    with pytest.raises(pydantic.ValidationError):
        MemoryPolicy(forget_grace_turns=-1)


def test_rescue_salience_must_not_be_below_threshold():
    """滞回不变量:救援线低于入选阈值是自相矛盾的配置,构造期即拒。"""
    with pytest.raises(pydantic.ValidationError):
        MemoryPolicy(forget_salience_threshold=0.3, rescue_salience=0.2)


# --------------------------------------------------------------------- 协议一致性
def test_protocol_conformance():
    backend = InMemoryKnowledgeBackend()
    assert isinstance(backend, KnowledgeBackend)
    assert isinstance(MemoryConsolidator(backend), MemoryManager)


# --------------------------------------------------------------------- on_commit 初始打分
def test_on_commit_scores_matched_knowledge_only():
    backend, mgr = _mk()
    backend.register_profile("char_a", MemoryProfile(retention=0.5))
    evt = Event(turn=0, kind=EventKind.KILL, witnesses=["char_a"])
    matched = backend.add_knowledge(
        "char_a", Proposition.make("char_v", "status", "dead"),
        acquired_turn=0, source_event_id=evt.id, salience=0.5,
    )
    unmatched = backend.add_knowledge(
        "char_a", Proposition.make("char_w", "location", "loc_x"),
        acquired_turn=0, source_event_id="evt_other", salience=0.5,
    )
    mgr.on_commit([evt])
    # KILL 初始打分远高于默认 0.5;未匹配的保持原样
    assert matched.salience > 0.5
    assert unmatched.salience == 0.5


def test_on_commit_empty_is_noop():
    backend, mgr = _mk()
    k = backend.add_knowledge("c", Proposition.make("c", "status", "alive"), acquired_turn=0, salience=0.5)
    mgr.on_commit([])
    assert k.salience == 0.5


# --------------------------------------------------------------------- 延迟遗忘:候选→宽限→盖章
def test_decay_to_candidate_then_tombstone_with_grace():
    backend, mgr = _mk()
    backend.register_profile("c", MemoryProfile(decay_rate=0.5))
    k = backend.add_knowledge("c", Proposition.make("e", "location", "l"), acquired_turn=0, salience=0.3)

    mgr.consolidate(1)  # 0.15:未跌破阈值
    assert not mgr.is_candidate(k.id)
    assert k.status is KnowledgeStatus.KNOWN

    mgr.consolidate(2)  # 0.075 < 0.1 且陈旧 → 候选(since=2)
    assert mgr.is_candidate(k.id)
    assert k.status is KnowledgeStatus.KNOWN  # 候选 ≠ 已忘

    mgr.consolidate(3)  # 宽限未满(3-2=1<2)→ 仍未盖章
    assert k.status is KnowledgeStatus.KNOWN

    mgr.consolidate(4)  # 宽限到期(4-2=2>=2)→ 盖章
    assert k.status is KnowledgeStatus.FORGOTTEN
    assert k.forgotten_turn == 4
    assert k.forget_reason == "salience_decay"
    assert not mgr.is_candidate(k.id)  # 候选登记已清


def test_tombstone_preserves_entry_distinguishing_A_from_B():
    """A:盖章遗忘(条目仍在)vs B:从未知道(取不到)—— 必须可区分(§5.2)。"""
    backend, mgr = _mk()
    backend.register_profile("c", MemoryProfile(decay_rate=0.9))
    k = backend.add_knowledge("c", Proposition.make("e", "location", "l"), acquired_turn=0, salience=0.2)
    for t in range(1, 8):
        mgr.consolidate(t)
    got = backend.get(k.id)
    assert got is not None and got.status is KnowledgeStatus.FORGOTTEN  # A:盖章但仍在
    assert backend.get("kno_never_existed") is None  # B:从未知道
    # 已盖章的不再出现在"活跃"集合,但仍在全量里
    assert k.id not in {x.id for x in backend.active_knowledge()}
    assert k.id in {x.id for x in backend.all_knowledge()}


# --------------------------------------------------------------------- 回溯重评:回灌 + 救回
def test_reevaluate_bumps_only_touched_subject_or_object():
    backend, mgr = _mk()
    k_subj = backend.add_knowledge("c", Proposition.make("ent_a", "status", "alive"), acquired_turn=0, salience=0.3)
    k_obj = backend.add_knowledge("c", Proposition.make("ent_z", "relation:ally", "ent_a"), acquired_turn=0, salience=0.3)
    k_miss = backend.add_knowledge("c", Proposition.make("ent_b", "status", "alive"), acquired_turn=0, salience=0.3)
    mgr.reevaluate(1, ["ent_a"])
    assert k_subj.salience == pytest.approx(0.7)  # subject 命中
    assert k_obj.salience == pytest.approx(0.7)  # 字符串 object 命中
    assert k_miss.salience == pytest.approx(0.3)  # 未命中
    assert k_subj.last_accessed_turn == 1


def test_reevaluate_rescues_candidate_before_tombstone():
    backend, mgr = _mk()
    backend.register_profile("c", MemoryProfile(decay_rate=0.5))
    k = backend.add_knowledge("c", Proposition.make("ent_x", "location", "l"), acquired_turn=0, salience=0.3)
    mgr.consolidate(1)
    mgr.consolidate(2)  # → 候选(since=2),原定 turn4 盖章
    assert mgr.is_candidate(k.id)

    mgr.reevaluate(3, ["ent_x"])  # 宽限窗口内:陌生人回头登场 → 回灌 → 救回
    assert not mgr.is_candidate(k.id)
    assert k.salience >= SHORT.rescue_salience

    mgr.consolidate(3)
    mgr.consolidate(4)  # 原定盖章回合;已救回 → 仍记得
    assert k.status is KnowledgeStatus.KNOWN


def test_reevaluate_empty_touched_is_noop():
    backend, mgr = _mk()
    k = backend.add_knowledge("c", Proposition.make("e", "status", "alive"), acquired_turn=0, salience=0.3)
    mgr.reevaluate(1, [])
    assert k.salience == 0.3


def test_sub_rescue_touch_does_not_cancel_candidacy_nor_defer_tombstone():
    """回归(M3 评审 major):一次未达救援线的触碰,不得把候选悄悄"救回"。

    旧实现里 reevaluate 无条件刷新 last_accessed_turn,使候选下一回合不再"陈旧"而被
    当作救回 —— rescue_salience 形同虚设,且反复轻触可无限拖延盖章。修复后:救回只看
    salience 是否回升到 rescue_salience,与"是否被访问过"无关。
    """
    policy = MemoryPolicy(
        forget_salience_threshold=0.1, forget_grace_turns=3,
        candidate_staleness_turns=1, rescue_salience=0.5, retro_bump=0.01,
    )
    backend, mgr = _mk(policy=policy)
    backend.register_profile("c", MemoryProfile(decay_rate=0.5))
    k = backend.add_knowledge("c", Proposition.make("ent_x", "location", "l"), acquired_turn=0, salience=0.3)

    mgr.consolidate(1)
    mgr.consolidate(2)  # → 候选(since=2)
    assert mgr.is_candidate(k.id)

    mgr.reevaluate(3, ["ent_x"])  # +0.01,远不及 rescue_salience=0.5 → 不该救回
    assert k.salience < policy.rescue_salience
    mgr.consolidate(3)
    assert mgr.is_candidate(k.id)  # 旧实现在此被误判为救回 → 这里会失败
    assert k.status is KnowledgeStatus.KNOWN

    mgr.consolidate(4)  # 4-2=2 < 3
    mgr.consolidate(5)  # 5-2=3 >= 3 → 宽限到期,仍盖章(未被无限拖延)
    assert k.status is KnowledgeStatus.FORGOTTEN
    assert k.forget_reason == "salience_decay"


def test_rescued_candidate_can_refade_and_tombstone():
    """救回 ≠ 永久免疫:被救回的旧知识若此后无人问津,会再次衰减、再入候选、终被盖章(§5.3)。"""
    backend, mgr = _mk()  # SHORT: threshold0.1 grace2 staleness1 rescue0.2 retro0.4
    backend.register_profile("c", MemoryProfile(decay_rate=0.5))
    k = backend.add_knowledge("c", Proposition.make("ent_x", "location", "l"), acquired_turn=0, salience=0.3)
    mgr.consolidate(1)
    mgr.consolidate(2)  # → 候选
    mgr.reevaluate(3, ["ent_x"])  # 真·救回(0.475 >= 0.2)
    assert not mgr.is_candidate(k.id)
    assert k.status is KnowledgeStatus.KNOWN

    for t in range(3, 12):  # 此后再无人提起
        mgr.consolidate(t)
    assert k.status is KnowledgeStatus.FORGOTTEN  # 终究还是忘了
    assert k.forget_reason == "salience_decay"


# --------------------------------------------------------------------- 分层记忆:主角 vs 龙套
def test_tiered_memory_protagonist_retains_extra_forgets():
    backend, mgr = _mk()
    backend.register_profile("hero", MemoryProfile(retention=0.95, decay_rate=0.02))
    backend.register_profile("extra", MemoryProfile(retention=0.2, decay_rate=0.6))
    evt = Event(turn=0, kind=EventKind.MOVE, witnesses=["hero", "extra"])
    kp = backend.add_knowledge("hero", Proposition.make("x", "location", "l"), acquired_turn=0, source_event_id=evt.id)
    ke = backend.add_knowledge("extra", Proposition.make("x", "location", "l"), acquired_turn=0, source_event_id=evt.id)
    mgr.on_commit([evt])  # 同一桩鸡毛蒜皮,两人初始打分不同
    assert kp.salience > ke.salience

    for t in range(1, 13):
        mgr.consolidate(t)

    assert ke.status is KnowledgeStatus.FORGOTTEN  # 龙套忘了
    assert kp.status is KnowledgeStatus.KNOWN  # 主角记得


# --------------------------------------------------------------------- false_belief 也会衰减/遗忘
def test_false_belief_decays_and_can_be_forgotten():
    backend, mgr = _mk()
    backend.register_profile("c", MemoryProfile(decay_rate=0.9))
    k = backend.add_knowledge(
        "c", Proposition.make("e", "status", "alive"), acquired_turn=0, salience=0.2,
        status=KnowledgeStatus.FALSE,
    )
    assert k in backend.active_knowledge()  # false_belief 属于"活跃"(非 tombstone)
    for t in range(1, 8):
        mgr.consolidate(t)
    assert k.status is KnowledgeStatus.FORGOTTEN  # 错误信念也会被遗忘


# --------------------------------------------------------------------- 容量超限
def test_capacity_pressure_forces_lowest_then_tombstone():
    backend, mgr = _mk()
    # 不衰减,孤立验证"容量"这一条来源
    backend.register_profile("c", MemoryProfile(capacity=2, decay_rate=0.0))
    lo = backend.add_knowledge("c", Proposition.make("a", "k", "v"), acquired_turn=0, salience=0.5)
    mid = backend.add_knowledge("c", Proposition.make("b", "k", "v"), acquired_turn=0, salience=0.6)
    hi = backend.add_knowledge("c", Proposition.make("d", "k", "v"), acquired_turn=0, salience=0.7)

    mgr.consolidate(1)  # 3>2 → 最低者(lo)受压成候选
    assert mgr.is_candidate(lo.id) and not mgr.is_candidate(hi.id)
    mgr.consolidate(2)
    mgr.consolidate(3)  # 宽限到期 → 盖章
    assert lo.status is KnowledgeStatus.FORGOTTEN
    assert lo.forget_reason == "capacity"
    assert mid.status is KnowledgeStatus.KNOWN and hi.status is KnowledgeStatus.KNOWN
    # 盖章后活跃数回落到容量上限
    assert len([k for k in backend.active_knowledge() if k.holder_id == "c"]) == 2


def test_reason_precedence_decay_over_capacity_when_overlap():
    """同时满足"衰减"与"容量"两条来源时,记录的 forget_reason 取 salience_decay(确定性优先级)。"""
    backend, mgr = _mk()
    backend.register_profile("c", MemoryProfile(capacity=1, decay_rate=0.5))
    lo = backend.add_knowledge("c", Proposition.make("a", "k", "v"), acquired_turn=0, salience=0.05)
    backend.add_knowledge("c", Proposition.make("b", "k", "v"), acquired_turn=0, salience=0.9)
    mgr.consolidate(1)  # lo:衰减后 0.025<阈值且陈旧(衰减候选);同时是容量超限的最低者
    cand = mgr.pending_candidates()[lo.id]
    assert cand.reason == "salience_decay"  # 衰减优先于容量


def test_consolidate_does_not_touch_tombstoned():
    """盖章后,后续 consolidate 不得再碰它:forgotten_turn / forget_reason / salience 冻结(护 A/B 审计)。"""
    backend, mgr = _mk()
    backend.register_profile("c", MemoryProfile(decay_rate=0.9))
    k = backend.add_knowledge("c", Proposition.make("e", "location", "l"), acquired_turn=0, salience=0.2)
    for t in range(1, 6):
        mgr.consolidate(t)
    assert k.status is KnowledgeStatus.FORGOTTEN
    frozen = (k.forgotten_turn, k.forget_reason, k.salience)

    for t in range(6, 14):  # 继续推进若干回合
        mgr.consolidate(t)
    assert (k.forgotten_turn, k.forget_reason, k.salience) == frozen  # 纹丝不动
    assert not mgr.is_candidate(k.id)


def test_capacity_within_limit_no_candidate():
    backend, mgr = _mk()
    backend.register_profile("c", MemoryProfile(capacity=5, decay_rate=0.0))
    for i in range(3):
        backend.add_knowledge("c", Proposition.make(f"e{i}", "k", "v"), acquired_turn=0, salience=0.5)
    for t in range(1, 6):
        mgr.consolidate(t)
    assert mgr.pending_candidates() == {}
    assert all(k.status is KnowledgeStatus.KNOWN for k in backend.active_knowledge())


# --------------------------------------------------------------------- 空账与健壮性
def test_consolidate_on_empty_backend_is_safe():
    _, mgr = _mk()
    mgr.consolidate(1)
    mgr.reevaluate(1, ["whatever"])
    mgr.on_commit([])  # 不应抛错


# --------------------------------------------------------------------- 端到端演示
def test_run_demo_story_holds():
    from world_engine.memory.demo import run_demo

    r = run_demo()
    final = r["final"]
    # 龙套把小贩偶遇忘了(盖章,带原因)
    assert final["guard_meet"]["status"] == KnowledgeStatus.FORGOTTEN.value
    assert final["guard_meet"]["forget_reason"] == "salience_decay"
    assert final["guard_meet"]["forgotten_turn"] is not None
    # 主角的杀戮刻骨;支线的偶遇被回溯重评救回 → 仍记得
    assert final["hero_kill"]["status"] == KnowledgeStatus.KNOWN.value
    assert final["scout_meet"]["status"] == KnowledgeStatus.KNOWN.value
