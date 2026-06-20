"""Provider 工厂 —— 按配置装配 LLM Provider(开发文档 §9.1)。

未配置(或 protocol=stub)→ 返回离线确定性 Stub,保证闭环与测试永远可跑。
"""
from __future__ import annotations

from world_engine.config.settings import LLMSettings, load_llm_settings_from_env
from world_engine.llm.providers import (
    AnthropicProvider,
    HttpTransport,
    OpenAICompatProvider,
    urllib_transport,
)
from world_engine.llm.stub import StubProvider


def make_provider(settings: LLMSettings | None = None, transport: HttpTransport = urllib_transport):
    """根据配置返回一个实现 `llm.base.LLMProvider` 协议的对象。

    - settings 省略时从环境变量装配(`load_llm_settings_from_env`)。
    - protocol == "stub"(默认)→ StubProvider(离线)。
    - protocol == "anthropic" / "openai" → 对应真实 Provider。
    - transport 可注入,便于单测;生产用默认的 urllib 传输。
    """
    s = settings if settings is not None else load_llm_settings_from_env()
    proto = (s.protocol or "stub").lower()

    if proto == "stub":
        return StubProvider()
    if proto == "anthropic":
        return AnthropicProvider(s, transport=transport)
    if proto == "openai":
        return OpenAICompatProvider(s, transport=transport)
    raise ValueError(f"未知 LLM protocol: {s.protocol!r}(可选:stub | anthropic | openai)")
