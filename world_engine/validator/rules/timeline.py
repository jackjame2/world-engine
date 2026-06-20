"""TimelineRule —— 时序一致(硬规则)。见开发文档 §3.4「时序一致」。

把"时序对不对"里**能确定性裁决**的部分硬化下来。本规则只认一类显式的
时间断言谓词,从而完全可计算、可单测、无须任何"感觉":

  Claim(proposition=Proposition(subject=<实体>, predicate="happens_at_turn",
        object=<int 回合>))          # 同义:"at_turn" / "event_turn"

裁决(均以 Canon 当前回合 `canon.snapshot().turn` 为基准):
  - object 非整数 → 跳过(交由抽取/其他规则),不臆造违例;
  - object < 0     → 违例:非法的负数回合;
  - object > 当前回合 → 违例:引用了**尚未发生**的未来回合
    (生成层不得把世界写进未来 / 不得"剧透"还没到的时点)。

不做的事(避免假阳性、且属其他支柱):
  - 死后行动 → `LifeStatusRule`(M1,生死支柱);
  - 复活需事件、跨事件因果顺序 → 需账本级证据,留待后续以指标驱动逐步硬化(§7.4)。
"""
from __future__ import annotations

from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, Violation
from world_engine.validator.base import CanonView, HardRule, KnowsView

_TURN_PREDICATES = frozenset({"happens_at_turn", "at_turn", "event_turn", "acts_at_turn"})


class TimelineRule(HardRule):
    name = "timeline"

    def check(
        self,
        claims: list[Claim],
        canon: CanonView,
        epi: KnowsView | None = None,
    ) -> list[Violation]:
        out: list[Violation] = []

        # 只在确有时间断言时才取一次快照(避免无谓的深拷贝开销,§13 性能)。
        if not any(c.proposition.predicate in _TURN_PREDICATES for c in claims):
            return out
        world_turn = canon.snapshot().turn

        for c in claims:
            prop = c.proposition
            if prop.predicate not in _TURN_PREDICATES:
                continue
            turn = prop.object
            if not isinstance(turn, int) or isinstance(turn, bool):
                # bool 是 int 子类,显式排除;非整数回合不归本规则裁决
                continue
            if turn < 0:
                out.append(self.violation(f"非法的负数回合 {turn}(主体 {prop.subject})", prop))
            elif turn > world_turn:
                out.append(
                    self.violation(
                        f"引用了尚未发生的未来回合 {turn} > 当前 {world_turn}(主体 {prop.subject})",
                        prop,
                    )
                )
        return out
