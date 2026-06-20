# ADR 0012:M7 涌现式生成 —— 运行时生成下沉为事务化 SPAWN_* 提案(Genesis / Worldsmith 端口)

- 状态:已接受(2026-06-20)
- 关联:ADR 0004(reducer 落点)、0007(sealed 事实)、0008(单写者冲突模型)、0011(信念模型);开发文档 §6.3 / §9 / §13.6

## 背景

到 M6 为止,世界里的角色与场景**全部是作者在装配期(`turn=0`)预置**的(`bootstrap` /
`cli.play` 的 `SPAWN_*` 事件)。运行期的生成层(`generation/produce.py`)只为**已存在**的
NPC 写台词(`intent=[]`,从不提议结构变更);导演(M4 `Dramaturge`)也只把**已存在**的
场外 NPC `MOVE` 上场,从不**创造**新人物或新地点。结果是"我设定啥就是啥死的":玩家走进
一个空场,世界就空在那里。

诉求:**让大模型自发地生成角色与场景**,而不是只认作者的死设定 —— 但必须守住三条铁律。

## 决策

运行时涌现新角色 / 新场景,以一个**文件不相交的自包含包** `world_engine/genesis/` 落地,
经一个窄端口 `Worldsmith` **提议** `SPAWN_*` 事件,**只**经 `director.commit` 单写者门、且
**先过含 `GenesisRule` 的核对管线**后才落盘。要点:

1. **Genesis 是"提议者"而非"写者"(第一铁律)。** `Worldsmith.propose` 产出
   `GenesisProposal(events, claims)`,由 `Engine` 在回合内 `pipeline.validate` → `txn.stage`;
   真正的写仍是 `director.commit → canon.apply → ledger.append`,零新写路径。"账本回放 ==
   Canon 快照"由构造保证。

2. **决策与内容严格二分(镜像 `Dramaturge.decide` vs `produce`)。**
   - **WHEN / WHAT(结构与拓扑)**:`GenesisPolicy.advise` 是 `(snapshot, turn, player_id,
     onstage)` 的**纯函数**,无 RNG、无 LLM,可单测金值。policy **自持**节奏 / 产量状态,
     不耦合 `director` 的 `StoryState`,故对 `SimpleDirector` / `StoryDirector` 皆可用。
   - **WORDING(内容)**:`LLMWorldsmith` 用 `provider.narrate` + `extract` 即兴发明名字 /
     人设;离线由 `StubWorldsmith` 顶替,运行期零熵(不碰 random / uuid),全测试套件离线可复现。

3. **fail-closed 收口(第二铁律)。** 新增硬规则 `GenesisRule`(末位扩入 `DEFAULT_HARD_RULES`),
   只读 Canon 快照 + 涌现声明,把"涌现合不合法"降维成集合 / 成员运算:撞 id(复活 / 覆盖)、
   孤悬引用(落点 / 邻接既不存在也非同批共生)、born-dead、sealed 被公开引荐 —— 任一即 REJECT。
   拿不准走 snapshot 字典成员判定,不用 `canon.query`(避免 `exists` 等非封闭谓词 UNKNOWN 被
   误当 FALSE 放行,第三铁律)。其余既有硬规则按 `ClaimType` 一律跳过 SPAWN 声明,零干涉。

4. **认知边界复用脊柱(第三铁律)。** 公开涌现:`SPAWN_CHARACTER` 同批落一条 `PERCEIVE`
   知识桥(见证者 = 玩家 + 在场),`epistemics/store._event_to_proposition` 新增一条 `PERCEIVE`
   分支,使见证者经既有 witness→knowledge 机制合法 `knows` 新角色(远处角色无此事件,不泄露)。
   sealed 涌现:`witnesses=[]` + `sealed=True`,复用 M4 sealed 防火墙(投影过滤 / `knows` 短路 /
   导演不自动登场),绝不投影、绝不被知。

5. **确定性 id。** 涌现实体用内容派生 `genesis_id(turn, trigger, kind, name)`(blake2s)替代
   `new_id()` 的 uuid4,使同提案在重试 / 回放下落到同一 `(exists, id)` 写入格 → 幂等。

6. **默认关闭(opt-in)。** `Engine(..., genesis=None)` 时 `run_turn` 整段跳过,M1–M6 行为
   字节级不变;红队基线崩坏率仍 0%。

## 取舍(被否的替代)

- **在 NPC 台词里派生 spawn**:否 —— 让 LLM 决定 WHEN,违反"导演决定发生什么",且毒化
  `revise` 重试(同一实体跨重试重复 spawn)。
- **给 Genesis 新建独立写者直写 Canon**:否 —— 破坏单写者与"账本 == Canon"lock-step 不变量。
- **扩 `LLMProvider` 协议加 `generate_character/location`**:否 —— 强迫每个 provider 实现新方法、
  加宽稳定端口;改在 `genesis` 内复用 `narrate`+`extract`,离线确定性由独立 `StubWorldsmith` 担。
- **给 `Claim` 加 `batch_ids` 字段**:否 —— 同批共生集可直接从本批 `exists` 声明的主体导出,
  无须新增 schema 字段。M7 对 schema 的改动因此压到"两个 `ClaimType` 枚举成员"。
- **用 `new_id()`**:否 —— uuid4 不可复现,破坏回放与写格幂等。
- **M7 纳入 sealed 涌现密谋实体**:否 —— 与 M4 `director/secrets.py`(sealed 懒生成 + reveal)
  重叠;M7 只铸"可发现"实体,GenesisRule 仅**收口** sealed 误用,sealed 主路径沿用既有 secrets。

## 后果

- 新包 `world_engine/genesis/`(ids / base / claims / stub / worldsmith / policy / factory / demo)
  依赖只朝 `schemas` + `llm.base` 端口 + `validator`;DAG 保持无环。
- 共享文件改动均**加法 / append-only**:`schemas/generation.py`(+2 枚举)、`validator/rules/__init__.py`
  (末位 +1 规则)、`epistemics/store.py`(+1 `PERCEIVE` 分支);唯 `engine/loop.py` 在 NPC 生成
  前插一段 `genesis is not None` 守卫的 seam(缺省跳过)。`cli/play.py` 默认开启(只在空场触发)。
- 测试:`tests/test_genesis_*.py` 共 40 例,全离线确定性通过;全量 291 passed,红队崩坏率 0%。
- 未来:地点 / 物品涌现(本版桩只铸人物)、把涌现接入 `Dramaturge` 的张力线、sealed 涌现密谋。
