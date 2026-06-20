"""M4 多智能体评审确认缺陷的回归测试。

每个测试对应一条评审确认的缺陷(见 docs/PROBLEMS.md 的 [M4-评审] 条目),
钉死修复、防止回潮。
"""
from __future__ import annotations

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.director.dramaturge import Dramaturge, DramaturgeConfig
from world_engine.director.secrets import SecretConstraint
from world_engine.director.story_director import StagedTransaction, StoryDirector, resolve_writes
from world_engine.schemas.common import LifeStatus
from world_engine.schemas.entities import Character, Item, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Fact

P = Persona(summary="测试人物")


def _spawns(chars: list[Character], locs: list[Location], items: list[Item] | None = None):
    events = [Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=l.model_dump()) for l in locs]
    events += [Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=c.model_dump()) for c in chars]
    events += [Event(turn=0, kind=EventKind.SPAWN_ITEM, payload=i.model_dump()) for i in (items or [])]
    return events


def _director(chars, locs, items=None) -> StoryDirector:
    events = _spawns(chars, locs, items)
    canon = MemoryCanon.from_events(events)
    d = StoryDirector(canon=canon, player_id="char_p")
    d.ledger.append(events)
    return d


# ── major #1:绝不为世界里不存在的主体造秘密(§13.6) ──────────────────────────

def test_ghost_subject_is_rejected() -> None:
    d = _director(
        [Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True)],
        [Location(id="loc_sq", name="广场")],
    )
    d.add_secret_constraint(SecretConstraint(
        id="g", theme="幽灵背叛者", predicate="relation:betrays",
        object="loc_sq", subject_pool=["char_ghost"],  # 世界里没有这个角色
    ))
    assert d.generate_secret("g", turn=1) is None
    assert d.secrets.sealed_facts() == []  # 没有任何 sealed 事实被造出来


# ── major #2 / coverage #14:揭示地点不可解时 fail-closed,绝不无人见证地泄密 ────

def test_reveal_without_location_is_failclosed() -> None:
    d = _director(
        [
            Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True),
            Character(id="char_x", name="位置不明者", persona=P, location_id=None),  # 无位置
        ],
        [Location(id="loc_sq", name="广场")],
    )
    d.add_secret_constraint(SecretConstraint(
        id="s", theme="背叛者", predicate="relation:betrays", object="loc_sq",
        subject_pool=["char_x"],
    ))
    secret = d.generate_secret("s", turn=1)
    assert secret is not None  # 秘密能生成(主体存在,只是位置未知)
    assert d.reveal(secret.id) == []  # 但无法揭示
    assert d.secrets.public_facts() == []  # 没有泄进公开视图
    assert d.secrets.get_secret(secret.id).revealed is False  # 仍封着
    assert len(d.secrets.sealed_facts()) == 1


# ── major #3:位置未知(None)≠ 在别处,绝不从虚无把人传送上场 ──────────────────

def test_unknown_location_npc_not_summoned() -> None:
    canon = MemoryCanon.from_events(_spawns(
        [
            Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True),
            Character(id="char_ghost", name="行踪不明", persona=P, location_id=None),
        ],
        [Location(id="loc_sq", name="广场")],
    ))
    dram = Dramaturge(DramaturgeConfig(encounter_interval=1))
    txn = StagedTransaction(1)
    onstage = dram.decide(canon, "char_p", 1, txn)
    assert onstage == []  # 位置未知者不算"场外候选"
    assert txn.staged_events() == []  # 不会凭空造一个 MOVE


# ── minor #4:同 id 异载荷的 SPAWN 是写-写冲突,不能当幂等重复放过 ──────────────

def test_spawn_same_id_different_payload_is_conflict() -> None:
    txn = StagedTransaction(1)
    a = Character(id="char_dup", name="甲", persona=P, location_id="loc_a")
    b = Character(id="char_dup", name="乙", persona=P, location_id="loc_b")  # 同 id 异载荷
    txn.stage([Event(turn=1, kind=EventKind.SPAWN_CHARACTER, payload=a.model_dump())])
    txn.stage([Event(turn=1, kind=EventKind.SPAWN_CHARACTER, payload=b.model_dump())])
    assert len(txn.conflicts()) == 1  # 现在能识别为冲突,而非"同值幂等"
    survivors, dropped = resolve_writes(txn.staged_events())
    assert len(survivors) == 1 and len(dropped) == 1


def test_spawn_identical_payload_is_idempotent() -> None:
    txn = StagedTransaction(1)
    a = Character(id="char_dup", name="甲", persona=P, location_id="loc_a")
    payload = a.model_dump()
    txn.stage([Event(turn=1, kind=EventKind.SPAWN_CHARACTER, payload=payload)])
    txn.stage([Event(turn=1, kind=EventKind.SPAWN_CHARACTER, payload=dict(payload))])
    assert txn.conflicts() == []  # 完全相同的载荷仍是幂等,不报冲突
    survivors, dropped = resolve_writes(txn.staged_events())
    assert len(survivors) == 1 and len(dropped) == 1


# ── minor #5:不造冗余的 no-op 秘密(已为真 / 已有同命题事实) ──────────────────

def test_already_true_secret_is_rejected() -> None:
    d = _director(
        [
            Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True),
            Character(id="char_a", name="甲", persona=P, location_id="loc_sq"),
        ],
        [Location(id="loc_sq", name="广场")],
    )
    # "甲 status=alive" 已经为真 → 不是秘密 → 拒绝
    d.add_secret_constraint(SecretConstraint(
        id="alive", theme="谎称的'活着'", predicate="status", object="alive", subject_pool=["char_a"],
    ))
    assert d.generate_secret("alive", turn=1) is None
    assert d.secrets.sealed_facts() == []


def test_duplicate_secret_is_rejected() -> None:
    d = _director(
        [
            Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True),
            Character(id="char_a", name="甲", persona=P, location_id="loc_sq"),
        ],
        [Location(id="loc_sq", name="广场")],
    )
    pre = Fact(subject="char_a", predicate="relation:betrays", object="loc_sq")
    d._commit_batch([Event(turn=0, kind=EventKind.ASSERT_FACT, participants=["char_a"],
                           payload={"fact": pre.model_dump()})])
    d.add_secret_constraint(SecretConstraint(
        id="dup", theme="重复的背叛", predicate="relation:betrays", object="loc_sq",
        subject_pool=["char_a"],
    ))
    assert d.generate_secret("dup", turn=1) is None  # 同命题已存在,不再造重复


# ── minor #6:任何被玩角色(不止当前 player_id)都不归导演调度 ──────────────────

def test_other_player_characters_excluded() -> None:
    canon = MemoryCanon.from_events(_spawns(
        [
            Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True),
            Character(id="char_p2", name="另一玩家", persona=P, location_id="loc_inn", is_player=True),
        ],
        [Location(id="loc_sq", name="广场"), Location(id="loc_inn", name="客栈")],
    ))
    dram = Dramaturge(DramaturgeConfig(encounter_interval=1))
    txn = StagedTransaction(1)
    assert dram.decide(canon, "char_p", 1, txn) == []  # 不召另一个玩家
    assert txn.staged_events() == []


def test_other_player_not_returned_onstage() -> None:
    canon = MemoryCanon.from_events(_spawns(
        [
            Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True),
            Character(id="char_p2", name="另一玩家", persona=P, location_id="loc_sq", is_player=True),
        ],
        [Location(id="loc_sq", name="广场")],
    ))
    dram = Dramaturge(DramaturgeConfig(encounter_interval=1))
    onstage = dram.decide(canon, "char_p", 1, StagedTransaction(1))
    assert "char_p2" not in onstage  # 在场的另一玩家也不算"登场 NPC"


# ── minor #7:每条事实(含未揭示的 sealed)都钉回其来源事件(§10.2 可回溯) ──────

def test_assert_fact_stamps_source_event_id() -> None:
    d = _director(
        [
            Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True),
            Character(id="char_a", name="甲", persona=P, location_id="loc_sq"),
        ],
        [Location(id="loc_sq", name="广场")],
    )
    d.add_secret_constraint(SecretConstraint(
        id="b", theme="背叛者", predicate="relation:betrays", object="loc_sq", subject_pool=["char_a"],
    ))
    secret = d.generate_secret("b", turn=1)
    assert_ev = next(e for e in d.ledger.all_events() if e.kind == EventKind.ASSERT_FACT)
    fact = d.canon.snapshot().facts[secret.fact_id]
    assert fact.source_event_id == assert_ev.id  # 未揭示也能追溯到来源事件


# ── minor #10:有效 GIVE 经导演单写者门端到端落盘 ────────────────────────────

def test_give_committed_end_to_end() -> None:
    d = _director(
        [
            Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True),
            Character(id="char_a", name="甲", persona=P, location_id="loc_sq", inventory=["item_sword"]),
            Character(id="char_b", name="乙", persona=P, location_id="loc_sq"),
        ],
        [Location(id="loc_sq", name="广场")],
        [Item(id="item_sword", name="剑", holder_id="char_a")],
    )
    txn = d.begin_turn(1)
    txn.stage([Event(turn=1, kind=EventKind.GIVE, actor_id="char_a",
                     payload={"item": "item_sword", "to": "char_b"})])
    d.commit(txn)
    state = d.canon.snapshot()
    assert state.items["item_sword"].holder_id == "char_b"  # 物品转移落盘
    assert "item_sword" in state.characters["char_b"].inventory
    assert "item_sword" not in state.characters["char_a"].inventory
    assert d.ledger.replay().items == state.items  # 账本回放 == Canon


# ── minor #11:一笔事务里多 NPC 排队 —— 冲突者被丢、无关者照常落盘 ──────────────

def test_commit_queues_multiple_actors() -> None:
    d = _director(
        [
            Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True),
            Character(id="char_a", name="甲", persona=P, location_id="loc_sq"),
            Character(id="char_b", name="乙", persona=P, location_id="loc_sq"),
        ],
        [Location(id="loc_sq", name="广场")],
    )
    txn = d.begin_turn(1)
    txn.stage([Event(turn=1, kind=EventKind.MOVE, actor_id="char_a", payload={"to": "loc_first"})])
    txn.stage([Event(turn=1, kind=EventKind.MOVE, actor_id="char_a", payload={"to": "loc_second"})])  # 与上冲突
    txn.stage([Event(turn=1, kind=EventKind.MOVE, actor_id="char_b", payload={"to": "loc_b"})])  # 干净
    committed = d.commit(txn)
    assert sorted(e.actor_id for e in committed) == ["char_a", "char_b"]
    assert d.canon.character("char_a").location_id == "loc_first"  # 甲取 FIFO 首笔
    assert d.canon.character("char_b").location_id == "loc_b"  # 乙不受甲的冲突牵连
    assert len([l for l in d.dropped_log if "写-写冲突" in l]) == 1
    assert d.ledger.replay().characters == d.canon.snapshot().characters


# ── minor #13:揭示见证者排除死者与 sealed 旁观者 ─────────────────────────────

def test_reveal_witnesses_exclude_dead_and_sealed() -> None:
    d = _director(
        [
            Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True),
            Character(id="char_a", name="甲(主体)", persona=P, location_id="loc_sq"),
            Character(id="char_live", name="活旁观", persona=P, location_id="loc_sq"),
            Character(id="char_dead", name="亡者", persona=P, location_id="loc_sq", life=LifeStatus.DEAD),
            Character(id="char_seal", name="影", persona=P, location_id="loc_sq", sealed=True),
        ],
        [Location(id="loc_sq", name="广场")],
    )
    d.add_secret_constraint(SecretConstraint(
        id="b", theme="背叛者", predicate="relation:betrays", object="loc_sq", subject_pool=["char_a"],
    ))
    secret = d.generate_secret("b", turn=1)
    ev = d.reveal(secret.id)[0]
    assert ev.witnesses == ["char_a", "char_live", "char_p"]  # 排除死者与 sealed 旁观者


# ── coverage #14:显式 location_id 覆盖揭示地点 ──────────────────────────────

def test_reveal_with_explicit_location_override() -> None:
    d = _director(
        [
            Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True),
            Character(id="char_a", name="甲", persona=P, location_id="loc_sq"),
            Character(id="char_far", name="远方人", persona=P, location_id="loc_far"),
        ],
        [Location(id="loc_sq", name="广场"), Location(id="loc_far", name="远方")],
    )
    d.add_secret_constraint(SecretConstraint(
        id="b", theme="背叛者", predicate="relation:betrays", object="loc_sq", subject_pool=["char_a"],
    ))
    secret = d.generate_secret("b", turn=1)
    # 直接走 SecretManager 以传入覆盖地点(StoryDirector.reveal 默认用主体所在地)。
    ev = d.secrets.reveal(secret.id, turn=2, location_id="loc_far")[0]
    assert ev.location_id == "loc_far"
    assert ev.witnesses == ["char_far"]  # 见证者取覆盖地点在场者


# ── minor #15:public_facts 过滤 sealed 同时保留公开事实 ─────────────────────

def test_public_facts_keeps_public_drops_sealed() -> None:
    d = _director(
        [
            Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True),
            Character(id="char_a", name="甲", persona=P, location_id="loc_sq"),
            Character(id="char_b", name="乙", persona=P, location_id="loc_sq"),
        ],
        [Location(id="loc_sq", name="广场")],
    )
    # 一条公开事实
    pub = Fact(subject="char_b", predicate="relation:trusts", object="char_p")
    d._commit_batch([Event(turn=0, kind=EventKind.ASSERT_FACT, participants=["char_b"],
                           payload={"fact": pub.model_dump()})])
    # 一条 sealed 秘密
    d.add_secret_constraint(SecretConstraint(
        id="b", theme="背叛者", predicate="relation:betrays", object="loc_sq", subject_pool=["char_a"],
    ))
    d.generate_secret("b", turn=1)
    public = d.secrets.public_facts()
    sealed = d.secrets.sealed_facts()
    assert len(public) == 1 and public[0].subject == "char_b"  # 只剩那条公开的
    assert len(sealed) == 1 and sealed[0].subject == "char_a"  # 秘密仍只在 sealed 分区


# ── nit #22:出场公平性由连续 decide() 驱动(而非手改内部状态) ────────────────

def test_screen_time_fairness_across_turns() -> None:
    canon = MemoryCanon.from_events(_spawns(
        [
            Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True),
            Character(id="char_a", name="甲", persona=P, location_id="loc_inn"),
            Character(id="char_b", name="乙", persona=P, location_id="loc_inn"),
        ],
        [Location(id="loc_sq", name="广场"), Location(id="loc_inn", name="客栈")],
    ))
    # 每回合都可相遇、场上不设限;两个场外 NPC 应被轮流召上场(雨露均沾)。
    dram = Dramaturge(DramaturgeConfig(encounter_interval=1, max_onstage=1))
    t1 = StagedTransaction(1)
    dram.decide(canon, "char_p", 1, t1)
    first = t1.staged_events()[0].actor_id
    # 把第一位真的搬上场(让 canon 反映其新位置),再看第二回合是否换人。
    canon.apply(t1.staged_events())
    t2 = StagedTransaction(2)
    dram.decide(canon, "char_p", 2, t2)
    # max_onstage=1 且首位已在场 → 第二回合不再召新的人
    assert t2.staged_events() == []
    # 放开上限,第二回合应召另一位(上次出场的优先级更低)
    dram2 = Dramaturge(DramaturgeConfig(encounter_interval=1, max_onstage=9))
    canon2 = MemoryCanon.from_events(_spawns(
        [
            Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True),
            Character(id="char_a", name="甲", persona=P, location_id="loc_inn"),
            Character(id="char_b", name="乙", persona=P, location_id="loc_inn"),
        ],
        [Location(id="loc_sq", name="广场"), Location(id="loc_inn", name="客栈")],
    ))
    s1 = StagedTransaction(1)
    dram2.decide(canon2, "char_p", 1, s1)
    pick1 = s1.staged_events()[0].actor_id
    canon2.apply(s1.staged_events())
    s2 = StagedTransaction(2)
    dram2.decide(canon2, "char_p", 2, s2)
    pick2 = s2.staged_events()[0].actor_id
    assert {pick1, pick2} == {"char_a", "char_b"}  # 两位都轮到,未重复同一人
