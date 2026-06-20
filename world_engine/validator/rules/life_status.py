"""硬规则:死者不能行动/说话(开发文档 §7.3)。"""
from __future__ import annotations

from world_engine.schemas.common import TruthValue
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, ClaimType, Violation

_ACTING_TYPES = (ClaimType.STATE_CHANGE, ClaimType.DIALOGUE)


class LifeStatusRule:
    name = "life_status"
    severity = "hard"

    def check(self, claims: list[Claim], canon, epi) -> list[Violation]:
        out: list[Violation] = []
        for c in claims:
            if c.type in _ACTING_TYPES and c.by:
                if canon.query(Proposition.make(c.by, "status", "dead")) == TruthValue.TRUE:
                    out.append(
                        Violation(
                            rule=self.name,
                            severity="hard",
                            reason=f"死者 {c.by} 仍在行动/说话",
                            proposition=c.proposition,
                        )
                    )
        return out
