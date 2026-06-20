"""叙事生成 —— 见开发文档 §9 / §8.3 第④步。

NPC 的上下文 = `project(view_for=NPC)`(投影结果)。它根本看不到认知边界外的东西,
自然写不出来 —— 这是防泄密的第一道防线(构造层,§4.4)。
"""
from __future__ import annotations

from world_engine.schemas.entities import Character
from world_engine.schemas.generation import ProposedNarration
from world_engine.schemas.view import WorldView


def build_npc_prompt(actor: Character, view: WorldView, player_speech: str | None) -> str:
    """仅用投影视图 + 角色性格组装提示词,绝不引入 Canon 全量。"""
    p = actor.persona
    others = "、".join(o.name for o in view.visible_others) or "无人"
    lines = [
        f"你在扮演角色「{actor.name}」。",
        f"性格:{p.summary}",
    ]
    if p.traits:
        lines.append(f"特质:{'、'.join(p.traits)}")
    if p.speech_style:
        lines.append(f"说话风格:{p.speech_style}")
    lines.append("")
    lines.append("【你此刻能感知到的世界(仅限于此,不要编造你不可能知道的事)】")
    lines.append(view.render())
    lines.append(f"在场的其他人:{others}")
    lines.append("")
    if player_speech:
        lines.append(f"对方对你说:「{player_speech}」")
    else:
        lines.append("此刻没有人对你说话。")
    lines.append("")
    lines.append(
        "请以该角色的口吻,用一两句中文自然地回应或反应。"
        "只说这个角色在当前认知范围内可能说的话,绝不透露你看不到的信息。"
        "直接给出台词/动作,不要加旁白解释。"
    )
    return "\n".join(lines)


def produce(actor: Character, view: WorldView, player_speech: str | None, provider) -> ProposedNarration:
    """产出 NPC 的叙事/台词。M1 不产出结构化状态变更(intent 留空)。"""
    text = provider.narrate(build_npc_prompt(actor, view, player_speech))
    return ProposedNarration(actor_id=actor.id, text=text.strip(), intent=[])
