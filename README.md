# 世界引擎 (WorldEngine)

> 这不是一个帮你写小说的 AI,而是一个**让你造一个世界、再公平地活在里面**的引擎。
> 它的全部本事,是在你看不见的地方,守住这个世界的**一致**和**秘密**。

详尽设计见 [`世界引擎_开发文档.md`](世界引擎_开发文档.md)。

## 三条铁律

1. **LLM 提议,Canon 裁决** —— 事实留在本地结构化档案,LLM 只生成文字与提议剧情。
2. **失败即关闭 (fail-closed)** —— 拿不准就拒绝/卡住,绝不放一条矛盾过关。
3. **一切皆"有认知边界的角色"** —— 同一套视角投影机制,既让 NPC 不泄密,也让玩家看不见底牌。

## 现在能跑什么(里程碑 M0)

M0 = 骨架:`schemas` 齐全、`canon` 内存版、`store` JSONL、`llm` Stub、一个地点 + 一个玩家 + 一个 NPC 可加载、能跑空回合。

```bash
# 1) 准备环境(已自带 .venv;如需重建)
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 2) 跑骨架演示(装配世界 + 空回合 + 不变量校验)
.venv\Scripts\python.exe -m world_engine.bootstrap

# 3) 跑测试
.venv\Scripts\python.exe -m pytest
```

## 目录

```
world_engine/        # 主包(分层见开发文档 §11)
├── schemas/         # 跨模块共享 Pydantic 模型(叶子层)+ 账本折叠
├── canon/           # 事实权威:事件账本 + 当前状态投影
├── store/           # 持久化:append-only JSONL 账本
├── llm/             # LLM Provider 适配(可替换;M0 用 Stub)
├── engine/          # 回合编排(M0 仅时钟;run_turn 在 M1)
├── config/          # 全局配置
└── bootstrap.py     # M0 最小世界引导 + 空回合演示
tests/               # pytest 测试
docs/                # 决策记录(ADR)、问题日志、进度报告
```

## 开发约定

- **版本控制**:每个功能点/修复在独立分支开发;里程碑完成打 tag(可回退)。
- **决策记录**:关键技术选型写进 [`docs/adr/`](docs/adr/)。
- **问题追踪**:开发中遇到的问题与解决记录在 [`docs/PROBLEMS.md`](docs/PROBLEMS.md)。
- **进度报告**:每个阶段的报告在 [`docs/progress/`](docs/progress/)。

## 路线图

| 里程碑 | 目标 | 状态 |
|---|---|---|
| **M0** | 骨架:能编译、能跑空回合 | ✅ 完成 |
| **M1** | 最小可玩闭环:行动→生成→核对→出画面 | ⏳ 进行中 |
| **M2** | 认知边界做扎实(脊柱) | ⬜ 待办 |
| **M3** | 记忆与遗忘 | ⬜ 待办 |
| **M4** | 导演(事务/推进/秘密) | 🧩 `director/` 模块落地(自包含;待 M1/M2 接线端到端) |
| **M5** | 加固核对(指标驱动) | ⬜ 待办 |

> M4 说明:按"自包含模块"交付 —— 单写者事务、剧情推进、sealed 秘密三件套已实现并单测
> (`python -m world_engine.director.demo` 可看闭环),仅依赖 M0;端到端可玩需待 M1(turn loop)/
> M2(视角投影)接线。详见 [`docs/progress/M4.md`](docs/progress/M4.md)。
