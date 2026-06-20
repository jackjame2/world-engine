"""硬规则:认知边界对"状态变更"的覆盖(开发文档 §7.2「认知边界」+ §4)。

补齐 M2 DoD「认知规则覆盖对话与**状态变更**」中状态变更的一面:不能对感知不到的对象
动手 —— 杀一个不在场或根本不存在的人、改一个不在场者的状态,都应 fail-closed 挡下
(第二铁律 §1.3:拿不准默认拒绝)。这与 GIVE 已有的 PossessionRule fail-closed 同理。

判据是确定性的:作用于"他者"(subject ≠ 施动者)的生死/位置变更,其对象必须是
**存在且与施动者同地在场**的角色。作用于自身(如移动)不在此列。只读 Canon 快照,
不依赖具体认知实现,可与任何 epistemics 后端并存。
"""
from __future__ import annotations

from world_engine.schemas.generation import Claim, ClaimType, Violation

_TARGETING_PREDICATES = ("status", "location")


class EpistemicReachRule:
    name = "epistemic_reach"
    severity = "hard"

    def check(self, claims: list[Claim], canon, epi) -> list[Violation]:
        out: list[Violation] = []
        snap = canon.snapshot()
        for c in claims:
            if c.type != ClaimType.STATE_CHANGE or not c.by:
                continue
            p = c.proposition
            if p.subject == c.by or p.predicate not in _TARGETING_PREDICATES:
                continue  # 作用于自身(移动)/ 非"针对他者"的谓词:不在本规则管辖
            actor = snap.characters.get(c.by)
            actor_loc = actor.location_id if actor is not None else None
            target = snap.characters.get(p.subject)
            if target is None:
                out.append(
                    Violation(
                        rule=self.name,
                        severity="hard",
                        reason=f"{c.by} 无法作用于不存在/不可核实的对象 {p.subject}",
                        proposition=p,
                    )
                )
            elif actor_loc is None or target.location_id != actor_loc:
                out.append(
                    Violation(
                        rule=self.name,
                        severity="hard",
                        reason=f"{c.by} 无法作用于不在场(感知之外)的对象 {p.subject}",
                        proposition=p,
                    )
                )
        return out
