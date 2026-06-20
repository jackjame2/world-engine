"""视角投影 ★ —— 见开发文档 §4.2 / §4.3。

`build_world_view(canon, epi, view_for, ...)`:从某角色视角过滤出"它眼中的世界"。
玩家与 NPC 共用同一函数(view_for=玩家 → 出画面;view_for=NPC → 进提示词)。

防泄密两条:
1. 构造层:visible_others 只含同地点、**非 sealed** 的他人;known_facts 只含该角色
   可感知/已获得且**非 sealed** 的命题。sealed 实体永不出现。
2. (核对层在 validator,见 §7。)
"""
from __future__ import annotations

from world_engine.schemas.facts import Proposition
from world_engine.schemas.view import WorldView


def _subject_is_sealed(snap, subject: str) -> bool:
    ch = snap.characters.get(subject)
    if ch is not None and ch.sealed:
        return True
    it = snap.items.get(subject)
    if it is not None and it.sealed:
        return True
    return False


def proposition_touches_sealed(snap, prop) -> bool:
    """命题是否触及任何 sealed 实体 —— 投影与 knows() 共用的统一 sealed 策略。

    既查主体,也查 `holds` 谓词的**被持有物**(sealed 物品藏在某人 inventory 里,
    其 (持有者, holds, 物品) 命题的主体是非 sealed 的持有者,必须额外查 object)。
    """
    if _subject_is_sealed(snap, prop.subject):
        return True
    if prop.predicate == "holds" and isinstance(prop.object, str):
        it = snap.items.get(prop.object)
        if it is not None and it.sealed:
            return True
    return False


def build_world_view(canon, epi, view_for: str, perceivable_now=None) -> WorldView:
    snap = canon.snapshot()
    viewer = snap.characters.get(view_for)
    if viewer is None:
        raise KeyError(f"无法为未知角色投影视角: {view_for}")

    here = viewer.location_id
    here_loc = snap.locations.get(here) if here is not None else None
    location_name = here_loc.name if here_loc is not None else None
    visible_others = [
        c
        for cid, c in snap.characters.items()
        if cid != view_for and not c.sealed and c.location_id == here
    ]

    facts: list[Proposition] = []
    # 自身:位置 / 生死 / 持有
    if here is not None:
        facts.append(Proposition.make(view_for, "location", here))
    facts.append(Proposition.make(view_for, "status", viewer.life.value))
    for item_id in viewer.inventory:
        facts.append(Proposition.make(view_for, "holds", item_id))
    # 同场他人:可见其位置与生死
    for c in visible_others:
        if c.location_id is not None:
            facts.append(Proposition.make(c.id, "location", c.location_id))
        facts.append(Proposition.make(c.id, "status", c.life.value))
    # 显式获得的知识(传播 / 告知)
    facts.extend(epi.known_propositions(view_for))

    # 去重 + 丢弃 sealed 主体
    seen = set()
    filtered: list[Proposition] = []
    for p in facts:
        if proposition_touches_sealed(snap, p):
            continue
        k = p.key()
        if k in seen:
            continue
        seen.add(k)
        filtered.append(p)

    events = [
        e
        for e in (perceivable_now or [])
        if not e.sealed and (e.location_id is None or e.location_id == here)
    ]

    return WorldView(
        viewer_id=view_for,
        visible_self=viewer,
        location_name=location_name,
        visible_others=visible_others,
        known_facts=filtered,
        perceivable_now=events,
    )
