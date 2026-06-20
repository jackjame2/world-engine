"""DeterministicJudge —— 确定性、离线、可复现的软核对裁判。见开发文档 §9.1 / §7.4。

为什么需要它?软核对要"交叉裁判"(多个独立裁判一致才放行),但真实 LLM 不确定、
要联网、烧钱,做不了**可复现的回归基线**(M6)。本类是一个**真实可用**的 Provider
(不是测试桩):它实现 `LLMProvider` 协议,但用确定性规则回答软核对的窄问题,
从而在 CI / 红队回归里给出稳定、可单测的裁决。

它只读 `GroundedSoftChecker` 喂进来的 grounding(`persona` 与 `text` 条目),据此判断
"言行是否与性格档案一致"。两个配置不同的实例即可构成**独立**的交叉裁判面板:
  - 内容档:`forbidden` 命中即判不一致;
  - 风格档:`taciturn_traits` 命中且正文超长即判不一致。
"""
from __future__ import annotations


class DeterministicJudge:
    """实现 `llm.base.LLMProvider` 协议的确定性裁判。

    参数
      forbidden          : 出现即判"不一致(False)"的子串(内容红线)。
      taciturn_traits    : 这些性格特质意味着"寡言";若命中且正文超长则判不一致。
      taciturn_max_chars : 寡言角色正文长度上限(去空白后)。
      default            : 未触发任何否决规则时的默认裁决(True=一致/放行)。
    """

    def __init__(
        self,
        *,
        forbidden: list[str] | None = None,
        taciturn_traits: list[str] | None = None,
        taciturn_max_chars: int = 60,
        default: bool = True,
    ) -> None:
        self.forbidden = list(forbidden or [])
        self.taciturn_traits = set(taciturn_traits or [])
        self.taciturn_max_chars = taciturn_max_chars
        self.default = default

    # ---- LLMProvider 协议 --------------------------------------------------

    def narrate(self, prompt: str) -> str:  # pragma: no cover - 裁判不产出叙事
        return "(确定性裁判不产出叙事)"

    def extract(self, text: str, schema: dict) -> list[dict]:  # pragma: no cover
        return []

    def judge(self, question: str, grounding: list[dict]) -> bool:
        text, traits = self._read_grounding(grounding)

        # 内容红线:命中任一 forbidden 子串 → 不一致
        for marker in self.forbidden:
            if marker and marker in text:
                return False

        # 风格档:寡言性格却长篇大论 → 不一致
        if self.taciturn_traits and (self.taciturn_traits & set(traits)):
            if len(text.strip()) > self.taciturn_max_chars:
                return False

        return self.default

    # ---- 内部 --------------------------------------------------------------

    @staticmethod
    def _read_grounding(grounding: list[dict]) -> tuple[str, list[str]]:
        text = ""
        traits: list[str] = []
        for g in grounding:
            kind = g.get("kind")
            if kind == "text":
                text = str(g.get("value", ""))
            elif kind == "persona":
                traits = list(g.get("traits", []))
        return text, traits
