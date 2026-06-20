"""PossessionRule —— 持有一致(硬规则)。见开发文档 §3.4 / §7.3。

核心铁律:**不能给出自己没有的东西。**

声明（Claim）约定(M5 契约;M1 的 `extract_claims` 须按此产出转移/持有声明):

  1) 转移(给予):
       Claim(type=STATE_CHANGE, by=<给出者>, proposition=Proposition(
             subject=<给出者>, predicate="gives", object=<物品 id>))
     裁决:给出者此刻必须**确实持有**该物品。
       canon.query(Proposition(给出者, "holds", 物品)) 必须为 TRUE,
       否则违例。FALSE(明确没有)与 UNKNOWN(拿不准)**都判违例**——
       因为「给予」是一次**写世界**的动作,fail-closed:写之前必须被证明(§1.3)。

  2) 持有断言(叙事里声称某人持有某物,非状态变更):
       Claim(type=ASSERTION/DIALOGUE/..., proposition=Proposition(
             subject=<角色>, predicate="holds", object=<物品 id>))
     裁决:仅当 canon.query == FALSE(**可证伪**)才判违例;UNKNOWN 放行。
     理由:纯描述性断言不改变世界,门槛取「可证伪的矛盾」即可,避免对
     尚不可裁决的命题过度拦截(过拦会逼着生成层反复重写、拖垮手感,§13)。

两档门槛的差异是刻意的:**写动作严于纯断言**——这正是「fail-closed 针对的是
让矛盾落进 Canon 的入口」的精确落点。
"""
from __future__ import annotations

from world_engine.schemas.common import TruthValue
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, ClaimType, Violation
from world_engine.validator.base import CanonView, HardRule, KnowsView

# 声明里"给予/转移"使用的谓词(可扩展同义词)
_GIVE_PREDICATES = frozenset({"gives", "give", "transfer", "hand_over"})
# 声明里"持有"断言使用的谓词
_HOLD_PREDICATES = frozenset({"holds", "has", "carries"})


class PossessionRule(HardRule):
    name = "possession"

    def check(
        self,
        claims: list[Claim],
        canon: CanonView,
        epi: KnowsView | None = None,
    ) -> list[Violation]:
        out: list[Violation] = []
        for c in claims:
            prop = c.proposition
            pred = prop.predicate

            # —— 情形 1:给予/转移(写动作,严格)——
            if pred in _GIVE_PREDICATES:
                giver = prop.subject
                item = prop.object
                if not isinstance(item, str):
                    # 物品 id 必须是字符串;拿不准就拦(fail-closed)
                    out.append(
                        self.violation(
                            f"给予声明缺少有效的物品 id(给出者 {giver})",
                            prop,
                        )
                    )
                    continue
                tv = canon.query(Proposition.make(giver, "holds", item))
                if tv is not TruthValue.TRUE:
                    detail = "并不持有" if tv is TruthValue.FALSE else "是否持有无法确证"
                    out.append(
                        self.violation(
                            f"{giver} 试图给出物品 {item},但{detail}(holds={tv.value})",
                            Proposition.make(giver, "holds", item),
                        )
                    )
                continue

            # —— 情形 2:持有断言(纯描述,只拦可证伪的矛盾)——
            if pred in _HOLD_PREDICATES and c.type in (
                ClaimType.ASSERTION,
                ClaimType.DIALOGUE,
                ClaimType.STATE_CHANGE,
            ):
                holder = prop.subject
                item = prop.object
                if not isinstance(item, str):
                    continue
                tv = canon.query(Proposition.make(holder, "holds", item))
                if tv is TruthValue.FALSE:
                    out.append(
                        self.violation(
                            f"声称 {holder} 持有物品 {item},但 Canon 证伪(并不持有)",
                            Proposition.make(holder, "holds", item),
                        )
                    )
        return out
