"""sealed 秘密:懒生成 / 一致性 fail-closed / 公开过滤 / reveal / sealed 可回放。

对照开发文档 §6.3 与 §13.6。
"""
from __future__ import annotations

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.director.secrets import SecretConstraint
from world_engine.director.story_director import StoryDirector
from world_engine.schemas.common import LifeStatus
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Fact

P = Persona(summary="测试人物")


def _seed():
    """玩家 + 甲乙两 NPC(甲乙在广场,玩家也在广场)。返回 (director, spawn_events)。"""
    sq = Location(id="loc_sq", name="广场")
    inn = Location(id="loc_inn", name="客栈")
    player = Character(id="char_p", name="旅人", persona=P, location_id="loc_sq", is_player=True)
    a = Character(id="char_a", name="甲", persona=P, location_id="loc_sq")
    b = Character(id="char_b", name="乙", persona=P, location_id="loc_inn")
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=sq.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=inn.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=player.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=a.model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=b.model_dump()),
    ]
    canon = MemoryCanon.from_events(events)
    d = StoryDirector(canon=canon, player_id="char_p")
    d.ledger.append(events)  # 让账本与 canon 同源,便于校验可回放不变量
    return d, events


def test_lazy_generate_creates_sealed_fact() -> None:
    d, _ = _seed()
    d.add_secret_constraint(
        SecretConstraint(id="betray", theme="有人背叛村子", predicate="relation:betrays",
                         object="loc_sq", subject_pool=["char_a", "char_b"])
    )
    secret = d.generate_secret("betray", turn=1)
    assert secret is not None
    assert secret.proposition.subject == "char_a"  # 池子排序后取首个相容候选
    assert secret.proposition.predicate == "relation:betrays"
    # 落进了 canon 的 sealed 分区
    sealed = d.secrets.sealed_facts()
    assert len(sealed) == 1 and sealed[0].sealed is True
    assert sealed[0].subject == "char_a"


def test_sealed_never_in_public_view() -> None:
    d, _ = _seed()
    d.add_secret_constraint(
        SecretConstraint(id="betray", theme="背叛者", predicate="relation:betrays", object="loc_sq")
    )
    d.generate_secret("betray", turn=1)
    # 公开投影里看不到任何 sealed 事实(这是"看不见底牌"的最小切片)
    assert d.secrets.public_facts() == []
    assert len(d.secrets.sealed_facts()) == 1


def test_generate_is_idempotent() -> None:
    d, _ = _seed()
    d.add_secret_constraint(
        SecretConstraint(id="betray", theme="背叛者", predicate="relation:betrays", object="loc_sq")
    )
    s1 = d.generate_secret("betray", turn=1)
    s2 = d.generate_secret("betray", turn=2)  # 已满足 → 返回同一秘密,不再新建
    assert s1.id == s2.id
    assert len(d.secrets.sealed_facts()) == 1  # 只生成一次


def test_inconsistent_constraint_is_failclosed() -> None:
    # 要求"某活人 status=dead" —— 与 canon 直接矛盾,绝不造此底牌。
    d, _ = _seed()
    d.add_secret_constraint(
        SecretConstraint(id="bad", theme="谎称某人已死", predicate="status",
                         object="dead", subject_pool=["char_a"])
    )
    secret = d.generate_secret("bad", turn=1)
    assert secret is None
    assert d.secrets.sealed_facts() == []  # 没有任何 sealed 事实被造出来


def test_existing_fact_blocks_contradiction() -> None:
    d, _ = _seed()
    # 先公开断言:甲忠于村子(relation:betrays = "none")
    pre = Fact(subject="char_a", predicate="relation:betrays", object="none")
    d._commit_batch([Event(turn=0, kind=EventKind.ASSERT_FACT, participants=["char_a"],
                           payload={"fact": pre.model_dump()})])
    # 再想把甲设成背叛 loc_sq —— 同 subject+predicate 异 object → 矛盾,且池子里只有甲。
    d.add_secret_constraint(
        SecretConstraint(id="betray", theme="背叛者", predicate="relation:betrays",
                         object="loc_sq", subject_pool=["char_a"])
    )
    assert d.generate_secret("betray", turn=1) is None


def test_reveal_flips_to_public_with_witnesses() -> None:
    d, _ = _seed()
    d.add_secret_constraint(
        SecretConstraint(id="betray", theme="背叛者", predicate="relation:betrays",
                         object="loc_sq", subject_pool=["char_a"])
    )
    secret = d.generate_secret("betray", turn=1)
    revealed = d.reveal(secret.id)  # 揭示地点默认取主体(甲)所在的广场
    assert len(revealed) == 1
    ev = revealed[0]
    assert ev.kind == EventKind.REVEAL_FACT
    assert ev.sealed is False
    # 见证者 = 广场在场的活人非 sealed 角色:甲 + 玩家(乙在客栈,不在场)
    assert ev.witnesses == ["char_a", "char_p"]
    # canon 里该事实已揭封
    facts = list(d.canon.snapshot().facts.values())
    assert len(facts) == 1 and facts[0].sealed is False
    assert d.secrets.public_facts()  # 现在公开视图能看到了
    assert d.secrets.get_secret(secret.id).revealed is True


def test_reveal_is_idempotent() -> None:
    d, _ = _seed()
    d.add_secret_constraint(
        SecretConstraint(id="betray", theme="背叛者", predicate="relation:betrays", object="loc_sq")
    )
    secret = d.generate_secret("betray", turn=1)
    first = d.reveal(secret.id)
    second = d.reveal(secret.id)
    assert len(first) == 1 and second == []  # 第二次揭示无副作用


def test_sealed_facts_are_replayable() -> None:
    # §10.2 可回溯是硬要求:sealed 秘密也必须能由账本重建。
    d, _ = _seed()
    d.add_secret_constraint(
        SecretConstraint(id="betray", theme="背叛者", predicate="relation:betrays", object="loc_sq")
    )
    secret = d.generate_secret("betray", turn=1)
    # 生成后:账本回放 == canon(含 sealed 事实)
    replayed = d.ledger.replay()
    current = d.canon.snapshot()
    assert replayed.facts == current.facts
    assert any(f.sealed for f in replayed.facts.values())
    # 落账本的 ASSERT_FACT 事件本身也标了 sealed=True(M2 事件级投影会依赖这个字段)。
    asserts = [e for e in d.ledger.all_events() if e.kind == EventKind.ASSERT_FACT]
    assert len(asserts) == 1 and asserts[0].sealed is True
    # 揭示后仍然成立
    d.reveal(secret.id)
    assert d.ledger.replay().facts == d.canon.snapshot().facts
    assert all(not f.sealed for f in d.ledger.replay().facts.values())
    reveals = [e for e in d.ledger.all_events() if e.kind == EventKind.REVEAL_FACT]
    assert len(reveals) == 1 and reveals[0].sealed is False
