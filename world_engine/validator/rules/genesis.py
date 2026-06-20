"""硬规则:涌现一致(GenesisRule)—— 见 ADR 0012 / 开发文档 §1.3 / §7.3 / §13.6。

运行时自发生成的新实体(M7)与作者预置实体一样,必须与"已揭示历史"相容,否则
fail-closed 拒之。本规则只读 Canon 快照 + 涌现声明(``claims_from_spawn`` 产出),把
"涌现合不合法"降维成集合 / 成员运算:

  G1 不复活 / 不覆盖 :``exists`` 的主体不得已在 Canon(角色 / 地点 / 物品)中 —— 运行期活跃的
                       ``SimpleDirector`` 无写入格幂等兜底(``apply_event`` 会静默覆盖),故此闸是
                       防"撞 id 篡改既有实体"的唯一防线。
  G2/G3/G6 引用闭包  :``at_location`` / ``connects`` / ``held_by`` 的对象必须"已存在或同批
                       共生"(否则铸出孤悬地形 / 落点,后续 MOVE 会被 LocationRule 拒)。
  G4 降生即在世     :``born_life`` 必须为 alive —— 死亡须经后续见证 KILL,不得 born-dead。
  G5 sealed 不公开   :sealed 涌现实体不得在同批被公开"引荐"(``SPAWN_INTRODUCED``),否则
                       秘密实体经引荐泄露其存在(第三铁律)。

拿不准一律按"拒"(第三铁律 UNKNOWN≠FALSE):成员判定走 snapshot 字典,不用 ``canon.query``
(避免 ``exists`` 等非封闭谓词返回 UNKNOWN 被误当 FALSE 放行)。
"""
from __future__ import annotations

from world_engine.schemas.common import LifeStatus
from world_engine.schemas.generation import Claim, ClaimType, Violation
from world_engine.validator.base import HardRule

_REFERENCE_PREDICATES = frozenset({"at_location", "connects", "held_by"})


class GenesisRule(HardRule):
    name = "genesis"

    def check(self, claims: list[Claim], canon, epi=None) -> list[Violation]:
        spawn = [c for c in claims if c.type == ClaimType.SPAWN]
        if not spawn:
            return []  # 无涌现声明 —— 与既有回合零干涉
        snap = canon.snapshot()
        existing = set(snap.characters) | set(snap.locations) | set(snap.items)
        # 同批共生集 = 本批所有"声称降生"的主体(无须额外 batch 字段,从 exists 声明导出)。
        born = {c.proposition.subject for c in spawn if c.proposition.predicate == "exists"}
        sealed_ids = {
            c.proposition.subject
            for c in spawn
            if c.proposition.predicate == "sealed" and c.proposition.object
        }
        introduced = {
            c.proposition.object
            for c in claims
            if c.type == ClaimType.SPAWN_INTRODUCED
        }

        out: list[Violation] = []
        for c in spawn:
            p = c.proposition
            pred, subj = p.predicate, p.subject
            if pred == "exists":
                if subj in existing:
                    out.append(self.violation(
                        f"涌现实体 {subj} 与既有实体撞 id —— 禁止复活 / 覆盖既有事实", p))
            elif pred in _REFERENCE_PREDICATES:
                ref = p.object
                if not (isinstance(ref, str) and (ref in existing or ref in born)):
                    out.append(self.violation(
                        f"涌现实体 {subj} 引用了既不存在、也非同批共生的 {ref!r}", p))
            elif pred == "born_life":
                if p.object != LifeStatus.ALIVE.value:
                    out.append(self.violation(
                        f"涌现角色 {subj} 不得以非存活状态降生({p.object!r})", p))

        for sid in sealed_ids & introduced:
            out.append(self.violation(
                f"sealed 涌现实体 {sid} 不得被公开引荐 —— 会泄露隐藏实体的存在", None))
        return out
