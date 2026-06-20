"""真实 LLM Provider 适配层的离线单测(不联网)。

用可注入的假 transport 喂罐装响应,验证 URL/头/请求体的构造与响应解析。
"""
import json
import os

import pytest

from world_engine.config.settings import LLMSettings, load_llm_settings_from_env
from world_engine.llm.factory import make_provider
from world_engine.llm.providers import (
    AnthropicProvider,
    LLMError,
    OpenAICompatProvider,
)
from world_engine.llm.stub import StubProvider


class _Recorder:
    """记录最后一次调用,并返回预设响应。"""

    def __init__(self, response: dict):
        self.response = response
        self.calls = []

    def __call__(self, url, headers, body, timeout):
        self.calls.append({"url": url, "headers": headers, "body": body, "timeout": timeout})
        return self.response

    @property
    def last(self):
        return self.calls[-1]


def _anthropic_resp(text: str) -> dict:
    return {"content": [{"type": "text", "text": text}], "stop_reason": "end_turn"}


def _openai_resp(text: str) -> dict:
    return {"choices": [{"message": {"role": "assistant", "content": text}}]}


# ---- 工厂 ------------------------------------------------------------------

def test_factory_defaults_to_stub():
    assert isinstance(make_provider(LLMSettings()), StubProvider)


def test_factory_builds_real_providers():
    a = make_provider(LLMSettings(protocol="anthropic"))
    o = make_provider(LLMSettings(protocol="openai", base_url="http://x/v1"))
    assert isinstance(a, AnthropicProvider)
    assert isinstance(o, OpenAICompatProvider)


def test_factory_rejects_unknown_protocol():
    with pytest.raises(ValueError):
        make_provider(LLMSettings(protocol="banana"))


# ---- Anthropic 适配 --------------------------------------------------------

def test_anthropic_narrate_request_shape():
    rec = _Recorder(_anthropic_resp("黄昏静好。"))
    p = AnthropicProvider(LLMSettings(protocol="anthropic", api_key="k123", model="claude-opus-4-8"), transport=rec)
    out = p.narrate("描述黄昏")
    assert out == "黄昏静好。"
    assert rec.last["url"].endswith("/v1/messages")
    assert rec.last["headers"]["x-api-key"] == "k123"
    assert rec.last["headers"]["anthropic-version"] == "2023-06-01"
    assert rec.last["body"]["model"] == "claude-opus-4-8"
    assert rec.last["body"]["messages"][0]["role"] == "user"


def test_anthropic_bearer_auth_adds_oauth_header():
    rec = _Recorder(_anthropic_resp("ok"))
    p = AnthropicProvider(LLMSettings(protocol="anthropic", api_key="tok", auth_style="bearer"), transport=rec)
    p.narrate("hi")
    assert rec.last["headers"]["authorization"] == "Bearer tok"
    assert rec.last["headers"]["anthropic-beta"] == "oauth-2025-04-20"
    assert "x-api-key" not in rec.last["headers"]


# ---- OpenAI 兼容适配 -------------------------------------------------------

def test_openai_narrate_request_shape():
    rec = _Recorder(_openai_resp("hi there"))
    p = OpenAICompatProvider(
        LLMSettings(protocol="openai", base_url="https://api.deepseek.com/v1", api_key="sk", model="deepseek-chat"),
        transport=rec,
    )
    out = p.narrate("say hi")
    assert out == "hi there"
    assert rec.last["url"] == "https://api.deepseek.com/v1/chat/completions"
    assert rec.last["headers"]["authorization"] == "Bearer sk"
    assert rec.last["body"]["model"] == "deepseek-chat"


def test_openai_requires_base_url():
    p = OpenAICompatProvider(LLMSettings(protocol="openai"), transport=_Recorder(_openai_resp("x")))
    with pytest.raises(LLMError):
        p.narrate("hi")


# ---- extract / judge(协议无关逻辑,借 Anthropic 走通)----------------------

def test_extract_parses_json_array():
    payload = [{"type": "dialogue", "by": "char_hero"}]
    rec = _Recorder(_anthropic_resp(json.dumps(payload, ensure_ascii=False)))
    p = AnthropicProvider(LLMSettings(protocol="anthropic", api_key="k"), transport=rec)
    assert p.extract("勇者说……", schema={"type": "array"}) == payload


def test_extract_strips_code_fence():
    rec = _Recorder(_anthropic_resp('```json\n[{"a": 1}]\n```'))
    p = AnthropicProvider(LLMSettings(protocol="anthropic", api_key="k"), transport=rec)
    assert p.extract("x", schema={}) == [{"a": 1}]


def test_extract_malformed_returns_empty():
    rec = _Recorder(_anthropic_resp("这不是 JSON"))
    p = AnthropicProvider(LLMSettings(protocol="anthropic", api_key="k"), transport=rec)
    assert p.extract("x", schema={}) == []  # 保守:宁可不抽


def test_judge_pass_is_true():
    rec = _Recorder(_anthropic_resp("PASS"))
    p = AnthropicProvider(LLMSettings(protocol="anthropic", api_key="k"), transport=rec)
    assert p.judge("一致吗?", grounding=[{"x": 1}]) is True


def test_judge_is_fail_closed():
    # 非明确 PASS 一律判拒绝(fail-closed)
    for ans in ("FAIL", "不确定", "", "PASS_NOT"):
        rec = _Recorder(_anthropic_resp(ans))
        p = AnthropicProvider(LLMSettings(protocol="anthropic", api_key="k"), transport=rec)
        assert p.judge("q", grounding=[]) is False


# ---- 环境变量装配 ----------------------------------------------------------

_RELEVANT_ENV = (
    "WORLDENGINE_LLM_PROTOCOL", "WORLDENGINE_LLM_BASE_URL", "WORLDENGINE_LLM_MODEL",
    "WORLDENGINE_LLM_API_KEY", "WORLDENGINE_LLM_AUTH_STYLE", "WORLDENGINE_LLM_MAX_TOKENS",
    "WORLDENGINE_LLM_TIMEOUT", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL", "OPENAI_API_KEY", "DEEPSEEK_API_KEY",
)


def test_env_loader_defaults_to_stub_offline(monkeypatch):
    for k in _RELEVANT_ENV:
        monkeypatch.delenv(k, raising=False)
    s = load_llm_settings_from_env()
    assert s.protocol == "stub"
    assert s.api_key is None


def test_env_loader_openai(monkeypatch):
    monkeypatch.setenv("WORLDENGINE_LLM_PROTOCOL", "openai")
    monkeypatch.setenv("WORLDENGINE_LLM_BASE_URL", "http://127.0.0.1:18789/v1")
    monkeypatch.setenv("WORLDENGINE_LLM_MODEL", "deepseek-v4-pro")
    monkeypatch.setenv("WORLDENGINE_LLM_API_KEY", "sk-test")
    s = load_llm_settings_from_env()
    assert s.protocol == "openai"
    assert s.base_url == "http://127.0.0.1:18789/v1"
    assert s.model == "deepseek-v4-pro"
    assert s.api_key == "sk-test"


def test_env_loader_api_key_fallback(monkeypatch):
    monkeypatch.delenv("WORLDENGINE_LLM_API_KEY", raising=False)
    monkeypatch.setenv("WORLDENGINE_LLM_PROTOCOL", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-xyz")
    s = load_llm_settings_from_env()
    assert s.api_key == "sk-ant-xyz"
    assert s.model == "claude-opus-4-8"
