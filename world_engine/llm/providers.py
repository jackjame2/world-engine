"""真实 LLM Provider 适配(M1)—— 见开发文档 §9.1 / §9.2。

设计要点:
- **零额外依赖**:仅用标准库 urllib。业务代码只依赖 `llm.base.LLMProvider` 协议。
- **协议无关**:同一套 narrate/extract/judge,落到 Anthropic 或 OpenAI 兼容两种线协议。
  (OpenAI 兼容协议覆盖 DeepSeek、本地 Ollama/vLLM、OpenRouter,以及 openclaw 网关。)
- **可离线单测**:HTTP 经可注入的 transport,测试用假 transport 喂罐装响应,绝不联网。
- **安全**:密钥只从配置(环境变量)读入,绝不写死、绝不入库。
- **fail-closed**:judge 解析不出明确"通过"时,一律判拒绝(开发文档 §7.4)。
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Callable

from world_engine.config.settings import LLMSettings

# transport: (url, headers, json_body, timeout) -> 解析后的响应 dict
HttpTransport = Callable[[str, dict, dict, float], dict]


class LLMError(RuntimeError):
    """LLM 调用失败(网络 / 鉴权 / 协议)。"""


def urllib_transport(url: str, headers: dict, body: dict, timeout: float) -> dict:
    """真实 HTTP 传输:POST JSON,返回解析后的 JSON。仅用标准库。"""
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={**headers, "content-type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace") if e.fp else ""
        raise LLMError(f"HTTP {e.code} 调用失败: {detail[:500]}") from e
    except urllib.error.URLError as e:
        raise LLMError(f"网络错误: {e.reason}") from e
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise LLMError(f"响应非 JSON: {raw[:300]}") from e


class _HttpProvider:
    """两种线协议的公共骨架:把 narrate/extract/judge 归约到一次 `_complete`。"""

    def __init__(self, settings: LLMSettings, transport: HttpTransport = urllib_transport) -> None:
        self._s = settings
        self._transport = transport

    # 子类实现:给定 system + user,返回模型纯文本输出
    def _complete(self, system: str | None, user: str) -> str:  # pragma: no cover - 抽象
        raise NotImplementedError

    # ---- LLMProvider 协议 --------------------------------------------------

    def narrate(self, prompt: str) -> str:
        return self._complete(None, prompt)

    def extract(self, text: str, schema: dict) -> list[dict]:
        """文本 → 结构化声明列表。解析失败时保守返回 [](宁可不抽,不乱抽)。"""
        system = (
            "你是一个严格的信息抽取器。只输出一个 JSON 数组,数组每项是一个对象,"
            "符合给定 JSON Schema。不要输出任何解释、Markdown 代码围栏或多余文字。"
            f"\nJSON Schema:\n{json.dumps(schema, ensure_ascii=False)}"
        )
        user = f"从下面的文本中抽取声明,只回 JSON 数组:\n{text}"
        out = self._complete(system, user)
        parsed = _loads_json_lenient(out)
        if isinstance(parsed, list) and all(isinstance(x, dict) for x in parsed):
            return parsed
        return []

    def judge(self, question: str, grounding: list[dict]) -> bool:
        """受限软核对:窄问题 + grounding。只认明确 PASS;其余一律 fail-closed=拒绝。"""
        system = (
            "你是一个严格的核对裁判。只依据给定的 Canon 事实(grounding)判断,"
            "不得凭空臆测。只回一个词:PASS 或 FAIL。拿不准时回 FAIL。"
        )
        user = (
            f"Canon 事实(只能据此判断):\n{json.dumps(grounding, ensure_ascii=False)}\n\n"
            f"问题:{question}\n只回 PASS 或 FAIL:"
        )
        out = self._complete(system, user)
        tokens = out.strip().upper().split()
        # fail-closed:仅当首词恰为 PASS 才放行;"PASS_NOT" / "FAIL" / 空 一律拒绝
        return bool(tokens) and tokens[0].strip(".!,:;'\"") == "PASS"


class AnthropicProvider(_HttpProvider):
    """Anthropic Messages API(/v1/messages)。契约见 claude-api 技能。"""

    def _endpoint(self) -> str:
        base = (self._s.base_url or "https://api.anthropic.com").rstrip("/")
        return f"{base}/v1/messages"

    def _headers(self) -> dict:
        h = {"anthropic-version": self._s.anthropic_version}
        if self._s.auth_style == "bearer":
            # OAuth token:Authorization: Bearer + oauth beta header
            h["authorization"] = f"Bearer {self._s.api_key or ''}"
            h["anthropic-beta"] = "oauth-2025-04-20"
        else:
            h["x-api-key"] = self._s.api_key or ""
        return h

    def _complete(self, system: str | None, user: str) -> str:
        body: dict = {
            "model": self._s.model,
            "max_tokens": self._s.max_tokens,
            "messages": [{"role": "user", "content": user}],
        }
        if system:
            body["system"] = system
        data = self._transport(self._endpoint(), self._headers(), body, self._s.timeout)
        return _join_anthropic_text(data)


class OpenAICompatProvider(_HttpProvider):
    """OpenAI 兼容 Chat Completions(/chat/completions)。

    覆盖 DeepSeek、OpenRouter、本地 Ollama/vLLM、以及 openclaw 网关(若其暴露 OpenAI 协议)。
    `base_url` 应给到 API 根,例如 ``https://api.deepseek.com/v1``。
    """

    def _endpoint(self) -> str:
        if not self._s.base_url:
            raise LLMError("OpenAI 兼容协议需要设置 base_url(例如 https://api.deepseek.com/v1)")
        return f"{self._s.base_url.rstrip('/')}/chat/completions"

    def _headers(self) -> dict:
        h = {}
        if self._s.api_key:
            h["authorization"] = f"Bearer {self._s.api_key}"
        return h

    def _complete(self, system: str | None, user: str) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": user})
        body = {
            "model": self._s.model,
            "max_tokens": self._s.max_tokens,
            "messages": messages,
        }
        data = self._transport(self._endpoint(), self._headers(), body, self._s.timeout)
        return _extract_openai_text(data)


# ---- 响应解析助手 ----------------------------------------------------------


def _join_anthropic_text(data: dict) -> str:
    """Anthropic 响应:content 是块列表,取所有 type==text 的块拼接。"""
    blocks = data.get("content") or []
    parts = [b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
    return "".join(parts).strip()


def _extract_openai_text(data: dict) -> str:
    choices = data.get("choices") or []
    if not choices:
        return ""
    msg = choices[0].get("message") or {}
    return (msg.get("content") or "").strip()


def _loads_json_lenient(text: str):
    """容错解析:剥掉可能的 ```json 围栏,失败返回 None。"""
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        if t.lstrip().lower().startswith("json"):
            t = t.lstrip()[4:]
    try:
        return json.loads(t)
    except (json.JSONDecodeError, ValueError):
        return None
