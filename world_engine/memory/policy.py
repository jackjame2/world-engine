"""记忆策略:salience 的初始打分、衰减、阈值与回溯重评幅度 —— 见开发文档 §5.1 / §5.3。

把"可调旋钮"集中于此,**确定性、可单测、无 LLM**。开发文档把遗忘阈值与宽限窗口
也放进了 `config.Settings`;`MemoryPolicy.from_settings` 提供桥接,避免两处真相打架。
"""
from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

from world_engine.schemas.events import EventKind

# 不同事件留下的记忆,初始重要性天然不同:生死刻骨,挪步过耳(开发文档 §5.1)。
_INITIAL_SALIENCE_BY_KIND: dict[str, float] = {
    EventKind.KILL.value: 0.95,
    EventKind.GIVE.value: 0.55,
    EventKind.PERCEIVE.value: 0.45,
    EventKind.SPEAK.value: 0.40,
    EventKind.MOVE.value: 0.30,
    EventKind.SPAWN_CHARACTER.value: 0.50,
    EventKind.SPAWN_ITEM.value: 0.35,
    EventKind.SPAWN_LOCATION.value: 0.25,
}


def clamp01(x: float) -> float:
    """夹到 [0, 1]。salience 是个概率味的重要性,越界无意义。"""
    return 0.0 if x < 0.0 else 1.0 if x > 1.0 else x


class MemoryPolicy(BaseModel):
    """记忆与遗忘的全部可调参数(确定性)。注入到 `MemoryConsolidator`。"""

    # —— 初始打分:事件基线 × retention 调制(retention 越高,入账越"刻骨") ——
    base_salience_default: float = Field(default=0.40, ge=0.0, le=1.0)  # 未知事件类型的兜底基线
    retention_floor: float = Field(default=0.6, ge=0.0)  # retention=0 时的调制系数
    retention_span: float = Field(default=0.8, ge=0.0)  # retention 每 +1 增加的调制系数

    # —— 延迟遗忘:候选阈值与宽限窗口(默认对齐 config.Settings) ——
    forget_salience_threshold: float = Field(default=0.1, ge=0.0, le=1.0)  # 跌破此值才可能成为遗忘候选
    # 宽限窗口至少 1 回合 —— 守住 §5.3 铁律"绝不当场就忘"(候选与盖章不得同回合塌缩)
    forget_grace_turns: int = Field(default=5, ge=1)
    candidate_staleness_turns: int = Field(default=3, ge=0)  # 多久没被访问才算"陈旧"(配合阈值)
    # 候选要"重要性回升"到此值才算被救回(> 阈值,构成滞回,防止在阈值上下抖动)
    rescue_salience: float = Field(default=0.2, ge=0.0, le=1.0)

    # —— 回溯重评:被后续剧情触及时的回灌幅度(开发文档 §5.3) ——
    retro_bump: float = Field(default=0.3, ge=0.0)

    model_config = {"frozen": False}

    @model_validator(mode="after")
    def _check_hysteresis(self) -> "MemoryPolicy":
        # 救援线必须不低于入选阈值,否则 [rescue, threshold) 之间的候选会"无人问津也自动救回"
        if self.rescue_salience < self.forget_salience_threshold:
            raise ValueError(
                "rescue_salience 必须 >= forget_salience_threshold(救援线需高于入选阈值以构成滞回)"
            )
        return self

    @classmethod
    def from_settings(cls, settings, **overrides: float | int) -> "MemoryPolicy":
        """从 `config.Settings` 桥接已有的两个记忆旋钮,其余取默认(或被 overrides 覆盖)。"""
        base: dict[str, float | int] = {
            "forget_salience_threshold": settings.forget_salience_threshold,
            "forget_grace_turns": settings.forget_grace_turns,
        }
        base.update(overrides)
        return cls(**base)

    def initial_salience(self, event_kind: str, retention: float) -> float:
        """新知识的初始 salience = 事件基线 × retention 调制(开发文档 §5.1)。"""
        base = _INITIAL_SALIENCE_BY_KIND.get(event_kind, self.base_salience_default)
        factor = self.retention_floor + self.retention_span * clamp01(retention)
        return clamp01(base * factor)

    def decayed(self, salience: float, decay_rate: float) -> float:
        """每回合乘性衰减:`decay_rate` 越大忘得越快(龙套);夹在 [0,1]。"""
        return clamp01(salience * (1.0 - clamp01(decay_rate)))
