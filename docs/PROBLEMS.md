# 问题与决策日志 (Problem & Decision Log)

> 滚动记录开发过程中遇到的问题、根因、解决方案,以及临时绕过(workaround)。
> 重大设计决策另见 [`docs/adr/`](adr/)。格式:`[里程碑] 日期 — 标题`。

---

## [M0] 2026-06-20 — 本机无 Python 3.11,文档要求 3.11+

- **现象**:文档 §0 要求 Python 3.11+,本机仅 3.10.11。
- **根因**:环境未装 3.11。
- **解决**:核查文档示例代码全部为 3.10 兼容语法,目标版本下调至 3.10+。
  详见 [ADR 0002](adr/0002-tech-stack-and-python-version.md)。
- **状态**:已解决。

## [M0] 2026-06-20 — Pydantic 模型不接受位置参数

- **现象**:文档 §7.3 用 `Proposition(a, b, c)` 位置参数构造,Pydantic 会报错。
- **解决**:加 `Proposition.make()` 类方法作简短等价;规则一律用它。
  详见 [ADR 0003](adr/0003-proposition-construction.md)。
- **状态**:已解决。

## [M0] 2026-06-20 — reducer 放哪以免破坏依赖 DAG

- **现象**:store 与 canon 都要"事件→状态"折叠,但依赖方向只能 canon→store。
- **解决**:折叠逻辑下沉到叶子层 `schemas/world.py`,两边共用。
  详见 [ADR 0004](adr/0004-event-reducer-placement.md)。
- **状态**:已解决。

## [M0-评审] 2026-06-20 — 多智能体对抗式评审:10 条确认缺陷(0 阻断)

M0 打 tag 前跑了一轮多智能体评审(correctness / design-adherence / pydantic 三视角,
每条发现再经独立对抗式复核并现场复现)。共 12 条发现,确认 10 条,**无 M0 阻断项**
(确认项均不在 M0 演示路径上 —— 演示不 spawn 物品、跑空回合,32 测试全绿)。
为让基线稳固,**当场修掉 9 条**廉价且涉及核心契约的项,1 条判断题延后并记录在案。

**已修(均带回归测试 `tests/test_review_fixes.py`):**

- **#6 status 查询把 `LifeStatus.UNKNOWN` 塌缩成 FALSE**(major)。直接违反第三铁律
  "未知 ≠ 为假"。修:`status` 分支遇 UNKNOWN 返回 `TruthValue.UNKNOWN`,与 `location`
  分支对齐。`memory_canon.py`。
- **#8/#5/#7 物品持有的双重真相(holder_id vs inventory)**(major/minor)。修:`holds`
  查询改以 `item.holder_id` 为**权威**(物品不存在→UNKNOWN);`inventory` 退化为派生缓存。
  这样即便 SPAWN_ITEM 早于持有者导致回填被跳过,查询仍正确。`memory_canon.py`。
- **#1 非持有者发起 GIVE 复制物品**(major)。修:整笔转移以 `it.holder_id == actor_id`
  为前提,非持有者 GIVE 一律无效(no-op);从**真正的前持有者**移除。`schemas/world.py`。
- **#2 GIVE 给不存在的接收者使物品蒸发**(major)。修:接收者不存在→整笔无效,
  不再单边清空给出者。`schemas/world.py`。
- **#4 不变量守卫漏比 items**(minor)。修:`assert_ledger_matches_canon` 增补
  `items` 比较。`bootstrap.py`。
- **#3 events_touching 误命中/漏嵌套**(minor)。修:载荷只比对已知引用键
  `{to, from, item, target, id, holder_id, location_id}`,消除"任意标量恰好等于 id"的误命中,
  且 'id' 键能捕获 SPAWN_* 创建的实体。`store/jsonl_store.py`。
- **#10 Protocol 方法说明在 `...` 之后成了死代码**(nit)。修:三个 base.py 里把说明串
  移到 `...` 之前,成为真正的 `__doc__`。

**延后(已记录,非缺陷而是策略选择):**

- **#9 `model_validate` 默认 `extra='ignore'`,静默丢弃账本行未知键**(nit)。这是
  "前向兼容(容忍旧代码读新账本)" vs "账本严格性(损坏即报错)"的权衡。M0 全部实体
  都是按当前 schema 现写现读,不存在版本错位。**决策推迟到持久化加固阶段**(账本跨版本
  耐久性真正变重要时),届时再定 `extra='forbid'` + 版本标记 或 显式文档化容忍策略。

## [M4] 2026-06-20 — 导演(director)自包含落地的范围取舍

- **现象**:M4(导演)按设计坐在 M1–M3 之上,但目前只有 M0 合进 main(M1–M3 都还没提交,
  多个并行分支各做一个里程碑)。
- **决策**(经与作者确认):M4 只交付**自包含的 `director/` 模块** —— 单写者事务、剧情推进、
  sealed 秘密 —— 仅依赖 M0 的 canon/schemas/llm/store,配齐单测后合并;**不重写 M1–M3**,
  与并行 agent 冲突最小。代价:要等 M1(turn loop)/M2(epistemics 投影)落地后才能端到端跑。
- **配套**:sealed 事实承载见 [ADR 0007](adr/0007-sealed-facts-in-ledger.md);单写者冲突模型见
  [ADR 0008](adr/0008-single-writer-conflict-model.md)。
- **状态**:已解决。

## [M4-评审] 2026-06-20 — 多智能体对抗式评审:22 条确认缺陷(0 阻断)

合并前跑了一轮六维度评审(设计保真 / 事务 / 秘密 / 剧情推进 / 不变量 / 测试覆盖),
每条发现再经一个独立 agent **对抗式复核**(默认证伪、要求复现)才采信。共 28 条发现,
确认 22 条、驳回 6 条(均为不可达路径或误读),**无阻断项**。确认项**全部当场修掉**
(回归测试在 `tests/test_director_review_fixes.py` + 强化既有 director 测试)。

**修掉的真缺陷(代表性):**

- **(major)幽灵主体秘密**:`subject_pool` 未校验存在性,会给"世界里没有的角色"造 sealed 秘密,
  违反 §13.6。修:`_candidate_subjects` 过滤掉不存在的 id;`_consistent` 第 0 步即拒绝不存在的主体。
  `secrets.py`。
- **(major)无人见证的"静默揭示"**:`reveal()` 在揭示地点无法确定(主体无位置)时仍翻 `sealed=False`、
  把秘密泄进公开视图,违反 §6.3"谁在场谁知道"。修:地点为空即 fail-closed 返回 `[]`,秘密继续封着。
  `secrets.py`。
- **(major)从"位置未知"传送上场**:dramaturge 的场外候选用 `location_id != player_loc`,把
  `location_id=None`(三值"未知")当成"在别处"并凭空造 MOVE。修:要求"位置已知且不同于玩家所在地"。
  `dramaturge.py`。
- **(minor)同 id 异载荷 SPAWN 被当幂等放过**:SPAWN 的写入格取值原是实体 id,导致同 id 不同载荷
  无法识别为写-写冲突。修:取值改含 `kind + 载荷指纹`。`story_director.py`。
- **(minor)冗余 no-op 秘密**:`_consistent` 不拦"已为真 / 已有同命题事实",会在 sealed 分区堆无意义
  秘密。修:`query==TRUE` 或同 subject+predicate 已有事实即跳过。`secrets.py`。
- **(minor)其它被玩角色被导演调度**:dramaturge 资格只排除当前 `player_id`,漏了其它 `is_player`。
  修:`not c.is_player`。`dramaturge.py`。
- **(minor)sealed 事实缺来源追溯**:ASSERT_FACT reducer 未给事实回填 `source_event_id`(REVEAL 却有),
  弱化 §10.2 可回溯。修:ASSERT_FACT 也回填。`schemas/world.py`。
- **测试缺口补齐**:冲突丢弃 / STALL 撤下后仍校验 `replay==canon` 且被丢弃写入未入账本;GIVE 端到端;
  一笔事务多 NPC 排队(冲突者丢、无关者留);揭示见证者排除死者/sealed;public/sealed 混合态过滤;
  出场公平由连续 `decide()` 驱动。

**对抗式复核驳回的代表(未改):** "reveal 不校验事实仍存在"(不可达:fact append-only 且无删除路径)、
"Event.sealed 是死权威"(reducer 以 fact.sealed 为准是 ADR 0007 的明确决策,无泄密)、
若干"两个理由都成立"的测试质疑(单变异仍能被杀,且有正控)。

**纳入约定/延后(非缺陷):** `Canon.apply` 的写令牌强制、`director→llm/store` 与 §2.3 表的对齐 ——
均待 engine/generation(M1+)落地时收口,已记入 [ADR 0008](adr/0008-single-writer-conflict-model.md)。

## [M0] 2026-06-20 — 可变默认值共享风险

- **现象**:文档 schema 写 `traits: list[str] = []`、`memory: MemoryProfile = MemoryProfile()`。
- **根因**:可变默认在某些场景会被多实例共享(Pydantic v2 对模型实例默认尤其要当心)。
- **解决**:统一改用 `Field(default_factory=...)`,由 `test_schemas.py` 验证实例间默认独立。
- **状态**:已解决。
