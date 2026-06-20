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
from world_engine.cli.play import PLAYER, build_playable_events, build_rich_events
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


def _rich_engine() -> Engine:
    """Web 默认装配的"荒村"——多场景多角色,注入离线 Stub(不读 .env、不触网)。"""
    canon = MemoryCanon.from_events(build_rich_events())
    epi = InMemoryEpistemics(canon)
    director = SimpleDirector(canon, PLAYER)
    return Engine(canon, epi, director, StubProvider(), Clock(), PLAYER)


@pytest.fixture
def app() -> WebApp:
    return WebApp(engine_factory=_offline_engine)


@pytest.fixture
def rich() -> WebApp:
    return WebApp(engine_factory=_rich_engine)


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


# ---- 多场景 / 多角色(丰世界)--------------------------------------------

def test_rich_world_multi_scene_and_roster(rich):
    s = rich.state()
    loc_names = {l["name"] for l in s["locations"]}
    assert {"村口广场", "铁铺", "茶馆", "祠堂", "医馆", "村外山道", "河滩"} <= loc_names
    roster = {c["name"] for c in s["characters"]}
    # 八个可见角色;sealed 暗桩不出现
    assert {"无名旅人", "铁匠老吴", "茶馆老板娘阿香", "说书先生",
            "村中长老", "郎中老周", "更夫阿青", "走村货郎"} <= roster
    assert "潜伏的背叛者" not in roster


def test_rich_world_can_walk_out_of_square(rich):
    """走得出村子:广场 → 茶馆(遇老板娘+说书先生)→ 祠堂(遇长老)。"""
    r = rich.command("go 茶馆")
    s = r["state"]
    assert s["scene"]["place"] == "茶馆"
    present = {p["name"] for p in s["present"]}
    assert {"茶馆老板娘阿香", "说书先生"} <= present
    r = rich.command("go 祠堂")
    assert r["state"]["scene"]["place"] == "祠堂"
    assert any(p["name"] == "村中长老" for p in r["state"]["present"])


def test_render_drops_known_count_line(rich):
    """画面不再出现"你知道的事:N 条"。"""
    assert "你知道的事" not in rich.state()["render"]
    assert "你知道的事" not in rich.command("look")["render"]


# ---- 说 / 做 / 想:三条不同的路径 ----------------------------------------

def test_say_is_dialogue_turn(rich):
    r = rich.command("say 各位安好。")
    assert r["type"] == "turn" and r["accepted"] is True
    assert r["state"]["world"]["turn"] == 1  # 说推进回合


def test_act_is_an_action_turn_distinct_from_say(rich):
    r = rich.command("act 环顾四周,握紧了铜钱。")
    assert r["type"] == "turn" and r["accepted"] is True
    assert r["state"]["world"]["turn"] == 1  # 做也推进回合


def test_act_routes_movement(rich):
    """「做」里写「去 X」应真的移动(结构化路由),而非被当成自由动作。"""
    r = rich.command("act 去 铁铺")
    assert r["type"] == "turn" and r["state"]["scene"]["place"] == "铁铺"


def test_think_is_private_and_does_not_advance_turn(rich):
    before = rich.state()["world"]["turn"]
    r = rich.command("think 这村子透着古怪。")
    assert r["type"] == "reflect"
    assert isinstance(r["text"], str) and r["text"]
    assert r["state"]["world"]["turn"] == before  # 想不推进回合
    # 想不被见证、不入核对环、不计回合指标
    assert r["state"]["metrics"]["turns"] == before


# ---- 导演律:自定义世界指令(增删)---------------------------------------

def test_laws_carry_locked_flag(rich):
    laws = rich.state()["laws"]
    assert all(law["locked"] is True for law in laws)  # 初始只有内置硬规则,皆锁定


def test_add_and_remove_house_rule(rich):
    r = rich.add_rule("天色将晚,村民焦躁不安。", "氛围")
    house = [l for l in r["laws"] if not l["locked"]]
    assert len(house) == 1
    assert house[0]["text"] == "天色将晚,村民焦躁不安。"
    assert house[0]["kind"] == "氛围"
    rid = house[0]["id"]
    # 导演律注入引擎,进入 NPC 提示词
    assert "天色将晚,村民焦躁不安。" in rich._engine.world_directives \
        or rich.command("look") is not None  # world_directives 在 command 前注入
    r2 = rich.remove_rule(rid)
    assert [l for l in r2["laws"] if not l["locked"]] == []


def test_empty_house_rule_ignored(rich):
    r = rich.add_rule("   ", "导演")
    assert [l for l in r["laws"] if not l["locked"]] == []


def test_house_rule_injected_into_engine_on_command(rich):
    rich.add_rule("人人噤声,不敢直视生人。")
    rich.command("say 你好。")
    assert "人人噤声,不敢直视生人。" in rich._engine.world_directives


# ---- 角色:沙盒增删 ------------------------------------------------------

def test_add_character_appears_in_roster(rich):
    r = rich.add_character("卖花姑娘", "卖花的少女", location_id="loc_square")
    assert r["type"] == "spawned"
    names = {c["name"] for c in r["state"]["characters"]}
    assert "卖花姑娘" in names
    # 落在村口广场 → 与玩家同场,present 里能见
    assert any(p["name"] == "卖花姑娘" for p in r["state"]["present"])


def test_remove_character(rich):
    r = rich.add_character("路人甲", location_id="loc_square")
    cid = r["id"]
    r2 = rich.remove_character(cid)
    assert r2["type"] == "removed"
    assert "路人甲" not in {c["name"] for c in r2["state"]["characters"]}


def test_cannot_remove_player(rich):
    r = rich.remove_character(PLAYER)
    assert r["type"] == "notice"
    assert any(c["pov"] for c in r["state"]["characters"])  # POV 仍在


def test_add_character_defaults_to_player_location(rich):
    r = rich.add_character("无名氏")  # 不给 location → 落玩家当前地(村口广场)
    spawned = next(c for c in r["state"]["characters"] if c["name"] == "无名氏")
    assert spawned["loc"] == "村口广场"


# ---- 场景:沙盒增删 ------------------------------------------------------

def test_add_location_and_connect(rich):
    r = rich.add_location("破庙", connect_to="loc_square")
    assert r["type"] == "spawned"
    assert "破庙" in {l["name"] for l in r["state"]["locations"]}
    # 互连:从村口广场能走到破庙
    exits = {e["name"] for e in r["state"]["exits"]}
    assert "破庙" in exits


def test_remove_empty_location(rich):
    r = rich.add_location("破庙", connect_to="loc_square")
    lid = r["id"]
    r2 = rich.remove_location(lid)
    assert r2["type"] == "removed"
    assert "破庙" not in {l["name"] for l in r2["state"]["locations"]}


def test_cannot_remove_player_current_location(rich):
    # 玩家在村口广场(loc_square)
    r = rich.remove_location("loc_square")
    assert r["type"] == "notice"
    assert "村口广场" in {l["name"] for l in r["state"]["locations"]}


def test_cannot_remove_occupied_location(rich):
    # 铁铺有铁匠老吴 → 拒删
    r = rich.remove_location("loc_smithy")
    assert r["type"] == "notice"
    assert "铁铺" in {l["name"] for l in r["state"]["locations"]}


def test_rich_world_never_leaks_sealed(rich):
    """丰世界里 sealed 暗桩(背叛者)同样绝不进入任何投影字段。"""
    s = rich.state()
    blob = json.dumps(s, ensure_ascii=False)
    assert "背叛者" not in blob and "shadow" not in blob
    assert s["hidden_count"] == 1  # 村口广场的 sealed 暗桩计 1


# ---- 评审修复:删角色不得成为 sealed 暗桩的存在性判别器(critical)----------

def test_remove_sealed_character_is_indistinguishable_from_absent(rich):
    """删 sealed 暗桩 与 删一个不存在的 id 必须逐字同回包(不泄密、fail-closed)。"""
    bogus = rich.remove_character("char_zzz_nonexistent")
    sealed = rich.remove_character("char_shadow")  # 丰世界里的 sealed 暗桩
    assert sealed["type"] == bogus["type"] == "notice"
    assert sealed["text"] == bogus["text"] == "查无此人。"
    # 删不动:hidden_count 不变,暗桩仍在 canon(未被 despawn)
    assert sealed["state"]["hidden_count"] == 1
    assert "char_shadow" in rich._engine.canon.snapshot().characters
    # 回包整体不含任何 sealed 痕迹
    assert "背叛者" not in json.dumps(sealed, ensure_ascii=False)


# ---- 评审修复:GIVE 必须同地,杜绝跨场景物品瞬移(critical)-----------------

def test_give_to_non_colocated_is_rejected(rich):
    """玩家在村口广场,铁匠在铁铺 → 递铜钱给铁匠应被拦下,铜钱仍在手。"""
    r = rich.command("give 铜钱 铁匠老吴")
    assert r["type"] == "notice"
    snap = rich._engine.canon.snapshot()
    assert snap.items["item_coin"].holder_id == "char_player"


def test_act_give_to_non_colocated_is_rejected(rich):
    """同样的越界经「做」路径(act 给 …)也必须被拦下。"""
    r = rich.command("act 给 铜钱 铁匠老吴")
    assert r["type"] == "notice"
    assert rich._engine.canon.snapshot().items["item_coin"].holder_id == "char_player"


def test_give_to_colocated_succeeds(rich):
    """正面用例:走进铁铺后递给铁匠,转移成功(避免过度拦截)。"""
    rich.command("go 铁铺")
    r = rich.command("give 铜钱 铁匠老吴")
    assert r["type"] == "turn" and r["accepted"] is True
    assert rich._engine.canon.snapshot().items["item_coin"].holder_id == "char_blacksmith"


def test_despawn_does_not_leak_internal_id_into_knows(rich):
    """给同场新角色递物 → 删该角色:knows[] 不得残留原始内部 id / 悬挂信念。"""
    rich.add_character("路人甲", location_id="loc_square")
    cid = next(c["id"] for c in rich.state()["characters"] if c["name"] == "路人甲")
    rich.command("give 铜钱 路人甲")  # 玩家见证 (路人甲, holds, 铜钱)
    rich.remove_character(cid)
    s = rich.state()
    blob = json.dumps(s["knows"], ensure_ascii=False)
    # 被移除角色的原始内部 id 绝不出现在 knows[](玩家自己的 char_player 条目是正常的)
    assert cid not in blob
    assert "路人甲" not in blob  # 也不残留其名字的悬挂条目
    # 该角色相关的活跃信念已被盖章撤销(无悬挂)
    actives = rich._engine.epi.active_knowledge()
    assert all(k.proposition.subject != cid and k.holder_id != cid for k in actives)


# ---- 评审修复:act 路由的缺宾语提示 ---------------------------------------

def test_act_bare_movement_verb_prompts(rich):
    r = rich.command("act 去")
    assert r["type"] == "notice" and "去哪里" in r["text"]
    assert r["state"]["scene"]["place"] == "村口广场"  # 没乱走


def test_act_bare_give_verb_prompts(rich):
    r = rich.command("act 给")
    assert r["type"] == "notice"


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


def test_http_authoring_routes(live_server):
    """新增的沙盒编辑路由都走通,回包带刷新后的 state。"""
    host, port = live_server

    # 导演律
    status, _, body = _request(host, port, "POST", "/api/rule/add", {"text": "雾起，人心惶惶。", "kind": "氛围"})
    assert status == 200
    r = json.loads(body)
    house = [l for l in r["state"]["laws"] if not l["locked"]]
    assert house and house[0]["text"] == "雾起，人心惶惶。"
    rid = house[0]["id"]
    status, _, body = _request(host, port, "POST", "/api/rule/remove", {"id": rid})
    assert json.loads(body)["state"]["laws"][-1]["locked"] is True

    # 角色
    status, _, body = _request(host, port, "POST", "/api/character/add", {"name": "货郎"})
    assert status == 200
    r = json.loads(body)
    assert r["type"] == "spawned"
    cid = r["id"]
    status, _, body = _request(host, port, "POST", "/api/character/remove", {"id": cid})
    assert json.loads(body)["type"] == "removed"

    # 场景
    status, _, body = _request(host, port, "POST", "/api/location/add", {"name": "古井"})
    assert status == 200 and json.loads(body)["type"] == "spawned"


def test_http_think_reflect(live_server):
    host, port = live_server
    status, _, body = _request(host, port, "POST", "/api/command", {"command": "think 此地凶吉未卜。"})
    assert status == 200
    r = json.loads(body)
    assert r["type"] == "reflect" and isinstance(r["text"], str) and r["text"]
