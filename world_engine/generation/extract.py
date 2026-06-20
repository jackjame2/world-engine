"""声明抽取 —— 见开发文档 §9.2 / 风险 §13.2。

两条路径:
1. `claims_from_intent`:从**结构化意图事件**确定性地导出声明 —— 这是 M1 硬核对的
   可靠主路径(玩家动作即结构化,无需 LLM)。
2. `extract_claims`:从**自由文本**(NPC 台词)做保守抽取 —— 偏保守"宁可不抽,不乱抽"
   (§13.2)。M1 只接纳能解析为已知实体 id 的声明,其余丢弃;NPC 的防泄密主要靠
   构造层(投影上下文,§4.4)。
"""
from __future__ import annotations

from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.generation import Claim, ClaimType

# 自由文本抽取只接纳的谓词(与 knows() 可裁决的词表对齐),挡掉模型乱吐的谓词
_EXTRACTABLE_PREDICATES = frozenset({"location", "status", "holds"})


def claims_from_intent(events: list[Event]) -> list[Claim]:
    """把结构化意图事件导出为可硬核对的声明。"""
    claims: list[Claim] = []
    for e in events:
        if e.kind == EventKind.MOVE and e.actor_id and e.payload.get("to"):
            claims.append(Claim(type=ClaimType.STATE_CHANGE, by=e.actor_id,
                                proposition=Proposition.make(e.actor_id, "location", e.payload["to"])))
        elif e.kind == EventKind.GIVE and e.actor_id and e.payload.get("item"):
            # 给出的前提:给出者必须持有该物品(PossessionRule 核对)
            claims.append(Claim(type=ClaimType.STATE_CHANGE, by=e.actor_id,
                                proposition=Proposition.make(e.actor_id, "holds", e.payload["item"])))
        elif e.kind == EventKind.KILL and e.actor_id and e.payload.get("target"):
            claims.append(Claim(type=ClaimType.STATE_CHANGE, by=e.actor_id,
                                proposition=Proposition.make(e.payload["target"], "status", "dead")))
        elif e.kind == EventKind.SPEAK and e.actor_id:
            # 说话本身要求行动者在世(LifeStatusRule)
            claims.append(Claim(type=ClaimType.DIALOGUE, by=e.actor_id,
                                proposition=Proposition.make(e.actor_id, "status", "alive")))
            # M2:台词若**主张**某条事实/知识,补一条内容声明,让认知核对覆盖对话内容
            #     (payload['asserts'] = 台词断言的命题;payload['knows'] = 表现得知道的命题)。
            asserts = _payload_prop(e.payload.get("asserts"))
            if asserts is not None:
                claims.append(Claim(type=ClaimType.DIALOGUE, by=e.actor_id, proposition=asserts))
            knows = _payload_prop(e.payload.get("knows"))
            if knows is not None:
                claims.append(Claim(type=ClaimType.KNOWS, by=e.actor_id, proposition=knows))
    return claims


def _payload_prop(d) -> Proposition | None:
    """把 ``{'subject','predicate','object'}`` 字典转成命题;字段不全则忽略。"""
    if not isinstance(d, dict):
        return None
    subject, predicate = d.get("subject"), d.get("predicate")
    if not subject or not predicate:
        return None
    return Proposition.make(subject, predicate, d.get("object"))


def extract_claims(text: str, actor_id: str, provider, canon) -> list[Claim]:
    """从 NPC 自由文本保守抽取声明。仅接纳能落到已知实体 id 的命题,其余丢弃。

    M1 取舍:LLM 难以把"铁匠"这类称呼映射回 char_* id,故此处偏保守。
    NPC 不泄密主要由构造层(投影上下文)保证;此抽取是纵深防御的"尽力"补充。
    """
    if not text or not text.strip():
        return []  # 空文本无可抽取,省去一次 LLM 调用

    schema = {
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                "subject": {"type": "string"},
                "predicate": {"type": "string"},
                "object": {"type": "string"},
            },
        },
    }
    try:
        raw = provider.extract(text, schema)
    except Exception:
        return []  # 抽取失败不阻断:保守地不产出声明

    snap = canon.snapshot()
    known_ids = set(snap.characters) | set(snap.items) | set(snap.locations)
    out: list[Claim] = []
    for d in raw:
        subj = d.get("subject")
        pred = d.get("predicate")
        # 仅接纳"能落到已知实体 id"且"谓词在可裁决词表内"的命题
        if subj in known_ids and pred in _EXTRACTABLE_PREDICATES:
            out.append(Claim(type=ClaimType.DIALOGUE, by=actor_id,
                             proposition=Proposition.make(subj, pred, d.get("object"))))
    return out
