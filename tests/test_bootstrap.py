"""M0 引导闭环:装配世界、跑空回合、核对不变量。"""
from world_engine.bootstrap import (
    NPC_ID,
    PLAYER_ID,
    assert_ledger_matches_canon,
    bootstrap_world,
    run_empty_turn,
)


def test_bootstrap_loads_one_loc_player_npc():
    world = bootstrap_world()
    state = world.canon.snapshot()
    assert len(state.locations) == 1
    assert PLAYER_ID in state.characters
    assert NPC_ID in state.characters
    assert state.characters[PLAYER_ID].is_player is True
    assert state.characters[NPC_ID].is_player is False


def test_empty_turn_advances_clock():
    world = bootstrap_world()
    assert world.clock.turn == 0
    out = run_empty_turn(world)
    assert world.clock.turn == 1
    assert "第 1 回合" in out


def test_invariant_holds_after_bootstrap():
    world = bootstrap_world()
    assert_ledger_matches_canon(world)  # 不抛异常即通过


def test_bootstrap_persists_when_path_given(tmp_path):
    path = tmp_path / "save.jsonl"
    bootstrap_world(ledger_path=str(path))
    assert path.exists()
    # 3 条 spawn 事件
    assert sum(1 for _ in path.open(encoding="utf-8")) == 3
