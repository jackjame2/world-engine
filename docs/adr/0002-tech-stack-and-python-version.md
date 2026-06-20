# ADR 0002:技术栈与 Python 版本

- 状态:已接受
- 日期:2026-06-20

## 背景

开发文档 §0 指定技术栈:Python 3.11+,Pydantic v2 做领域模型。本机实测环境为
Python 3.10.11(`C:\Users\cdjjd\...` 下的解释器),无 3.11。

## 决策

1. **领域模型用 Pydantic v2**(实测安装 2.13.4)。理由:文档 schema 直接基于 Pydantic;
   v2 提供安全的可变默认处理、`model_validate(_json)` 往返,契合账本序列化需求。
2. **目标 Python 版本下调到 3.10+**。文档示例代码全部是 3.10 兼容语法
   (PEP 604 的 `X | None`、PEP 585 的 `list[str]` 在 3.10 均为运行期合法)。
   未使用任何 3.11 独有特性(`StrEnum` / `tomllib` / `Self` / 异常组)。
   `pyproject.toml` 标 `requires-python = ">=3.10"`。
3. **项目用独立 `.venv`**,不污染系统/agent 解释器;依赖锁在 `requirements.txt`
   与 `pyproject.toml`。

## 后果

- 好:在现有机器上即可开发与测试,零额外安装 Python。
- 风险:若未来引入 3.11+ 特性需同步抬升 `requires-python` 并在 CI 固定版本。
- 验证:M0 全部测试在 Python 3.10.11 + Pydantic 2.13.4 下通过。
