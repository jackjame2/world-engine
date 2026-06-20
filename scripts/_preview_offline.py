"""临时:离线预览服务器(StubProvider + 丰世界),供 UI 走查用,不读 .env、不触网。

    python scripts/_preview_offline.py --port 8011
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# 让脚本无需 PYTHONPATH 也能找到 world_engine(供 launch.json 直接拉起)。
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.cli.play import PLAYER, build_rich_events
from world_engine.director.director import SimpleDirector
from world_engine.engine.clock import Clock
from world_engine.engine.loop import Engine
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.llm.stub import StubProvider
from world_engine.web.app import WebApp
from world_engine.web.server import make_server


def _engine() -> Engine:
    canon = MemoryCanon.from_events(build_rich_events())
    epi = InMemoryEpistemics(canon)
    return Engine(canon, epi, SimpleDirector(canon, PLAYER), StubProvider(), Clock(), PLAYER)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8011)
    args = ap.parse_args()
    httpd = make_server(args.host, args.port, app=WebApp(engine_factory=_engine))
    h, p = httpd.server_address[0], httpd.server_address[1]
    print(f"[offline-preview] http://{h}:{p}/  (StubProvider, 丰世界)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
