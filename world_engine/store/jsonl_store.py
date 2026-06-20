"""Ledger 的 JSONL 实现(M0)—— 见开发文档 §10.1。

每个事件一行 JSON,append-only 落盘;同时在内存保留一份以便快速回放。
第一版用内存 + JSONL 即可,以后可换 SQLite / 嵌入式 KV,不影响上层。
"""
from __future__ import annotations

from pathlib import Path

from world_engine.schemas.events import Event
from world_engine.schemas.world import WorldState


class JsonlLedger:
    """append-only 的 JSONL 账本。实现 `store.base.Ledger` 协议。

    - `path is None`:纯内存账本(测试 / 临时世界)。
    - `path` 给定:启动时载入已有账本,之后每次 append 追加落盘。
    """

    def __init__(self, path: str | Path | None = None) -> None:
        self._path: Path | None = Path(path) if path is not None else None
        self._events: list[Event] = []
        if self._path is not None and self._path.exists():
            self._load()

    # ---- 载入 / 落盘 -------------------------------------------------------

    def _load(self) -> None:
        assert self._path is not None
        with self._path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                self._events.append(Event.model_validate_json(line))

    def _persist(self, events: list[Event]) -> None:
        if self._path is None:
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as f:
            for e in events:
                f.write(e.model_dump_json())
                f.write("\n")

    # ---- Ledger 协议 -------------------------------------------------------

    def append(self, events: list[Event]) -> None:
        """追加事件:先落盘(若有路径),再入内存。append-only,绝不改写历史。"""
        if not events:
            return
        self._persist(events)
        self._events.extend(events)

    def replay(self, upto_turn: int | None = None) -> WorldState:
        """从账本从零重建 WorldState —— 与 Canon 同源(`WorldState.replay`)。"""
        return WorldState.replay(self._events, upto_turn=upto_turn)

    def events_touching(self, entity_id: str) -> list[Event]:
        """取出所有涉及某实体的事件,供 §5.3 回溯重评。"""
        return [e for e in self._events if _event_touches(e, entity_id)]

    def all_events(self) -> list[Event]:
        return list(self._events)

    def __len__(self) -> int:
        return len(self._events)


# payload 中会引用实体 id 的键(与 reducer 的事件契约对齐)。
# 只比对这些键,避免"任意标量恰好等于某 id"造成的误命中;
# 同时 'id' 键能捕获 SPAWN_* 事件所创建的实体本身。
_PAYLOAD_REF_KEYS = ("to", "from", "item", "target", "id", "holder_id", "location_id")


def _event_touches(e: Event, entity_id: str) -> bool:
    if e.actor_id == entity_id or e.location_id == entity_id:
        return True
    if entity_id in e.participants or entity_id in e.witnesses:
        return True
    for key in _PAYLOAD_REF_KEYS:
        if e.payload.get(key) == entity_id:
            return True
    return False
