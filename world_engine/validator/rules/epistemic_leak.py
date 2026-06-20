"""★ 最重要的硬规则:认知边界(开发文档 §7.3)。

把"这段话泄密了吗"降维成"命题 ∈ 该角色的认知边界吗"的集合成员判定。
"""
from __future__ import annotations

from world_engine.schemas.generation import Claim, ClaimType, Violation

_EPISTEMIC_TYPES = (ClaimType.KNOWS, ClaimType.DIALOGUE)


class EpistemicLeakRule:
    name = "epistemic_leak"
    severity = "hard"

    def check(self, claims: list[Claim], canon, epi) -> list[Violation]:
        out: list[Violation] = []
        for c in claims:
            if c.type in _EPISTEMIC_TYPES and c.by:
                if not epi.knows(c.by, c.proposition):  # 集合成员判定
                    out.append(
                        Violation(
                            rule=self.name,
                            severity="hard",
                            reason=f"{c.by} 表现得知道其认知边界外的命题",
                            proposition=c.proposition,
                        )
                    )
        return out
