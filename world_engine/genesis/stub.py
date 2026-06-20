"""StubWorldsmith —— 离线、确定性的涌现参考实现(开发文档 §9.1 / ADR 0012)。

运行期零熵:不触碰 random / uuid / os.urandom。名字取自固定词池,索引由 ``req.seed`` 的
散列决定(**纯函数**:同 req → 同名 → 同 id),使全测试套件离线可复现;涌现实体恒非
sealed(涌现 = 可被发现,不是秘密;秘密走 M4 ``director/secrets.py``)。
"""
from __future__ import annotations

from hashlib import blake2s

from world_engine.genesis.base import GenesisProposal, GenesisRequest
from world_engine.genesis.claims import character_debut_events, claims_from_spawn
from world_engine.genesis.ids import genesis_id
from world_engine.schemas.entities import Character, Persona
from world_engine.schemas.events import EventKind

_NAMES = (
    "路过的货郎", "蒙面的旅人", "拄杖的老妪", "沉默的吟游诗人", "赶集的农人",
    "讨水的脚夫", "卖花的少女", "云游的郎中", "迷路的孩童", "收账的伙计",
)


class StubWorldsmith:
    """实现 ``genesis.base.Worldsmith`` 协议的离线确定性桩。"""

    def __init__(self, seed: int = 0) -> None:
        self._seed = seed

    def propose(self, req: GenesisRequest, canon=None) -> GenesisProposal | None:
        if req.kind != EventKind.SPAWN_CHARACTER.value:
            return None  # M7 桩聚焦人物涌现;地点 / 物品涌现留待真实 worldsmith / 后续
        name = self._pick_name(req.seed)
        cid = genesis_id(req.turn, req.trigger, req.kind, name)
        ch = Character(
            id=cid,
            name=name,
            persona=Persona(
                summary=f"{name},方才在此现身,来历未明。",
                traits=["神秘"],
                speech_style="平实",
            ),
            location_id=req.anchor_location_id,
            sealed=False,  # 涌现恒非 sealed
        )
        events = character_debut_events(req, ch)
        claims = claims_from_spawn(events, introducer_id=req.introducer_id)
        return GenesisProposal(
            events=events,
            claims=claims,
            reason=f"stub:{req.trigger}@{req.anchor_location_id}:{name}",
        )

    def _pick_name(self, seed: str) -> str:
        h = int.from_bytes(blake2s(seed.encode("utf-8"), digest_size=2).digest(), "big")
        return _NAMES[(self._seed + h) % len(_NAMES)]
