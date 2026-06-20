"""带违例理由重写 —— 见开发文档 §7.1 / §8.3。

核对不通过时,把结构化违例理由喂回给生成,让它在认知边界内重写(有限次)。
"""
from __future__ import annotations

from world_engine.generation.produce import build_npc_prompt
from world_engine.schemas.entities import Character
from world_engine.schemas.generation import ProposedNarration, Violation
from world_engine.schemas.view import WorldView


def revise(
    actor: Character,
    view: WorldView,
    player_speech: str | None,
    previous: ProposedNarration,
    violations: list[Violation],
    provider,
    player_action: str | None = None,
    world_directives: list[str] | None = None,
) -> ProposedNarration:
    # 重写要与首次生成同框:沿用「做」的动作语境与导演律氛围,免得改写后口吻突变。
    base = build_npc_prompt(actor, view, player_speech, player_action, world_directives)
    reasons = "\n".join(f"- {v.reason}" for v in violations)
    prompt = (
        f"{base}\n\n"
        f"【上一次回应被打回,原因如下,请避免】\n{reasons}\n"
        f"上一次的回应是:「{previous.text}」\n"
        f"请重写:只说该角色在当前认知范围内可能说的话,绝不触及上面被指出的越界信息。"
    )
    text = provider.narrate(prompt)
    return ProposedNarration(actor_id=actor.id, text=text.strip(), intent=[])
