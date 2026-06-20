"""GroundedSoftChecker —— 软核对:受限 LLM + grounding + 交叉裁判。见开发文档 §7.2 / §7.4。

软核对处理硬规则**够不着的语义残余**:性格/语气是否走样、是否言之有物。
它概率性、有界,且必须被狠狠约束——本类把 §7.4 的三条约束逐条落地:

  1. 问题**窄而具体**:只问"这段话与该角色性格档案一致吗",不开放问"对不对"。
  2. **grounded**:每次提问都附上判断所依据的 Canon 事实 + 性格档案,LLM 不许凭空。
  3. **fail-closed + 交叉裁判**:面板里 N 个**独立**裁判都说"通过"才放行;
     任一说否、或裁判之间不一致、或调用出错 → 一律判违例(拿不准就拒绝)。

另设一道**确定性前置**:空话/言之无物先被廉价拦下,不浪费 LLM 调用(§13 性能)。

为什么交叉裁判能缓解"谁来核对核对者"(§7.4):单个 LLM 会自说自话地确认自己对;
要求多个独立裁判**一致**,把"自我确认"的概率压低,且任何分歧都倒向拒绝。
"""
from __future__ import annotations

from world_engine.llm.base import LLMProvider
from world_engine.schemas.entities import Persona
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import ProposedNarration, Violation
from world_engine.validator.base import Severity

_PERSONA_QUESTION = "下面这段角色言行,是否与该角色的性格档案一致?只回答 是 / 否。"


class GroundedSoftChecker:
    """带 grounding 的交叉裁判软核对器。

    参数
      judges        : 一组**独立**的 `LLMProvider`(强烈建议 ≥2,以构成交叉裁判)。
      require_unanimous: True=全票通过才放行(默认);False=多数通过即可(更宽松,慎用)。
      min_substance_chars: 叙事正文去空白后的最小长度,低于此判"言之无物"(默认 1=仅拦空)。
    """

    def __init__(
        self,
        judges: list[LLMProvider],
        *,
        require_unanimous: bool = True,
        min_substance_chars: int = 1,
    ) -> None:
        if not judges:
            raise ValueError("软核对至少需要一个裁判;交叉裁判建议 ≥2 个独立裁判。")
        self.judges = judges
        self.require_unanimous = require_unanimous
        self.min_substance_chars = min_substance_chars

    @property
    def panel_size(self) -> int:
        return len(self.judges)

    def check(
        self,
        narration: ProposedNarration,
        persona: Persona | None,
        known_facts: list[Proposition] | None = None,
    ) -> list[Violation]:
        """对一段叙事做软核对,返回软违例列表(空=通过)。"""
        out: list[Violation] = []
        text = (narration.text or "").strip()

        # —— 确定性前置:言之有物 ——
        if len(text) < self.min_substance_chars:
            out.append(
                Violation(
                    rule="soft_substance",
                    severity=Severity.SOFT,
                    reason="叙事言之无物(空文本或过短)",
                    proposition=None,
                )
            )
            return out  # 空话无须再问 LLM

        # —— 受限 LLM:性格/语气一致性(grounded + 交叉裁判)——
        if persona is not None:
            grounding = self._build_grounding(text, persona, known_facts)
            if not self._panel_approves(_PERSONA_QUESTION, grounding):
                out.append(
                    Violation(
                        rule="soft_persona",
                        severity=Severity.SOFT,
                        reason=(
                            f"言行与性格档案不一致(交叉裁判未达共识;"
                            f"面板 {self.panel_size} 人,要求{'全票' if self.require_unanimous else '多数'})"
                        ),
                        proposition=None,
                    )
                )
        return out

    # ---- 内部 --------------------------------------------------------------

    def _build_grounding(
        self,
        text: str,
        persona: Persona,
        known_facts: list[Proposition] | None,
    ) -> list[dict]:
        grounding: list[dict] = [
            {
                "kind": "persona",
                "summary": persona.summary,
                "traits": list(persona.traits),
                "speech_style": persona.speech_style,
                "values": list(persona.values),
            },
            {"kind": "text", "value": text},
        ]
        for f in known_facts or []:
            grounding.append(
                {
                    "kind": "canon_fact",
                    "subject": f.subject,
                    "predicate": f.predicate,
                    "object": f.object,
                }
            )
        return grounding

    def _panel_approves(self, question: str, grounding: list[dict]) -> bool:
        """交叉裁判表决。fail-closed:出错或返回非 bool,一律记一张反对票。"""
        approvals = 0
        for judge in self.judges:
            try:
                raw = judge.judge(question, grounding)
            except Exception:
                raw = None  # 调用出错 → 拿不准 → 反对(fail-closed)
            # 契约是 -> bool,但软核对正是唯一驱动真实(不确定)LLM 的地方;真实
            # 封装漏解析、返回原始串/None 是典型失效模式。**非 bool 一律视作反对**:
            # 否则 bool("否")==bool("no")==True 会把"否"误判成赞成,fail-OPEN,
            # 与本模块承诺的"拿不准就拒绝"(§1.3)正相反。
            vote = raw if isinstance(raw, bool) else False
            if vote:
                approvals += 1

        if self.require_unanimous:
            return approvals == self.panel_size
        return approvals * 2 > self.panel_size  # 严格多数
