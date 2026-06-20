"""Web 可玩界面:WebApp 视图翻译 + http.server 路由(全程离线,绝不联网)。

与 test_turn_loop 同源装配世界,但注入 StubProvider 工厂,保证不读 .env、不触网。
所有断言对齐 docs/INTEGRATION-SPEC.md §3 冻结契约。
"""
from __future__ import annotations

import json
import threading
from http.client import HTTPConnection

import pytest

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.cli.play import PLAYER, build_playable_events
from world_engine.director.director import SimpleDirector
from world_engine.engine.clock import Clock
from world_engine.engine.loop import Engine
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.llm.stub import StubProvider
from world_engine.schemas.generation import Violation
from world_engine.web.app import WebApp
from world_engine.web.server import make_server


def _offline_engine() -> Engine:
    canon = MemoryCanon.from_events(build_playable_events())
    epi = InMemoryEpistemics(canon)
    director = SimpleDirector(canon, PLAYER)
    return Engine(canon, epi, director, StubProvider(), Clock(), PLAYER)


@pytest.fixture
def app() -> WebApp:
    return WebApp(engine_factory=_offline_engine)


# ---- 只读视图:玩家投影(§3.1)--------------------------------------------

def test_initial_state_shape(app):
    s = app.state()
    assert s["world"]["turn"] == 0
    assert s["world"]["title"] == "世界引擎"
    assert s["world"]["genre"] == "民国·荒村"
    assert s["world"]["provider"] == "StubProvider"
    assert s["world"]["director"] is True
    assert s["pov"]["name"] == "无名旅人"
    assert s["pov"]["role"] == "玩家角色"
    assert s["pov"]["tone"] == "seal"
    assert s["pov"]["alive"] is True
    assert s["scene"]["place"] == "村口广场"
    assert s["scene"]["time"] == "第 0 回合"
    assert [p["name"] for p in s["present"]] == ["铁匠老吴"]
    assert all(p["tone"] == "jade" for p in s["present"])
    assert [e["name"] for e in s["exits"]] == ["铁铺"]
    assert [i["name"] for i in s["inventory"]] == ["铜钱"]


def test_state_has_full_spec_fields(app):
    """§3.1 全字段齐备。"""
    s = app.state()
    for key in (
        "world", "pov", "scene", "render", "present", "exits", "inventory",
        "knows", "hidden_count", "laws", "facts", "threads", "characters",
        "checks", "metrics",
    ):
        assert key in s, f"缺字段 {key}"
    # threads 恒空(SimpleDirector 无伏线)
    assert s["threads"] == []
    # checks 起始为空环
    assert s["checks"] == []


def test_laws_map_matches_default_hard_rules(app):
    """§3.2 laws 顺序与映射。"""
    s = app.state()
    ids = [law["id"] for law in s["laws"]]
    assert ids == [
        "epistemic_leak", "epistemic_reach", "life_status",
        "location", "possession", "timeline", "genesis",
    ]
    by_id = {law["id"]: law for law in s["laws"]}
    assert by_id["epistemic_leak"]["kind"] == "认知"
    assert by_id["life_status"]["kind"] == "生死"
    assert by_id["location"]["kind"] == "位置"
    assert by_id["possession"]["kind"] == "持有"
    assert by_id["timeline"]["kind"] == "时序"
    assert by_id["genesis"]["kind"] == "涌现"  # M7 涌现式生成接入世界律面板


def test_facts_synthesis_non_sealed(app):
    """§3.1 facts:非 sealed 角色的 alive/loc + 持有物的 holds。"""
    s = app.state()
    facts = s["facts"]
    # 旅人在世
    assert any(f["k"] == "alive" and f["subj"] == "无名旅人"
               and f["v"] == "在世" and f["state"] == "verified" for f in facts)
    # 旅人在村口广场
    assert any(f["k"] == "loc" and f["subj"] == "无名旅人"
               and f["v"] == "村口广场" for f in facts)
    # 旅人持有铜钱
    assert any(f["k"] == "holds" and f["subj"] == "无名旅人"
               and f["v"] == "铜钱" and f["state"] == "verified" for f in facts)
    assert all(f["turn"] == 0 for f in facts)


def test_characters_roster_non_sealed(app):
    """§3.1 characters:非 sealed 名册,标注 pov/present/loc。"""
    s = app.state()
    names = {c["name"] for c in s["characters"]}
    assert names == {"无名旅人", "铁匠老吴"}  # 背叛者(sealed)不出现
    pov = next(c for c in s["characters"] if c["pov"])
    assert pov["name"] == "无名旅人" and pov["role"] == "玩家角色" and pov["tone"] == "seal"
    smith = next(c for c in s["characters"] if c["name"] == "铁匠老吴")
    assert smith["role"] == "NPC" and smith["tone"] == "jade"
    assert smith["present"] is True and smith["loc"] == "村口广场"


def test_knows_labels(app):
    """§3.3 knows 标签格式可读。"""
    s = app.state()
    texts = [k["text"] for k in s["knows"]]
    # 旅人持有铜钱 → "你 · 持有 铜钱"
    assert any("你 · 持有 铜钱" == t for t in texts)
    for k in s["knows"]:
        assert 1 <= k["salience"] <= 5
        assert k["state"] in ("held", "forgotten", "fading")


def test_hidden_count_counts_sealed_in_location(app):
    """§3.1 hidden_count:玩家所在地的 sealed 角色/物品计数(背叛者在村口)。"""
    s = app.state()
    assert s["hidden_count"] == 1  # char_traitor(sealed)在村口广场


def test_state_never_leaks_sealed(app):
    """sealed 暗桩(背叛者)绝不进入任何投影字段(全 JSON 扫描)。"""
    s = app.state()
    blob = json.dumps(s, ensure_ascii=False)
    assert "背叛者" not in blob and "traitor" not in blob
    # 逐子树再确认 knows/facts/characters/hidden 无泄漏
    for field in ("knows", "facts", "characters"):
        sub = json.dumps(s[field], ensure_ascii=False)
        assert "背叛者" not in sub and "traitor" not in sub
    # hidden_count 只是计数,不是文本
    assert isinstance(s["hidden_count"], int)


def test_no_leak_after_any_command(app):
    """任意命令后,刷新的 state 与 command 回包都不含 sealed 文本。"""
    for cmd in ("look", "go 铁铺", "你好,老吴。", "give 铜钱 铁匠老吴", "go 村口广场"):
        r = app.command(cmd)
        blob = json.dumps(r, ensure_ascii=False)
        assert "背叛者" not in blob and "traitor" not in blob


# ---- 命令:回合(§3.5)----------------------------------------------------

def test_look_returns_turn(app):
    r = app.command("look")
    assert r["type"] == "turn"
    assert r["accepted"] is True
    assert r["verdict"] == "pass"
    assert "村口广场" in r["render"]
    assert r["state"]["world"]["turn"] == 1  # look = 一个空回合,时钟照常推进


def test_go_moves_and_refreshes_state(app):
    r = app.command("go 铁铺")
    assert r["type"] == "turn" and r["accepted"] is True
    s = r["state"]
    assert s["scene"]["place"] == "铁铺"
    assert s["present"] == []  # 铁匠留在村口,铁铺四下无人
    assert [e["name"] for e in s["exits"]] == ["村口广场"]
    # 走出村口后,该地无 sealed 实体 → hidden_count 归零
    assert s["hidden_count"] == 0


def test_say_gets_npc_line_and_advances_clock(app):
    r = app.command("你好,老吴。")
    assert r["type"] == "turn" and r["accepted"] is True
    assert any(n["name"] == "铁匠老吴" for n in r["npc_lines"])
    assert r["state"]["world"]["turn"] == 1


def test_unknown_place_is_a_notice_not_a_crash(app):
    r = app.command("go 月球")
    assert r["type"] == "notice"
    assert "月球" in r["text"]
    assert r["state"]["scene"]["place"] == "村口广场"  # 没动


def test_give_to_self_is_a_notice(app):
    r = app.command("give 铜钱 无名旅人")
    assert r["type"] == "notice"
    assert "自己" in r["text"]


def test_help_and_empty(app):
    assert app.command("help")["type"] == "help"
    assert app.command("   ")["type"] == "noop"


def test_reset_restarts_world(app):
    app.command("go 铁铺")
    s = app.reset()
    assert s["scene"]["place"] == "村口广场"
    assert s["world"]["turn"] == 0
    # reset 清零本局指标与核对环
    assert s["metrics"]["turns"] == 0
    assert s["checks"] == []


# ---- 本局活指标 + 核对环(§3.4)------------------------------------------

def test_metrics_and_checks_ring(app):
    """指标累计、核对入环、breakage 恒 0。"""
    app.command("look")
    app.command("go 铁铺")
    s = app.state()
    m = s["metrics"]
    assert m["turns"] == 2
    assert m["player_rejections"] == 0
    assert m["hard_rejections"] == 0
    assert m["breakage_session"] == 0.0
    # 两条核对入环,均 PASS
    assert len(s["checks"]) == 2
    assert all(c["verdict"] == "PASS" and c["state"] == "verified" for c in s["checks"])
    assert s["checks"][0]["line"] == "look"


def test_checks_ring_keeps_last_six(app):
    """核对环只保留最近 6 条。"""
    for _ in range(8):
        app.command("look")
    s = app.state()
    assert len(s["checks"]) == 6
    assert s["metrics"]["turns"] == 8


def test_metrics_reset_on_reset(app):
    app.command("look")
    app.command("look")
    assert app.state()["metrics"]["turns"] == 2
    app.reset()
    assert app.state()["metrics"]["turns"] == 0


# ---- 翻译单元(覆盖引擎拒绝路径)------------------------------------------

def test_reject_serialization():
    """accepted=False 的回合被翻成结构化 reject(覆盖引擎拒绝路径的翻译)。"""
    class _Fake:
        accepted = False
        render = "(打回)"
        npc_lines = []
        violations = [Violation(rule="location", severity="hard", reason="不相邻")]

    d = WebApp._turn_to_dict(_Fake())
    assert d["accepted"] is False
    assert d["verdict"] == "reject"
    assert d["violations"][0]["rule"] == "location"
    assert d["violations"][0]["reason"] == "不相邻"


# ---- HTTP 路由(真起一台服务器,本机回环)--------------------------------

@pytest.fixture
def live_server():
    httpd = make_server("127.0.0.1", 0, app=WebApp(engine_factory=_offline_engine))
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    host, port = httpd.server_address[0], httpd.server_address[1]
    try:
        yield host, port
    finally:
        httpd.shutdown()
        httpd.server_close()
        t.join(timeout=2)


def _request(host, port, method, path, body=None):
    conn = HTTPConnection(host, port, timeout=5)
    headers = {}
    payload = None
    if body is not None:
        payload = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    conn.request(method, path, body=payload, headers=headers)
    res = conn.getresponse()
    data = res.read()
    conn.close()
    return res.status, res.getheader("Content-Type", ""), data


def test_http_index_and_static(live_server):
    host, port = live_server
    status, ctype, body = _request(host, port, "GET", "/")
    assert status == 200 and "text/html" in ctype
    assert b"<html" in body.lower()

    status, ctype, _ = _request(host, port, "GET", "/static/app.js")
    assert status == 200 and "javascript" in ctype

    status, ctype, _ = _request(host, port, "GET", "/static/style.css")
    assert status == 200 and "text/css" in ctype


def test_http_state_and_command(live_server):
    host, port = live_server
    status, ctype, body = _request(host, port, "GET", "/api/state")
    assert status == 200 and "application/json" in ctype
    state = json.loads(body)
    assert state["scene"]["place"] == "村口广场"

    status, _, body = _request(host, port, "POST", "/api/command", {"command": "go 铁铺"})
    assert status == 200
    r = json.loads(body)
    assert r["type"] == "turn" and r["state"]["scene"]["place"] == "铁铺"


def test_http_reset(live_server):
    host, port = live_server
    _request(host, port, "POST", "/api/command", {"command": "go 铁铺"})
    status, _, body = _request(host, port, "POST", "/api/reset", {})
    assert status == 200
    assert json.loads(body)["state"]["scene"]["place"] == "村口广场"


def test_http_unknown_route_404(live_server):
    host, port = live_server
    status, _, _ = _request(host, port, "GET", "/static/../app.py")
    assert status == 404
    status, _, _ = _request(host, port, "GET", "/nope")
    assert status == 404
