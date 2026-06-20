# 世界引擎 (WorldEngine)

> 这不是一个帮你写小说的 AI,而是一个**让你造一个世界、再公平地活在里面**的引擎。
> 它的全部本事,是在你看不见的地方,守住这个世界的**一致**和**秘密**。

详尽设计见 [`世界引擎_开发文档.md`](世界引擎_开发文档.md)。

## 三条铁律

1. **LLM 提议,Canon 裁决** —— 事实留在本地结构化档案,LLM 只生成文字与提议剧情。
2. **失败即关闭 (fail-closed)** —— 拿不准就拒绝/卡住,绝不放一条矛盾过关。
3. **一切皆"有认知边界的角色"** —— 同一套视角投影机制,既让 NPC 不泄密,也让玩家看不见底牌。

## 现在能跑什么(里程碑 M1:最小可玩闭环)

M1 = 玩家行动 → 生成 → 核对 → 出画面的命令行闭环:视角投影(脊柱)、四条硬规则
(认知边界/生死/位置/持有)、NPC 由真实 LLM 生成且只见投影上下文、fail-closed 重写/STALL、
单写者事务。

```bash
# 1) 准备环境(已自带 .venv;如需重建)
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 2)(可选)接真实模型:复制 .env.example 为 .env 并填入 base_url/model/key
#    不配置则默认离线 Stub,闭环照常可跑。连通性自验:
.venv\Scripts\python.exe scripts\llm_smoketest.py

# 3) 进入最小可玩闭环(命令:look / go <地点> / say <话> / give <物> <人> / quit)
.venv\Scripts\python.exe -m world_engine.cli.play

# 4) 跑骨架演示(装配世界 + 空回合 + 不变量校验)
.venv\Scripts\python.exe -m world_engine.bootstrap

# 5) 跑测试(160 个,全程离线)
.venv\Scripts\python.exe -m pytest

# 6)(M4)导演演示:多 NPC 经事务排队 + sealed 秘密懒生成→择机 reveal
.venv\Scripts\python.exe -m world_engine.director.demo

# 4)(M3)记忆与遗忘演示:主角刻骨 / 龙套过耳 / 支线被一次回溯重评救回
.venv\Scripts\python.exe -m world_engine.memory.demo
```

## 目录

```
world_engine/        # 主包(分层见开发文档 §11)
├── schemas/         # 跨模块共享 Pydantic 模型(叶子层)+ 账本折叠
├── canon/           # 事实权威:事件账本 + 当前状态投影(三值查询)
├── epistemics/      # 脊柱:视角投影 + 认知边界成员判定(防泄密)
├── memory/          # 记忆与遗忘(M3)
├── director/        # 导演:单写者事务 + 剧情推进 + sealed 秘密(M4;turn loop 暂用最小版)
├── validator/       # 核对管线:四条硬规则 + 裁决
├── generation/      # 生成:投影上下文产出 / 抽取 / 重写
├── engine/          # 回合编排:run_turn + 时钟
├── store/           # 持久化:append-only JSONL 账本
├── llm/             # LLM Provider 适配(可替换:Anthropic/OpenAI 兼容/Stub)
├── config/          # 全局配置 + .env 加载
├── cli/             # 最小可玩闭环入口 play.py
└── bootstrap.py     # 最小世界引导 + 空回合演示
tests/               # pytest 测试(160 个,离线)
scripts/             # llm_smoketest.py 等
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
| **M0** | 骨架:能编译、能跑空回合 | ✅ 完成(`v0.1.0-m0`) |
| **M1** | 最小可玩闭环:行动→生成→核对→出画面 | ✅ 完成(`v0.2.0-m1`) |
| **M2** | 认知边界做扎实(脊柱) | ⏳ 下一步 |
| **M3** | 记忆与遗忘 | ✅ 完成(自洽实现,先于 M1/M2;见 [progress/M3](docs/progress/M3.md)) |
| **M4** | 导演(事务/推进/秘密) | 🧩 模块落地(`v0.4.0-m4`;StoryDirector/dramaturge/secrets,turn loop 接线待定) |
| **M5** | 加固核对(指标驱动) | ⬜ 待办 |

> M4 说明:按"叠加式模块"落进已带 M1/M3 的 main —— 单写者事务(多 NPC 写-写冲突决议)、
> 剧情推进、sealed 秘密三件套已实现并单测(`python -m world_engine.director.demo` 看闭环)。
> 与在用的 M1 turn loop **并存**:后者仍用最小版 `SimpleDirector`,把 `StoryDirector`
> 接进 turn loop(相遇/秘密进到可玩闭环)是下一步。详见 [`docs/progress/M4.md`](docs/progress/M4.md)。
