"""★ 最重要的硬规则:认知边界(开发文档 §7.3 / §4.4)。

把"这段话泄密了吗"降维成"说话者会不会主张这条命题吗"(`epi.believes`):
- 真心知道 → 可说;
- 真心错信(false_belief) → 也可说(被骗的人会照错的说,这是戏剧张力,§4.1);
- 根本没接触过 → 泄密,打回。

M2 起判定从 `knows`(对象无关的"够得着")升级为 `believes`(对象精确、含
false_belief):既能放行"真心错信",又能挡住"说对了内容却根本不该知道"的越界。
覆盖**对话**(DIALOGUE)与**表现得知道**(KNOWS)两类声明。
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
                if not epi.believes(c.by, c.proposition):  # 对象精确 + false_belief
                    out.append(
                        Violation(
                            rule=self.name,
                            severity="hard",
                            reason=f"{c.by} 表现得知道其认知边界外的命题",
                            proposition=c.proposition,
                        )
                    )
        return out
