"""M7:涌现实体 id 的确定性(纯函数 + 运行期零熵)—— 见 ADR 0012。"""
from __future__ import annotations

import ast
import pathlib

from world_engine.genesis.ids import genesis_id


def test_pure_function_same_inputs():
    a = genesis_id(1, "stage_empty", "spawn_character", "安雅")
    b = genesis_id(1, "stage_empty", "spawn_character", "安雅")
    assert a == b


def test_different_turn_diff_id():
    assert genesis_id(1, "stage_empty", "spawn_character", "安雅") != genesis_id(
        3, "stage_empty", "spawn_character", "安雅"
    )


def test_prefix_by_kind():
    assert genesis_id(0, "t", "spawn_character", "x").startswith("char_")
    assert genesis_id(0, "t", "spawn_location", "x").startswith("loc_")
    assert genesis_id(0, "t", "spawn_item", "x").startswith("item_")


def test_no_runtime_randomness_imports():
    """钉死"运行期零熵":ids 模块不得引入 random / uuid。"""
    import world_engine.genesis.ids as m

    tree = ast.parse(pathlib.Path(m.__file__).read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert "random" not in imported and "uuid" not in imported
