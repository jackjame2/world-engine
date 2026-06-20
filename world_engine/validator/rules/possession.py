"""硬规则:持有一致 —— 不能给出自己没有的东西(开发文档 §7.3)。"""
from __future__ import annotations

from world_engine.schemas.common import TruthValue
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, ClaimType, Violation


class PossessionRule:
    name = "possession"
    severity = "hard"

    def check(self, claims: list[Claim], canon, epi) -> list[Violation]:
        out: list[Violation] = []
        for c in claims:
            if c.type != ClaimType.STATE_CHANGE or c.proposition.predicate != "holds" or not c.by:
                continue
            item = c.proposition.object
            # 权威以 Canon 为准:给出者必须确实持有该物品
            if canon.query(Proposition.make(c.by, "holds", item)) != TruthValue.TRUE:
                out.append(Violation(rule=self.name, severity="hard",
                                     reason=f"{c.by} 试图给出自己并未持有的 {item}",
                                     proposition=c.proposition))
        return out
