"""全局配置 —— 见开发文档 §11。

集中存放可调参数。M0 只需最少几项,后续里程碑逐步扩充
(记忆衰减阈值、核对重试上限、导演节奏参数等)。
"""
from __future__ import annotations

import os

from pydantic import BaseModel, Field


class LLMSettings(BaseModel):
    """LLM Provider 配置(开发文档 §9.1)。

    默认 ``protocol="stub"`` —— 离线、确定性、无需密钥,保证测试与闭环可跑。
    接真实模型时通过环境变量配置(见 `.env.example` 与 `make_provider`)。
    **绝不把密钥写进代码或提交进仓库**:api_key 一律来自环境变量。
    """

    protocol: str = "stub"  # stub | anthropic | openai
    base_url: str | None = None
    api_key: str | None = None  # 仅运行期从环境读入,不持久化
    auth_style: str = "x-api-key"  # anthropic 专用:x-api-key | bearer(OAuth)
    model: str = "claude-opus-4-8"
    max_tokens: int = 1024
    timeout: float = 60.0
    anthropic_version: str = "2023-06-01"


class Settings(BaseModel):
    # 核对:带理由重写的最大次数(开发文档 §8.3,M1 起生效)
    max_validation_retries: int = 2

    # 记忆:遗忘候选阈值与宽限窗口(开发文档 §5,M3 起生效)
    forget_salience_threshold: float = 0.1
    forget_grace_turns: int = 5

    # 存储:账本文件默认路径(None = 纯内存)
    ledger_path: str | None = None

    # LLM 接入(M1)
    llm: LLMSettings = Field(default_factory=LLMSettings)


DEFAULT_SETTINGS = Settings()


def _first_env(*names: str) -> str | None:
    for n in names:
        v = os.environ.get(n)
        if v:
            return v
    return None


def load_llm_settings_from_env() -> LLMSettings:
    """从环境变量装配 LLM 配置。

    主键 ``WORLDENGINE_LLM_*``;api_key 额外回退到常见厂商变量,
    方便直接复用已有密钥。未配置 protocol 时默认 stub(离线)。
    """
    protocol = (os.environ.get("WORLDENGINE_LLM_PROTOCOL") or "stub").strip().lower()

    # 各协议的默认值
    default_base = None
    default_model = "claude-opus-4-8"
    if protocol == "anthropic":
        default_base = os.environ.get("ANTHROPIC_BASE_URL") or "https://api.anthropic.com"
    elif protocol == "openai":
        default_model = "gpt-4o-mini"

    api_key = _first_env(
        "WORLDENGINE_LLM_API_KEY",
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "OPENAI_API_KEY",
        "DEEPSEEK_API_KEY",
    )
    # 若用的是 Anthropic 的 OAuth token,自动切到 bearer 鉴权
    auth_style = os.environ.get("WORLDENGINE_LLM_AUTH_STYLE")
    if auth_style is None:
        auth_style = "bearer" if (protocol == "anthropic" and os.environ.get("ANTHROPIC_AUTH_TOKEN") and not _first_env(
            "WORLDENGINE_LLM_API_KEY", "ANTHROPIC_API_KEY"
        )) else "x-api-key"

    max_tokens = os.environ.get("WORLDENGINE_LLM_MAX_TOKENS")
    timeout = os.environ.get("WORLDENGINE_LLM_TIMEOUT")

    return LLMSettings(
        protocol=protocol,
        base_url=os.environ.get("WORLDENGINE_LLM_BASE_URL") or default_base,
        api_key=api_key,
        auth_style=auth_style,
        model=os.environ.get("WORLDENGINE_LLM_MODEL") or default_model,
        max_tokens=int(max_tokens) if max_tokens else 1024,
        timeout=float(timeout) if timeout else 60.0,
    )
