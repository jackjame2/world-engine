# ADR 0005:LLM 接入策略 —— 协议无关 + 零依赖 + 密钥不入码

- 状态:已接受
- 日期:2026-06-20
- 里程碑:M1

## 背景

用户选择"现在接真实 LLM"。环境探测结果:
- 环境变量里没有任何 API Key(只有默认的 `ANTHROPIC_BASE_URL`)。
- 唯一的本地模型入口是 openclaw 网关(端口 18789),其实际模型为 DeepSeek V4 Pro
  (见用户全局 CLAUDE.md);契约未知。
- venv 里没有任何 HTTP/SDK 库(httpx/requests/openai/anthropic),只有标准库 urllib。

开发文档 §9.1 明确要求 `LLMProvider` 协议**可替换**,业务代码只依赖协议、不依赖厂商。
而 `claude-api` 技能则坚持"只用官方 anthropic SDK、不要 OpenAI 兼容 shim";但该技能自身
也规定:当代码意在**协议无关**时,应告知用户并按多厂商实现。

## 决策

1. **协议无关的轻量适配层**,标准库 urllib 实现,**零新增依赖**:
   - `AnthropicProvider`:Anthropic Messages API(`/v1/messages`,`x-api-key` 或 OAuth `Bearer`+
     `anthropic-beta: oauth-2025-04-20`,`anthropic-version: 2023-06-01`,默认模型 `claude-opus-4-8`)
     —— 线协议契约取自 `claude-api` 技能。
   - `OpenAICompatProvider`:OpenAI 兼容 `/chat/completions`,覆盖 DeepSeek、OpenRouter、
     本地 Ollama/vLLM,以及 openclaw 网关(若其暴露 OpenAI 协议)。
   - `StubProvider`:离线确定性默认,**保证测试/CI/闭环永不需要联网**。
2. **HTTP 经可注入 transport**:Provider 接收 `transport` 回调,单测喂罐装响应,完全离线可验。
3. **密钥绝不入码、绝不入库**:`api_key` 只在运行期从环境变量读入;`.env` 被 gitignore;
   提供 `.env.example` 文档化配置。**不要求用户在对话里粘贴密钥**(会进 transcript)。
4. **fail-closed**:`judge` 仅当首词恰为 `PASS` 才放行,其余一律拒绝(开发文档 §7.4)。
5. **工厂选择**:`make_provider(settings)` 按 `protocol` 返回对应实现;未配置 → Stub。

## 后果

- 好:同一套 narrate/extract/judge 适配任意后端;用户用自己的网关/DeepSeek/Anthropic 皆可,
  只需设几个环境变量;闭环与 47 个测试全程离线可跑;无第三方依赖与版本风险。
- 取舍:未用官方 `anthropic` SDK(与 `claude-api` 技能的默认建议不同)。理由:本项目是
  **多厂商**架构且真实模型为 DeepSeek-via-gateway,SDK 只覆盖 Anthropic 一家且会引入依赖。
  若用户日后改用第一方 Anthropic,可再加一个 SDK 版 `AnthropicSdkProvider`,业务代码无需改动
  (这正是 §9.1"可替换"的价值)。
- 待办:真实连通性需用户在 `.env` 配置后运行 `scripts/llm_smoketest.py` 验证(我无密钥,
  无法代跑真实联网)。
