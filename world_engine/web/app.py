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
from world_engine.schemas.common import new_id
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind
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
        self._house_rules: list[dict] = []  # 自定义导演律 [{id, kind, text}]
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

        # laws:DEFAULT_HARD_RULES 映射(§3.2)+ 自定义导演律(可增删)
        laws = []
        for rule in DEFAULT_HARD_RULES:
            kind, text = _LAW_MAP.get(rule.name, ("规则", rule.name))
            laws.append({"id": rule.name, "kind": kind, "text": text, "locked": True})
        for r in self._house_rules:
            laws.append({"id": r["id"], "kind": r["kind"], "text": r["text"], "locked": False})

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
            "locations": [{"id": lid, "name": l.name} for lid, l in snap.locations.items()],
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
            return char_name.get(eid) or loc_name.get(eid) or item_name.get(eid)

        out = []
        for p in view.known_facts:
            # 主体必须能解析到一个活着的、非 sealed 的实体;否则丢弃这条已知事实。
            # 这堵住了对已移除角色/地点的悬挂信念把**原始内部 id**(char_xxxx)
            # 泄进玩家可见的 knows[] —— 既不暴露 id,也不显示"无名残影"。
            subj = ent(p.subject)
            if subj is None:
                continue
            if p.predicate == "holds" and p.object not in item_name:
                continue  # 持有物已不在世(被移除/orphaned)→ 不展示
            key = p.key()
            salience = salience_by_key.get(key, 1.0)  # 查不到 → 可感知事实
            status = status_by_key.get(key, "known")
            level = max(1, round(salience * 5))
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
            # 「想」走内省专线:不推进回合、不被见证、不落盘、不计指标。
            if raw == "think" or raw.startswith("think "):
                focus = raw[len("think"):].strip()
                text = self._engine.reflect(focus or None)
                return {"type": "reflect", "text": text, "state": self._state_unlocked()}

            # 每回合前把当前导演律注入引擎,随 NPC 生成进入提示词(说/做都生效)。
            self._engine.world_directives = [r["text"] for r in self._house_rules]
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

    # ---- 导演律:自定义世界指令(可增删)----------------------------------

    def add_rule(self, text: str, kind: str = "导演") -> dict:
        """新增一条自定义导演律。空文本忽略。返回刷新后的世界。"""
        text = (text or "").strip()
        with self._lock:
            if text:
                self._house_rules.append({
                    "id": new_id("rule"),
                    "kind": (kind or "导演").strip()[:6] or "导演",
                    "text": text[:120],
                })
            return self._state_unlocked()

    def remove_rule(self, rule_id: str) -> dict:
        """删除一条自定义导演律(内置硬规则删不掉:它们不在 _house_rules 里)。"""
        with self._lock:
            self._house_rules = [r for r in self._house_rules if r["id"] != rule_id]
            return self._state_unlocked()

    # ---- 角色 / 场景:沙盒编辑(导演单写者落盘,不推进回合)----------------

    def _author_commit(self, events: list[Event]) -> None:
        """作者级写入:经导演事务串行落盘 + 知识传播,但**不推进时钟、不计指标**。"""
        eng = self._engine
        txn = eng.director.begin_turn(eng.clock.turn)
        txn.stage(events)
        committed = eng.director.commit(txn)
        eng.epi.propagate(committed)

    def add_character(self, name: str, summary: str = "", *, traits=None,
                      speech_style: str = "", location_id: str | None = None) -> dict:
        """新增一名 NPC。name 必填;未指定地点则落在玩家当前所在地。"""
        name = (name or "").strip()
        with self._lock:
            if not name:
                return {"type": "notice", "text": "角色得有个名字。", "state": self._state_unlocked()}
            snap = self._engine.canon.snapshot()
            loc = location_id if location_id in snap.locations else None
            if loc is None:
                me = snap.characters.get(PLAYER)
                loc = me.location_id if me is not None else None
            persona = Persona(
                summary=(summary or f"{name}").strip(),
                traits=[t.strip() for t in (traits or []) if t and t.strip()],
                speech_style=(speech_style or "").strip(),
            )
            ch = Character(id=new_id("char"), name=name, persona=persona, location_id=loc)
            self._author_commit([Event(turn=self._engine.clock.turn,
                                       kind=EventKind.SPAWN_CHARACTER, payload=ch.model_dump())])
            out = {"type": "spawned", "id": ch.id, "state": self._state_unlocked()}
            return out

    def remove_character(self, char_id: str) -> dict:
        """彻底移出一名角色(玩家角色 POV 不可删)。

        fail-closed / 不泄密:**sealed 角色一律视作"查无此人"** —— 回包与一个根本
        不存在的 id 逐字相同(同 notice、同文案、不落盘、hidden_count 不变),
        绝不让"删得掉 vs 删不掉"成为暗桩存在性的判别器(评审 critical)。
        """
        with self._lock:
            if char_id == PLAYER:
                return {"type": "notice", "text": "玩家角色(此身即你)不可删除。",
                        "state": self._state_unlocked()}
            snap = self._engine.canon.snapshot()
            ch = snap.characters.get(char_id)
            if ch is None or ch.sealed:  # sealed 不可寻址 → 与"不存在"无从区分
                return {"type": "notice", "text": "查无此人。", "state": self._state_unlocked()}
            self._author_commit([Event(turn=self._engine.clock.turn,
                                       kind=EventKind.DESPAWN_CHARACTER, payload={"target": char_id})])
            self._retract_beliefs_about(char_id)
            return {"type": "removed", "id": char_id, "state": self._state_unlocked()}

    def _retract_beliefs_about(self, entity_id: str) -> None:
        """角色移除后,盖章撤销一切以它为主体 / 由它持有 / 关于它的活跃信念,
        免得留下悬挂信念(§5.2 tombstone,不删除只盖章)。"""
        eng = self._engine
        turn = eng.clock.turn
        for k in list(eng.epi.active_knowledge()):
            p = k.proposition
            if k.holder_id == entity_id or p.subject == entity_id or p.object == entity_id:
                eng.epi.forget(k.id, turn, reason=f"despawned:{entity_id}")

    def add_location(self, name: str, connect_to: str | None = None) -> dict:
        """新增一处场景;可与一处已存在的相邻地点互连(默认连到玩家当前所在地)。"""
        name = (name or "").strip()
        with self._lock:
            if not name:
                return {"type": "notice", "text": "场景得有个名字。", "state": self._state_unlocked()}
            snap = self._engine.canon.snapshot()
            link = connect_to if connect_to in snap.locations else None
            if link is None:
                me = snap.characters.get(PLAYER)
                link = me.location_id if (me is not None and me.location_id in snap.locations) else None
            loc = Location(id=new_id("loc"), name=name,
                           connections=[link] if link else [])
            events = [Event(turn=self._engine.clock.turn,
                            kind=EventKind.SPAWN_LOCATION, payload=loc.model_dump())]
            # 互连:在对侧地点也登记一条反向连边(用一条 spawn 覆盖更新邻居)。
            if link:
                neighbor = snap.locations[link]
                if loc.id not in neighbor.connections:
                    neighbor.connections = list(neighbor.connections) + [loc.id]
                    events.append(Event(turn=self._engine.clock.turn,
                                        kind=EventKind.SPAWN_LOCATION, payload=neighbor.model_dump()))
            self._author_commit(events)
            return {"type": "spawned", "id": loc.id, "state": self._state_unlocked()}

    def remove_location(self, loc_id: str) -> dict:
        """移除一处场景。玩家当前所在地不可删;有角色驻留的场景需先清空(防"无处可去")。"""
        with self._lock:
            snap = self._engine.canon.snapshot()
            me = snap.characters.get(PLAYER)
            if me is not None and me.location_id == loc_id:
                return {"type": "notice", "text": "你正身处此地,不能拆掉脚下的场景。",
                        "state": self._state_unlocked()}
            if loc_id not in snap.locations:
                return {"type": "notice", "text": "查无此地。", "state": self._state_unlocked()}
            residents = [c.name for c in snap.characters.values()
                         if c.location_id == loc_id and not c.sealed]
            if residents:
                return {"type": "notice",
                        "text": "此地还有人(" + "、".join(residents) + "),先把他们移走或删除。",
                        "state": self._state_unlocked()}
            # sealed 暗桩可能仍驻此地:不能据此弹"还有人"(那会泄露其存在),
            # 也不能让 DESPAWN 把它的 location 置空(否则将来 reveal 无处可现)。
            # 静默把它们迁到一处尚存的邻接地(无则任一存留地),保住"必有去处"不变量。
            loc = snap.locations[loc_id]
            survivors = [lid for lid in snap.locations if lid != loc_id]
            target = next((c for c in loc.connections if c in survivors), None) \
                or (survivors[0] if survivors else None)
            events: list[Event] = []
            if target is not None:
                for c in snap.characters.values():
                    if c.location_id == loc_id and c.sealed:
                        events.append(Event(turn=self._engine.clock.turn, kind=EventKind.MOVE,
                                            actor_id=c.id, payload={"to": target}))
            events.append(Event(turn=self._engine.clock.turn,
                                kind=EventKind.DESPAWN_LOCATION, payload={"target": loc_id}))
            self._author_commit(events)
            return {"type": "removed", "id": loc_id, "state": self._state_unlocked()}

    # ---- 重开 --------------------------------------------------------------

    def reset(self) -> dict:
        """重开一局(丢弃当前内存世界,重新装配;本局指标 + 自定义导演律清零)。"""
        with self._lock:
            self._engine = self._make()
            self._house_rules = []
            self._init_session_metrics()
            return self._state_unlocked()
