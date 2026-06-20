"""硬规则:位置一致(开发文档 §7.3)。

移动声明 (actor, location, target) 的目标地点必须存在,且与当前地点相邻(或就是当前地点)。
"""
from __future__ import annotations

from world_engine.schemas.generation import Claim, ClaimType, Violation


class LocationRule:
    name = "location"
    severity = "hard"

    def check(self, claims: list[Claim], canon, epi) -> list[Violation]:
        out: list[Violation] = []
        snap = canon.snapshot()
        for c in claims:
            if c.type != ClaimType.STATE_CHANGE or c.proposition.predicate != "location" or not c.by:
                continue
            target = c.proposition.object
            if target not in snap.locations:
                out.append(Violation(rule=self.name, severity="hard",
                                     reason=f"目标地点 {target} 不存在", proposition=c.proposition))
                continue
            actor = snap.characters.get(c.by)
            if actor is None or actor.location_id is None:
                continue  # 当前位置未知,无从判定相邻性(放行,留待其它规则)
            here = snap.locations.get(actor.location_id)
            if here is None:
                # 当前位置 id 悬空 → 无法核对相邻性 → fail-closed 拒绝(不静默放行)
                out.append(Violation(rule=self.name, severity="hard",
                                     reason=f"{c.by} 的当前位置 {actor.location_id} 无法解析,无法核对相邻性",
                                     proposition=c.proposition))
                continue
            if target != actor.location_id and target not in here.connections:
                out.append(Violation(rule=self.name, severity="hard",
                                     reason=f"{c.by} 无法从 {actor.location_id} 直接到达 {target}(不相邻)",
                                     proposition=c.proposition))
        return out
