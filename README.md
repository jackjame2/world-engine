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

## 加固核对与红队基线(里程碑 M5 / M6)

> ⚠️ 并行开发说明:M5/M6 在独立 worktree 先行落地,**只依赖协议契约 + M0 schemas**,
> 不内含 M1–M4 的具体实现(认知边界/生死/位置规则、生成、导演、回合循环等由其余分支产出)。
> 因此本树里 M5 的硬规则现成生效的是 `possession`/`timeline`/`soft` 三类;依赖 M1 的样本会
> **优雅跳过并点名**,待 M1 合并后由 `build_default_pipeline` 自动接上(见 [ADR 0005](docs/adr/0005-m5-hardening-contracts.md)/[0006](docs/adr/0006-m6-redteam-baseline.md))。

```bash
# 跑一致性红队回归:打印记分卡,崩坏率非 0 则退出码 1(可接 CI)
.venv\Scripts\python.exe -m world_engine.qa
```

- **M5 加固核对**(`world_engine/validator/`):扩硬规则(持有/时序)、软核对带 grounding +
  交叉裁判、崩坏率/软核对触发率指标看板。详见 [M5 进度报告](docs/progress/M5.md)。
- **M6 红队基线**(`world_engine/qa/`):带金标签的对抗语料 + 崩坏率=0 门禁。
  详见 [M6 进度报告](docs/progress/M6.md)。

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
| **M4** | 导演(事务/推进/秘密) | ⬜ 待办 |
| **M5** | 加固核对(指标驱动) | ✅ 完成 |
| **M6** | 一致性红队与回归基线(崩坏率门禁) | ✅ 完成 |
