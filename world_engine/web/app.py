"""WebApp:把引擎的可玩闭环包成给浏览器消费的 JSON 视图(零依赖)。

这一层很薄:命令语义仍由 `cli.play.handle_command` 统一负责(单一真相),
本类只做三件事 ——
  1. 单写者串行化(一把 RLock,贴合"一切写入只经导演事务");
  2. 把 `TurnResult` / 玩家视角投影翻译成 fail-closed、不泄密的 dict(§3 契约);
  3. 在 WebApp 层**自行累计**本局活指标 + 核对环(引擎无 `.metrics`,§3.4)。

fail-closed / 不泄密:只投影玩家视角;sealed 角色/物品只回**计数**(hidden_count),
绝不回传任何 sealed 文本(暗桩"潜伏的背叛者"永不出现在任何字段)。
"""
from __future__ import annotations

import threading
from collections import deque
from collections.abc import Callable

from world_engine.cli.play import HELP, PLAYER, build_engine, handle_command
from world_engine.validator.rules import DEFAULT_HARD_RULES

# 固定 seed 串(演示可复现;§3.1)
_SEED = "we-m1-0001"

# §3.2 laws 映射(key=rule.name),顺序按 DEFAULT_HARD_RULES。
_LAW_MAP = {
    "epistemic_leak": ("认知", "不得泄漏认知边界之外的事(对话/断言)"),
    "epistemic_reach": ("认知", "对他人的状态变更须在你的感知范围内(存在且同地)"),
    "life_status": ("生死", "死者不可再行动或说话"),
    "location": ("位置", "移动目标须存在且与当前地相邻"),
    "possession": ("持有", "给出的物品须确实在你手上"),
    "timeline": ("时序", "引用的回合不得早于 0 或晚于当前(不剧透未来)"),
    "genesis": ("涌现", "自发生成的新实体须与已揭示历史相容(不撞 id / 不孤悬 / 不死降生)"),
}

# §3.1 knows 的 state 由 KnowledgeStatus.value 映射而来
_KNOW_STATE = {"known": "held", "forgotten": "forgotten", "false_belief": "fading"}


class WebApp:
    """一局世界的 Web 句柄。线程安全:每个回合在 RLock 下串行落盘。

    `engine_factory` 是唯一装配点(默认 `cli.play.build_engine`):
    将来把 `SimpleDirector` 换成 M4 `StoryDirector` 只改那一处;测试也借它注入离线 Stub 世界。
    """

    def __init__(self, engine_factory: Callable = build_engine) -> None:
        self._lock = threading.RLock()
        self._make = engine_factory
        self._engine = self._make()
        self._init_session_metrics()

    # ---- 本局活指标 + 核对环(§3.4;reset 清零)----------------------------

    def _init_session_metrics(self) -> None:
        self._metrics = {
            "turns": 0,
            "player_rejections": 0,
            "npc_lines": 0,
            "npc_stalls": 0,
            "hard_rejections": 0,
        }
        self._checks: deque = deque(maxlen=6)  # 最近 ≤6 条核对记录
        self._breakage_hits = 0  # accepted 却仍含硬违规的回合数(设计上恒为 0)

    def _metrics_export(self) -> dict:
        turns = self._metrics["turns"]
        return {
            "turns": turns,
            "player_rejections": self._metrics["player_rejections"],
            "npc_lines": self._metrics["npc_lines"],
            "npc_stalls": self._metrics["npc_stalls"],
            "hard_rejections": self._metrics["hard_rejections"],
            "breakage_session": (self._breakage_hits / turns) if turns else 0.0,
        }

    # ---- 只读视图 ----------------------------------------------------------

    def state(self) -> dict:
        """玩家此刻看到的世界(仅投影,绝不含 sealed / committed)。"""
        with self._lock:
            return self._state_unlocked()

    def _state_unlocked(self) -> dict:
        eng = self._engine
        view = eng.epi.project(PLAYER)
        snap = eng.canon.snapshot()
        me = view.visible_self
        turn = eng.clock.turn

        # 实体名解析(非 sealed 才进可解析表;sealed 既不可寻址也不泄露)
        char_name = {
            cid: c.name for cid, c in snap.characters.items() if not c.sealed
        }
        loc_name = {lid: l.name for lid, l in snap.locations.items()}
        item_name = {
            iid: it.name for iid, it in snap.items.items() if not it.sealed
        }

        here = snap.locations.get(me.location_id) if me.location_id else None

        # exits:当前地点 connections 中非 sealed 的地点
        exits = []
        if here is not None:
            for cid in here.connections:
                loc = snap.locations.get(cid)
                if loc is not None and not getattr(loc, "sealed", False):
                    exits.append({"id": loc.id, "name": loc.name})

        # inventory:me 手上非 sealed 物品
        inventory = []
        for iid in me.inventory:
            it = snap.items.get(iid)
            if it is not None and not it.sealed:
                inventory.append({"id": it.id, "name": it.name})

        # present:感知范围内他人(投影已剔除 sealed)
        present = [
            {
                "id": o.id,
                "name": o.name,
                "initial": o.name[0] if o.name else "?",
                "tone": "jade",
                "role": "NPC",
            }
            for o in view.visible_others
        ]
        present_ids = {o.id for o in view.visible_others}

        # knows:玩家 known_facts → 可读标签(§3.3),salience/state 查 active_knowledge
        knows = self._build_knows(view, eng, char_name, loc_name, item_name)

        # hidden_count:玩家当前地点内 sealed 角色 + sealed 物品(仅计数,不含文本)
        hidden_count = self._hidden_count(snap, me.location_id)

        # laws:DEFAULT_HARD_RULES 映射(§3.2)
        laws = []
        for rule in DEFAULT_HARD_RULES:
            kind, text = _LAW_MAP.get(rule.name, ("规则", rule.name))
            laws.append({"id": rule.name, "kind": kind, "text": text})

        # facts:从 snapshot 合成的非 sealed 权威事实(§3.1)
        facts = self._build_facts(snap, loc_name, turn)

        # characters:非 sealed 全角色名册(§3.1)
        characters = []
        for c in snap.characters.values():
            if c.sealed:
                continue
            characters.append({
                "id": c.id,
                "name": c.name,
                "role": "玩家角色" if c.is_player else "NPC",
                "initial": c.name[0] if c.name else "?",
                "tone": "seal" if c.is_player else "jade",
                "alive": c.life.value == "alive",
                "loc": loc_name.get(c.location_id, "？") if c.location_id else "？",
                "present": c.location_id == me.location_id,
                "pov": c.id == PLAYER,
            })

        return {
            "world": {
                "title": "世界引擎",
                "genre": "民国·荒村",
                "turn": turn,
                "seed": _SEED,
                "provider": eng.provider.__class__.__name__,
                "director": True,
            },
            "pov": {
                "id": me.id,
                "name": me.name,
                "role": "玩家角色",
                "initial": me.name[0] if me.name else "无",
                "tone": "seal",
                "alive": me.life.value == "alive",
            },
            "scene": {"place": view.location_name, "time": f"第 {turn} 回合"},
            "render": view.render(),
            "present": present,
            "exits": exits,
            "inventory": inventory,
            "knows": knows,
            "hidden_count": hidden_count,
            "laws": laws,
            "facts": facts,
            "threads": [],
            "characters": characters,
            "checks": list(self._checks),
            "metrics": self._metrics_export(),
        }

    # ---- knows 标签合成(§3.3)---------------------------------------------

    def _build_knows(self, view, eng, char_name, loc_name, item_name) -> list:
        # active_knowledge 里玩家的命题 → key → (salience, status)
        salience_by_key: dict = {}
        status_by_key: dict = {}
        for k in eng.epi.active_knowledge():
            if k.holder_id != PLAYER:
                continue
            key = k.proposition.key()
            salience_by_key[key] = k.salience
            status_by_key[key] = k.status.value

        def ent(eid):
            if eid == PLAYER:
                return "你"
            return char_name.get(eid) or loc_name.get(eid) or item_name.get(eid) or str(eid)

        out = []
        for p in view.known_facts:
            key = p.key()
            salience = salience_by_key.get(key, 1.0)  # 查不到 → 可感知事实
            status = status_by_key.get(key, "known")
            level = max(1, round(salience * 5))
            subj = ent(p.subject)
            text = self._knows_label(p, subj, char_name, loc_name, item_name)
            out.append({
                "id": f"{p.subject}|{p.predicate}|{p.object}",
                "text": text,
                "salience": level,
                "state": _KNOW_STATE.get(status, "held"),
            })
        return out

    @staticmethod
    def _knows_label(p, subj, char_name, loc_name, item_name) -> str:
        pred = p.predicate
        obj = p.object
        if pred == "location":
            obj_name = loc_name.get(obj, obj)
            return f"{subj} · 身处 {obj_name}"
        if pred == "status":
            return f"{subj} · " + ("在世" if obj == "alive" else "已故")
        if pred == "holds":
            obj_name = item_name.get(obj, obj)
            return f"{subj} · 持有 {obj_name}"
        if isinstance(pred, str) and pred.startswith("relation:"):
            return f"{subj} · 关系:{pred[len('relation:'):]} {obj}"
        return f"{subj} · {pred} {obj}"

    # ---- hidden_count(§3.1;仅计数,不含文本)----------------------------

    @staticmethod
    def _hidden_count(snap, location_id) -> int:
        if location_id is None:
            return 0
        n = 0
        for c in snap.characters.values():
            if c.sealed and c.location_id == location_id:
                n += 1
        for it in snap.items.values():
            if it.sealed and it.location_id == location_id:
                n += 1
        return n

    # ---- facts 合成(§3.1;仅非 sealed)-----------------------------------

    @staticmethod
    def _build_facts(snap, loc_name, turn) -> list:
        facts = []
        for c in snap.characters.values():
            if c.sealed:
                continue
            alive = c.life.value == "alive"
            facts.append({
                "k": "alive",
                "subj": c.name,
                "v": "在世" if alive else "亡",
                "state": "verified" if alive else "rejected",
                "turn": turn,
            })
            facts.append({
                "k": "loc",
                "subj": c.name,
                "v": loc_name.get(c.location_id, "？") if c.location_id else "？",
                "state": "verified",
                "turn": turn,
            })
        for it in snap.items.values():
            if it.sealed or not it.holder_id:
                continue
            holder = snap.characters.get(it.holder_id)
            if holder is None or holder.sealed:
                continue
            facts.append({
                "k": "holds",
                "subj": holder.name,
                "v": it.name,
                "state": "verified",
                "turn": turn,
            })
        return facts

    # ---- 一个回合 ----------------------------------------------------------

    def command(self, raw: str) -> dict:
        """跑一行命令,返回结构化结果 + 刷新后的世界状态。

        任何意外都不掀翻整局世界(in-memory),与 CLI 的兜底一致。
        """
        raw = (raw or "").strip()
        if not raw:
            return {"type": "noop", "state": self.state()}

        with self._lock:
            try:
                result, msg = handle_command(self._engine, raw)
            except Exception as e:  # 与 cli.play.main 的兜底同义
                return {
                    "type": "error",
                    "text": f"这一步出错了({type(e).__name__}: {e});世界状态已保留,请重试。",
                    "state": self._state_unlocked(),
                }

            if msg == "__quit__":
                return {"type": "quit", "state": self._state_unlocked()}

            if result is not None:
                # 在投影刷新前先采指标(present 取动作前的同场他人)
                self._record_turn(raw, result)
                out = self._turn_to_dict(result)
            elif msg is HELP:
                out = {"type": "help", "text": msg}
            elif msg:
                # 解析层就被挡下(地名/对象无法识别),没真正跑回合
                out = {"type": "notice", "text": msg}
            else:
                out = {"type": "noop"}

            out["state"] = self._state_unlocked()
            return out

    # ---- 指标累计 + 核对环(§3.4)-----------------------------------------

    def _record_turn(self, raw: str, result) -> None:
        present_others = list(getattr(result, "npc_lines", []))
        # 同场他人数:用投影(动作落盘后该回合的同场仍可投影;但更稳妥用 npc_lines 与 present 比)
        eng = self._engine
        try:
            present_count = len(eng.epi.project(PLAYER).visible_others)
        except Exception:
            present_count = len(present_others)

        self._metrics["turns"] += 1
        self._metrics["npc_lines"] += len(result.npc_lines)
        self._metrics["npc_stalls"] += max(0, present_count - len(result.npc_lines))

        hard = [v for v in result.violations if v.severity == "hard"]
        self._metrics["hard_rejections"] += len(hard)
        if not result.accepted:
            self._metrics["player_rejections"] += 1
        if result.accepted and hard:
            self._breakage_hits += 1  # 设计上恒不触发(fail-closed 的证明)

        if result.accepted:
            why = "无硬事实冲突"
            verdict = "PASS"
            state = "verified"
        else:
            why = hard[0].reason if hard else "被引擎挡下"
            verdict = "REJECT"
            state = "rejected"
        self._checks.append({
            "line": raw,
            "verdict": verdict,
            "why": why,
            "state": state,
        })

    @staticmethod
    def _turn_to_dict(result) -> dict:
        return {
            "type": "turn",
            "accepted": bool(result.accepted),
            "verdict": "pass" if result.accepted else "reject",
            "render": result.render,
            "npc_lines": [{"name": n, "line": line} for n, line in result.npc_lines],
            "revelations": list(getattr(result, "revelations", [])),
            "violations": [
                {"rule": v.rule, "severity": v.severity, "reason": v.reason}
                for v in result.violations
            ],
        }

    # ---- 重开 --------------------------------------------------------------

    def reset(self) -> dict:
        """重开一局(丢弃当前内存世界,重新装配;本局指标清零)。"""
        with self._lock:
            self._engine = self._make()
            self._init_session_metrics()
            return self._state_unlocked()
