"""叙事生成 —— 见开发文档 §9 / §8.3 第④步。

NPC 的上下文 = `project(view_for=NPC)`(投影结果)。它根本看不到认知边界外的东西,
自然写不出来 —— 这是防泄密的第一道防线(构造层,§4.4)。
"""
from __future__ import annotations

from world_engine.schemas.entities import Character
from world_engine.schemas.generation import ProposedNarration
from world_engine.schemas.view import WorldView


def build_npc_prompt(
    actor: Character,
    view: WorldView,
    player_speech: str | None,
    player_action: str | None = None,
    world_directives: list[str] | None = None,
) -> str:
    """仅用投影视图 + 角色性格组装提示词,绝不引入 Canon 全量。

    `player_speech` / `player_action` 分别对应玩家的「说」与「做」——
    NPC 对"被搭话"与"目睹一桩动作"会给出不同口吻的反应,使两种模式表现不同。
    `world_directives`(导演律)只塑造氛围/口径,绝不解除"不得编造不可知之事"的底线。
    """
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
    if world_directives:
        lines.append("【导演设定 · 此刻世界的氛围/口径(遵循,但不得据此编造你感知不到的事实)】")
        for d in world_directives:
            if d and d.strip():
                lines.append(f"· {d.strip()}")
        lines.append("")
    lines.append("【你此刻能感知到的世界(仅限于此,不要编造你不可能知道的事)】")
    lines.append(view.render())
    lines.append(f"在场的其他人:{others}")
    lines.append("")
    if player_action:
        lines.append(f"你当面看见对方做了这样一件事:「{player_action}」。")
        lines.append("请针对这桩**动作**作出反应(可以是回话,也可以是你自己的举动)。")
    elif player_speech:
        lines.append(f"对方对你说:「{player_speech}」")
    else:
        lines.append("此刻没有人对你说话,也没人有动作;你可自然地做点什么或开口。")
    lines.append("")
    lines.append(
        "请以该角色的口吻,用一两句中文自然地回应或反应。"
        "只说这个角色在当前认知范围内可能说的话,绝不透露你看不到的信息。"
        "直接给出台词/动作,不要加旁白解释。"
    )
    return "\n".join(lines)


def produce(
    actor: Character,
    view: WorldView,
    player_speech: str | None,
    provider,
    player_action: str | None = None,
    world_directives: list[str] | None = None,
) -> ProposedNarration:
    """产出 NPC 的叙事/台词。M1 不产出结构化状态变更(intent 留空)。"""
    text = provider.narrate(
        build_npc_prompt(actor, view, player_speech, player_action, world_directives)
    )
    return ProposedNarration(actor_id=actor.id, text=text.strip(), intent=[])


def build_reflect_prompt(player: Character, view: WorldView, focus: str | None) -> str:
    """玩家「想」的内省提示词:只喂玩家自己的视角投影,天然不泄密。"""
    p = player.persona
    lines = [
        f"你是「{player.name}」,以第一人称写一段简短的内心独白(一两句中文)。",
    ]
    if p.summary:
        lines.append(f"你的性情:{p.summary}")
    lines.append("")
    lines.append("【你此刻所见所知(仅限于此,不要臆想你不可能知道的事)】")
    lines.append(view.render())
    lines.append("")
    if focus and focus.strip():
        lines.append(f"此刻你正想着:「{focus.strip()}」。顺着这个念头往下想。")
    else:
        lines.append("没有特定的事,只是任思绪流淌。")
    lines.append("")
    lines.append("只写内心活动本身,不要写出声的话、不要旁白解释、不要引号。")
    return "\n".join(lines)


def reflect_inner(player: Character, view: WorldView, focus: str | None, provider) -> str:
    """产出玩家的一段内心独白(私念)。不落盘、不传播 —— 调用方负责。"""
    return provider.narrate(build_reflect_prompt(player, view, focus))
