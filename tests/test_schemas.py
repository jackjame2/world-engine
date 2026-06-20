"""schemas 层基础校验。"""
from world_engine.schemas.common import LifeStatus, TruthValue, new_id
from world_engine.schemas.entities import Character, MemoryProfile, Persona
from world_engine.schemas.facts import Proposition


def test_new_id_has_prefix():
    cid = new_id("char")
    assert cid.startswith("char_")
    assert len(cid) > len("char_")


def test_new_id_is_unique():
    assert new_id("x") != new_id("x")


def test_truthvalue_distinguishes_false_and_unknown():
    # "未知" 与 "为假" 必须是不同的值(开发文档 §3.3)
    assert TruthValue.FALSE != TruthValue.UNKNOWN


def test_proposition_make_equiv_to_kwargs():
    a = Proposition.make("char_1", "status", "dead")
    b = Proposition(subject="char_1", predicate="status", object="dead")
    assert a == b
    assert a.key() == ("char_1", "status", "dead")


def test_character_defaults_are_independent():
    # default_factory 保证可变默认不被多个实例共享
    a = Character(name="A", persona=Persona(summary="x"))
    b = Character(name="B", persona=Persona(summary="y"))
    a.inventory.append("item_1")
    assert b.inventory == []
    assert a.life is LifeStatus.ALIVE
    assert isinstance(a.memory, MemoryProfile)
    # 两个角色拿到的是各自独立的 id
    assert a.id != b.id
