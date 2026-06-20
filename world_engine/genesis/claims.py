"""涌现事件 → 存在性声明 + debut 事件装配 —— 见 ADR 0012 / 开发文档 §4 / §7。

``GenesisRule`` 在**声明**层裁决涌现(而非读事件 payload),故此处把每个 SPAWN_* 事件
降维成一组可核对的 SPAWN 声明:
  - (id, "exists", 种类)         —— 该实体声称降生;
  - (id, "at_location", 地点)    —— 角色 / 物品的落点引用;
  - (id, "connects", 地点)       —— 新地点的邻接引用;
  - (id, "held_by", 角色)        —— 新物品的持有者引用;
  - (id, "born_life", 状态)      —— 降生时的生死(须 alive);
  - (id, "sealed", True)         —— sealed 标志(若有)。
引用类声明的对象,``GenesisRule`` 要求"已存在或同批共生";``born_life`` 要求 alive。
如此规则无须触碰事件 payload,纯靠"声明 × Canon"的集合运算即可 fail-closed 收口。

``character_debut_events`` 负责把一个新角色铸成 debut 事件:公开涌现配一条 PERCEIVE 知识桥,
使见证者经既有 witness→knowledge 机制合法 ``knows`` 新角色;sealed 涌现则 witnesses=[] 不发桥。
"""
from __future__ import annotations

from world_engine.schemas.entities import Character
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, ClaimType

_KIND_OBJECT = {
    EventKind.SPAWN_CHARACTER.value: "character",
    EventKind.SPAWN_LOCATION.value: "location",
    EventKind.SPAWN_ITEM.value: "item",
}


def character_debut_events(req, ch: Character) -> list[Event]:
    """把一个新角色铸成 debut 事件:SPAWN_CHARACTER(+ 公开涌现时一条 PERCEIVE 知识桥)。

    - sealed 涌现:承载事件 ``sealed=True`` 且 ``witnesses=[]``(绝不公开见证),不发 PERCEIVE。
    - 公开涌现:SPAWN_CHARACTER 带见证者 + 一条 PERCEIVE,使见证者经既有 witness→knowledge
      机制合法 ``knows`` 新角色的位置(远处角色无此事件,故不泄露)。
    """
    sealed = bool(req.sealed)
    spawn = Event(
        turn=req.turn,
        kind=EventKind.SPAWN_CHARACTER,
        actor_id=ch.id,
        location_id=req.anchor_location_id,
        payload=ch.model_dump(),
        witnesses=([] if sealed else list(req.witnesses)),
        sealed=sealed,
    )
    events = [spawn]
    if not sealed and req.anchor_location_id is not None:
        events.append(
            Event(
                turn=req.turn,
                kind=EventKind.PERCEIVE,
                actor_id=ch.id,
                location_id=req.anchor_location_id,
                payload={
                    "perceived": ch.id,
                    "predicate": "location",
                    "object": req.anchor_location_id,
                },
                witnesses=list(req.witnesses),
            )
        )
    return events


def claims_from_spawn(events: list[Event], introducer_id: str | None = None) -> list[Claim]:
    """从一批 SPAWN_* 事件确定性导出 ``GenesisRule`` 所需的存在性 / 引用 / 降生声明。"""
    claims: list[Claim] = []
    for e in events:
        if e.kind not in _KIND_OBJECT:
            continue
        p = e.payload
        eid = p.get("id")
        if not eid:
            continue
        claims.append(_spawn_claim(eid, "exists", _KIND_OBJECT[e.kind]))
        if e.kind == EventKind.SPAWN_CHARACTER:
            if p.get("location_id"):
                claims.append(_spawn_claim(eid, "at_location", p["location_id"]))
            life = p.get("life", "alive")
            claims.append(_spawn_claim(eid, "born_life", getattr(life, "value", life)))
            if p.get("sealed"):
                claims.append(_spawn_claim(eid, "sealed", True))
            if introducer_id:
                claims.append(
                    Claim(
                        type=ClaimType.SPAWN_INTRODUCED,
                        by=introducer_id,
                        proposition=Proposition.make(introducer_id, "introduces", eid),
                    )
                )
        elif e.kind == EventKind.SPAWN_LOCATION:
            for conn in p.get("connections") or []:
                claims.append(_spawn_claim(eid, "connects", conn))
        elif e.kind == EventKind.SPAWN_ITEM:
            if p.get("holder_id"):
                claims.append(_spawn_claim(eid, "held_by", p["holder_id"]))
            if p.get("location_id"):
                claims.append(_spawn_claim(eid, "at_location", p["location_id"]))
    return claims


def _spawn_claim(subject: str, predicate: str, obj) -> Claim:
    return Claim(type=ClaimType.SPAWN, by=None, proposition=Proposition.make(subject, predicate, obj))
