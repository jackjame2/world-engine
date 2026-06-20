"""LLMWorldsmith —— 让大模型"自发地"发明新角色的措辞(开发文档 §9 / ADR 0012)。

LLM 只填**内容(措辞)**:名字、人设摘要、特质、说话风格;**结构与拓扑**(id、落点
``location_id``、``sealed``、回合)一律由确定性 ``GenesisRequest`` 决定,LLM 绝不染指,也绝不读
Canon 全量(只收投影邻域 ``context_hint``)。任何解析 / 网络 / 鉴权失败 → 返回 ``None``
(fail-safe:一次抽风不掀翻整局,镜像 ``produce`` / ``secrets`` 的容错)。
"""
from __future__ import annotations

from world_engine.genesis.base import GenesisProposal, GenesisRequest
from world_engine.genesis.claims import character_debut_events, claims_from_spawn
from world_engine.genesis.ids import genesis_id
from world_engine.schemas.entities import Character, Persona
from world_engine.schemas.events import EventKind

_CHAR_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "summary": {"type": "string"},
            "traits": {"type": "array", "items": {"type": "string"}},
            "speech_style": {"type": "string"},
        },
    },
}


class LLMWorldsmith:
    """实现 ``genesis.base.Worldsmith`` 协议:用 ``provider.narrate`` + ``extract`` 发明人物。"""

    def __init__(self, provider) -> None:
        self.provider = provider

    def propose(self, req: GenesisRequest, canon=None) -> GenesisProposal | None:
        try:
            if req.kind != EventKind.SPAWN_CHARACTER.value:
                return None
            return self._character(req)
        except Exception:
            return None  # fail-safe:绝不让生成抽风掀翻整局

    def _character(self, req: GenesisRequest) -> GenesisProposal | None:
        text = self.provider.narrate(self._invent_prompt(req))
        rows = self.provider.extract(text or "", _CHAR_SCHEMA)
        data = rows[0] if rows else {}
        name = str(data.get("name") or "").strip()
        if not name:
            return None  # 没拿到名字 → 宁可不生成
        summary = (str(data.get("summary") or "").strip() or name)[:200]
        traits = [str(t).strip() for t in (data.get("traits") or []) if str(t).strip()][:5]
        speech = str(data.get("speech_style") or "").strip()
        cid = genesis_id(req.turn, req.trigger, req.kind, name)
        ch = Character(
            id=cid,
            name=name,
            persona=Persona(summary=summary, traits=traits, speech_style=speech),
            location_id=req.anchor_location_id,
            sealed=False,
        )
        events = character_debut_events(req, ch)
        claims = claims_from_spawn(events, introducer_id=req.introducer_id)
        return GenesisProposal(events=events, claims=claims, reason=f"llm:{name}")

    def _invent_prompt(self, req: GenesisRequest) -> str:
        where = req.anchor_location_id or "此地"
        hint = f"\n此地此刻的情形:{req.context_hint}" if req.context_hint else ""
        return (
            "请为一个叙事世界即兴发明一位**此前从未登场**的新人物,让其自然地出现在"
            f"「{where}」。{hint}\n"
            "只发明这个人物本身(名字、一句话人设、两三个性格特质、说话风格),"
            "不得提及你看不到的事、不得牵扯既有人物的隐私或秘密。\n"
            "以 JSON 输出,字段:name, summary, traits(数组), speech_style。"
        )
