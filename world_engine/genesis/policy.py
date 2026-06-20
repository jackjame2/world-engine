"""GenesisPolicy —— "何时 / 造什么"的确定性决策(开发文档 §6.2 / ADR 0012)。

镜像 ``Dramaturge.decide``:决策核心**确定性**(无 RNG、无 LLM),从而可单测、可回归;
LLM 只在 ``Worldsmith`` 那层填措辞。policy 自持节奏 / 产量状态(**不耦合** director 的
``StoryState``),故对 ``SimpleDirector`` / ``StoryDirector`` 皆可用,依赖只朝 schemas。

触发(固定顺序,首个命中):
  ① stage_empty:玩家身处一个**真实已知**地点、且该地此刻无任何合格 NPC(在世 / 非 sealed /
     非被玩角色)、且无人在场 —— 自发引入一位新人物,免得世界"死"在空场里。
三道闸(任一不过即不涌现):未开启 / 产量已达 ``max_population`` / 距上次涌现未满间隔 /
玩家位置未知(三值 unknown,§1.3 永不在不确定上扩张)。
"""
from __future__ import annotations

from world_engine.genesis.base import ExpansionConfig, GenesisRequest
from world_engine.schemas.common import LifeStatus
from world_engine.schemas.events import EventKind

_LONG_AGO = -(10**9)


class GenesisPolicy:
    def __init__(self, config: ExpansionConfig | None = None) -> None:
        self.config = config if config is not None else ExpansionConfig()
        self._last_expansion_turn = _LONG_AGO
        self._total_spawned = 0

    def advise(self, snapshot, turn: int, player_id: str, onstage_ids) -> GenesisRequest | None:
        cfg = self.config
        if not cfg.enabled:
            return None
        if self._total_spawned >= cfg.max_population:
            return None
        if (turn - self._last_expansion_turn) < cfg.min_expansion_interval:
            return None
        player = snapshot.characters.get(player_id)
        if player is None:
            return None
        ploc = player.location_id
        if ploc is None or ploc not in snapshot.locations:
            return None  # 位置未知 / 悬空 → 永不在不确定上扩张(fail-closed)
        onstage = list(onstage_ids or [])
        if (
            cfg.populate_when_stage_empty
            and not onstage
            and not self._present_npcs(snapshot, player_id, ploc)
        ):
            seed = f"{turn}:stage_empty:{ploc}:{self._total_spawned}"
            return GenesisRequest(
                turn=turn,
                trigger="stage_empty",
                kind=EventKind.SPAWN_CHARACTER.value,
                anchor_location_id=ploc,
                witnesses=sorted({player_id, *onstage}),
                context_hint=self._hint(snapshot, ploc),
                seed=seed,
                sealed=False,
            )
        return None

    def note_committed(self, req: GenesisRequest) -> None:
        """涌现已暂存落盘 —— 推进节奏与产量计数(下次涌现据此退避)。"""
        self._last_expansion_turn = req.turn
        self._total_spawned += 1

    def note_rejected(self, turn: int) -> None:
        """涌现被核对拒 / 无候选 —— 也退避一个间隔,别同回合反复硬试(fail-closed)。"""
        self._last_expansion_turn = turn

    # ---- 内部(纯读快照)---------------------------------------------------

    def _present_npcs(self, snapshot, player_id: str, ploc: str) -> bool:
        return any(
            cid != player_id and not c.sealed and c.life is LifeStatus.ALIVE and c.location_id == ploc
            for cid, c in snapshot.characters.items()
        )

    def _hint(self, snapshot, ploc: str) -> str | None:
        loc = snapshot.locations.get(ploc)
        return loc.name if loc is not None else None
