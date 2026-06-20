# ADR 0007:sealed 秘密以账本事实承载(可回放的秘密分区)

- 状态:已接受
- 日期:2026-06-20
- 里程碑:M4(导演)

## 背景

开发文档 §6.3 要求导演**懒生成**具体的 sealed 事实去满足作者定下的约束,"存进 Canon 的
sealed 分区";§10.2 又把**可回溯**列为硬要求("能回到第 N 回合重新看一遍"),§13.6 还要求
秘密必须与已揭示历史相容。

问题:M0 的 `WorldState` 只装 characters/locations/items,**没有事实(Fact)的容身之处**。
sealed 秘密这条命题该存哪儿?有两条路:

1. 存在导演模块自己的内存结构里(不进账本),揭示时才作为事件入账本。
2. 让 sealed 事实也走账本 —— 以事件承载,落在 `WorldState` 的事实表里。

## 决策

走**账本**:新增两类事件 + 在 `WorldState` 加一张事实表。

- `schemas/events.py`:`EventKind` 增 `ASSERT_FACT`(把一条命题写进 Canon,可 `sealed`)
  与 `REVEAL_FACT`(把一条 sealed 事实揭封成公开)。
- `schemas/world.py`:`WorldState` 增 `facts: dict[str, Fact]`;reducer 处理两类新事件
  (ASSERT_FACT 落入事实表;REVEAL_FACT 把对应 Fact 的 `sealed` 翻成 False)。
- 导演的 `SecretManager` 只经单写者门(`StoryDirector` 的 committer)产生这些事件,
  绝不自行直写 Canon。

"sealed 永不投影给被玩角色"这层过滤,权威实现属 epistemics(M2);M4 自包含切片用
`SecretManager.public_facts()`(去掉 sealed)作占位,并以单测钉死"秘密不进公开视图"。

## 后果

- 好:**秘密也可回放**。"账本回放 == Canon 当前状态(含 sealed)"这条 M0 核心不变量
  自动延伸到秘密分区 —— 同一份折叠逻辑(ADR 0004)既管公开世界,也管底牌。由
  `tests/test_director_secrets.py::test_sealed_facts_are_replayable` 钉死。
- 好:additive 改动 —— 只往 `WorldState`/`EventKind` 加字段与枚举项,不改既有 reducer
  分支,M0 的 32 测试不受影响。
- 取舍:`facts` 表目前只被导演秘密用到;M2/M5 的认知与核对会进一步用它承载公开事实。
  现在引入是为给秘密一个**可回放**的家,而非过早抽象。
- 注意:`bootstrap.py::assert_ledger_matches_canon`(M0 演示用)仍只比对三类实体,不涉
  facts;M4 演示与测试改用包含 `facts` 的不变量校验。
