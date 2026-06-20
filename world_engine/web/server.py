"""零依赖 Web 服务器:stdlib http.server 暴露引擎可玩闭环 + 静态前端。

启动:
    python -m world_engine.web.server            # 默认 127.0.0.1:8000
    python -m world_engine.web.server --port 9000 --host 0.0.0.0

路由:
    GET  /                 → 单页前端 (static/index.html)
    GET  /static/<file>    → 前端静态资源 (app.js / style.css)
    GET  /api/state        → 当前玩家视角世界
    POST /api/command      → {"command": "go 铁铺"} 跑一个回合
    POST /api/reset        → 重开一局

只绑本机回环,单人本地游玩;`WebApp` 的 RLock 保证回合串行(单写者)。
"""
from __future__ import annotations

import argparse
import json
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from world_engine.web.app import WebApp

_STATIC_DIR = Path(__file__).resolve().parent / "static"
_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
}
_MAX_BODY = 64 * 1024  # 命令很短,挡住异常大的请求体


def _read_static(name: str) -> tuple[bytes, str] | None:
    """读取 static/ 下的文件;路径穿越一律拒绝(返回 None)。"""
    target = (_STATIC_DIR / name).resolve()
    try:
        target.relative_to(_STATIC_DIR)
    except ValueError:
        return None
    if not target.is_file():
        return None
    ctype = _CONTENT_TYPES.get(target.suffix, "application/octet-stream")
    return target.read_bytes(), ctype


class _Handler(BaseHTTPRequestHandler):
    server_version = "WorldEngineWeb/0.1"
    # app 由 make_server 注入到子类属性

    def log_message(self, fmt, *args):  # noqa: D401 - 静默默认访问日志
        return

    # ---- 应答助手 ----------------------------------------------------------

    def _send_json(self, obj, status=HTTPStatus.OK) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, body: bytes, ctype: str, status=HTTPStatus.OK) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _not_found(self) -> None:
        self._send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        if length > _MAX_BODY:
            raise ValueError("请求体过大")
        raw = self.rfile.read(length)
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    # ---- 路由 --------------------------------------------------------------

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            served = _read_static("index.html")
            if served is None:
                self._not_found()
                return
            self._send_bytes(*served)
            return
        if path.startswith("/static/"):
            served = _read_static(path[len("/static/"):])
            if served is None:
                self._not_found()
                return
            self._send_bytes(*served)
            return
        if path == "/api/state":
            self._send_json(self.app.state())
            return
        self._not_found()

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            payload = self._read_body()
        except (ValueError, json.JSONDecodeError) as e:
            self._send_json({"error": f"请求无效:{e}"}, HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/command":
            self._send_json(self.app.command(str(payload.get("command", ""))))
            return
        if path == "/api/reset":
            self._send_json({"type": "reset", "state": self.app.reset()})
            return
        # ---- 导演律(自定义世界指令)----
        if path == "/api/rule/add":
            self._send_json({"type": "rules",
                             "state": self.app.add_rule(str(payload.get("text", "")),
                                                        str(payload.get("kind", "导演")))})
            return
        if path == "/api/rule/remove":
            self._send_json({"type": "rules",
                             "state": self.app.remove_rule(str(payload.get("id", "")))})
            return
        # ---- 角色:沙盒增删 ----
        if path == "/api/character/add":
            self._send_json(self.app.add_character(
                str(payload.get("name", "")),
                str(payload.get("summary", "")),
                traits=payload.get("traits") or [],
                speech_style=str(payload.get("speech_style", "")),
                location_id=payload.get("location_id") or None,
            ))
            return
        if path == "/api/character/remove":
            self._send_json(self.app.remove_character(str(payload.get("id", ""))))
            return
        # ---- 场景:沙盒增删 ----
        if path == "/api/location/add":
            self._send_json(self.app.add_location(
                str(payload.get("name", "")), payload.get("connect_to") or None))
            return
        if path == "/api/location/remove":
            self._send_json(self.app.remove_location(str(payload.get("id", ""))))
            return
        self._not_found()


def make_server(host: str = "127.0.0.1", port: int = 8000, app: WebApp | None = None) -> ThreadingHTTPServer:
    """装配一台服务器。port=0 时由系统挑空闲端口(供测试用)。"""
    app = app or WebApp()
    handler = type("_BoundHandler", (_Handler,), {"app": app})
    httpd = ThreadingHTTPServer((host, port), handler)
    httpd.world_app = app  # 方便测试/调用方取回
    return httpd


def main(argv: list[str] | None = None) -> int:
    # Windows 默认控制台是 cp1252/GBK,直接 print 中文横幅会 UnicodeEncodeError 掀翻进程。
    # 强制 stdout 走 UTF-8(HTTP 应答本就显式 UTF-8 编码,这里只为启动横幅兜底)。
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="世界引擎 · Web 可玩界面(零依赖)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    httpd = make_server(args.host, args.port)
    host, port = httpd.server_address[0], httpd.server_address[1]
    provider = httpd.world_app.state()["world"]["provider"]
    print("=" * 56)
    print("世界引擎 · Web 可玩界面")
    print("=" * 56)
    print(f"(LLM: {provider})  在浏览器打开: http://{host}:{port}/")
    print("Ctrl+C 退出")
    print("-" * 56)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n再会。")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
