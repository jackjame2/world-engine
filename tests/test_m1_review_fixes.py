"""针对 M1 多智能体评审确认缺陷的回归测试(含 2 个 blocker)。

对应记录见 docs/PROBLEMS.md 的 [M1-评审] 条目。
"""
import pytest

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.cli.play import PLAYER, SMITH, TRAITOR, COIN, build_playable_events, _resolve
from world_engine.director.director import SimpleDirector
from world_engine.engine.clock import Clock
from world_engine.engine.loop import Engine
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.llm.providers import LLMError
from world_engine.schemas.common import LifeStatus, TruthValue
from world_engine.schemas.entities import Character, Item, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, ClaimType
from world_engine.validator import pipeline
from world_engine.validator.base import REJECT
from world_engine.validator.rules import EpistemicLeakRule, LocationRule

LOC = "loc_a"
NPC, SECRET = "char_npc", "char_secret"


def _engine(provider):
    canon = MemoryCanon.from_events(build_playable_events())
    epi = InMemoryEpistemics(canon)
    return Engine(canon, epi, SimpleDirector(canon, PLAYER), provider, Clock(), PLAYER)


# ---- BLOCKER 1:见证者不得"知道"sealed 主体,认知核对必须挡下 -------------

def test_witness_cannot_know_sealed_subject():
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC, name="甲").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER,
              payload=Character(id=NPC, name="证人", persona=Persona(summary="x"), location_id=LOC).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER,
              payload=Character(id=SECRET, name="暗桩", persona=Persona(summary="x"), location_id=LOC, sealed=True).model_dump()),
    ]
    epi = InMemoryEpistemics(MemoryCanon.from_events(events))
    # NPC 见证了一桩针对 sealed 暗桩的死亡
    epi.propagate([Event(turn=1, kind=EventKind.KILL, payload={"target": SECRET}, witnesses=[NPC])])
    prop = Proposition.make(SECRET, "status", "dead")
    # 修复后:即便被见证记录,knows 对 sealed 一律 False
    assert epi.knows(NPC, prop) is False
    # 且核对层(第二道防线)对谈论 sealed 的台词判泄密
    res = pipeline.validate([Claim(type=ClaimType.DIALOGUE, by=NPC, proposition=prop)], epi._canon, epi)
    assert res.verdict == REJECT
    assert any(v.rule == "epistemic_leak" for v in res.violations)


def test_sealed_item_in_inventory_not_projected():
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC, name="甲").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER,
              payload=Character(id=PLAYER, name="玩家", persona=Persona(summary="x"), location_id=LOC, is_player=True).model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_ITEM,
              payload=Item(id="item_relic", name="禁器", holder_id=PLAYER, sealed=True).model_dump()),
    ]
    epi = InMemoryEpistemics(MemoryCanon.from_events(events))
    view = epi.project(PLAYER)
    # sealed 物品的 holds 命题不得出现在投影里
    assert all(p.object != "item_relic" for p in view.known_facts)
    assert epi.knows(PLAYER, Proposition.make(PLAYER, "holds", "item_relic")) is False


# ---- BLOCKER 2:LLM 抽风 → NPC 沉默,绝不掀翻世界 --------------------------

class _RaisingProvider:
    def narrate(self, prompt): raise LLMError("模拟网络故障")
    def extract(self, text, schema): return []
    def judge(self, q, g): return True


def test_llm_error_degrades_to_stall_not_crash():
    eng = _engine(_RaisingProvider())
    res = eng.run_turn([], "你好")  # 不应抛异常
    assert res.accepted is True
    assert res.npc_lines == []        # NPC 因 LLM 故障沉默
    assert eng.clock.turn == 1        # 回合仍正常推进


# ---- 其它评审缝隙 ----------------------------------------------------------

def test_give_to_sealed_receiver_is_noop():
    canon = MemoryCanon.from_events(build_playable_events())
    canon.apply([Event(turn=1, kind=EventKind.GIVE, actor_id=PLAYER, payload={"item": COIN, "to": TRAITOR})])
    # 转给 sealed 暗桩无效:铜钱仍在玩家手里,不泄露暗桩存在
    assert canon.query(Proposition.make(PLAYER, "holds", COIN)) == TruthValue.TRUE
    assert canon.query(Proposition.make(TRAITOR, "holds", COIN)) == TruthValue.FALSE


def test_dead_player_cannot_act():
    eng = _engine(_RaisingProvider())  # provider 不会被用到(玩家先被挡)
    eng.canon.apply([Event(turn=1, kind=EventKind.KILL, payload={"target": PLAYER})])
    res = eng.run_turn([], "我还活着!")
    assert res.accepted is False
    assert any(v.rule == "life_status" for v in res.violations)


def test_location_rule_fails_closed_on_orphan_origin():
    # 角色当前位置 id 悬空(未 spawn 该地点)
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id="loc_real", name="实地").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER,
              payload=Character(id="char_x", name="X", persona=Persona(summary="x"), location_id="loc_ghost").model_dump()),
    ]
    canon = MemoryCanon.from_events(events)
    epi = InMemoryEpistemics(canon)
    cl = Claim(type=ClaimType.STATE_CHANGE, by="char_x", proposition=Proposition.make("char_x", "location", "loc_real"))
    v = LocationRule().check([cl], canon, epi)
    assert len(v) == 1 and "无法解析" in v[0].reason


class _CountingExtractProvider:
    def __init__(self, dicts):
        self.dicts = dicts
        self.extract_calls = 0
    def narrate(self, prompt): return ""
    def extract(self, text, schema):
        self.extract_calls += 1
        return self.dicts
    def judge(self, q, g): return True


def test_extract_drops_offvocab_predicate():
    from world_engine.generation.extract import extract_claims
    canon = MemoryCanon.from_events(build_playable_events())
    prov = _CountingExtractProvider([
        {"subject": SMITH, "predicate": "status", "object": "alive"},  # 词表内 → 保留
        {"subject": SMITH, "predicate": "mood", "object": "happy"},    # 词表外 → 丢弃
    ])
    claims = extract_claims("老吴看起来心情不错", actor_id=SMITH, provider=prov, canon=canon)
    assert len(claims) == 1 and claims[0].proposition.predicate == "status"


def test_extract_short_circuits_empty_text():
    from world_engine.generation.extract import extract_claims
    canon = MemoryCanon.from_events(build_playable_events())
    prov = _CountingExtractProvider([])
    assert extract_claims("   ", actor_id=SMITH, provider=prov, canon=canon) == []
    assert prov.extract_calls == 0  # 空文本不触发 LLM 调用


def test_resolve_hides_sealed_and_rejects_ambiguity():
    chars = {
        "char_a": Character(id="char_a", name="张三", persona=Persona(summary="x")),
        "char_b": Character(id="char_b", name="张三丰", persona=Persona(summary="x")),
        "char_s": Character(id="char_s", name="影", persona=Persona(summary="x"), sealed=True),
    }
    # sealed 不可寻址
    assert _resolve(chars, "影") is None
    assert _resolve(chars, "char_s") is None
    # 精确名优先
    assert _resolve(chars, "张三") == "char_a"
    # 多个包含匹配且无精确 → 歧义返回 None
    assert _resolve(chars, "张") is None
