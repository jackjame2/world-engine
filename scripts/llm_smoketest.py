"""真实 LLM 连通性冒烟测试(M1)。

用法(先按 .env.example 设置好环境变量):
    .venv\\Scripts\\python.exe scripts\\llm_smoketest.py

它会:打印当前装配的 Provider 配置(密钥脱敏)→ 发一次最小 narrate 调用 →
打印模型回包,并跑一次 extract/judge 探针。任何网络/鉴权问题会清晰报错。

注意:这会真实联网并消耗额度。protocol=stub 时为离线确定性输出。
"""
from __future__ import annotations

import sys

from world_engine.config.dotenv import load_dotenv
from world_engine.config.settings import load_llm_settings_from_env
from world_engine.llm.factory import make_provider
from world_engine.llm.providers import LLMError


def _masked(key: str | None) -> str:
    if not key:
        return "(未设置)"
    return f"{key[:4]}…(len={len(key)})"


def main() -> int:
    load_dotenv()  # 若存在 .env 则载入(真实环境变量优先)
    s = load_llm_settings_from_env()
    print("=" * 56)
    print("世界引擎 · LLM 连通性冒烟测试")
    print("=" * 56)
    print(f"protocol   : {s.protocol}")
    print(f"base_url   : {s.base_url or '(默认)'}")
    print(f"model      : {s.model}")
    print(f"auth_style : {s.auth_style}")
    print(f"api_key    : {_masked(s.api_key)}")
    print("-" * 56)

    provider = make_provider(s)

    try:
        print("[narrate] 发送最小提示……")
        out = provider.narrate("用一句话(不超过20字)描述一个安静的村口广场的黄昏。")
        print(f"[narrate] 回包:{out!r}")

        print("[judge] 探针(grounded)……")
        verdict = provider.judge(
            "命题『勇者还活着』是否与事实一致?",
            grounding=[{"subject": "char_hero", "predicate": "status", "object": "alive"}],
        )
        print(f"[judge] PASS? {verdict}")
    except LLMError as e:
        print(f"\n[ERROR] LLM 调用失败:{e}", file=sys.stderr)
        print("排查:确认 .env 的 base_url / model / api_key;本地网关需先启动。", file=sys.stderr)
        return 1

    print("-" * 56)
    print("✓ 冒烟通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
