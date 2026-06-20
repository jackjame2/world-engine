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
- **合并时**:开发结束准备合并时,main 已前进到带 M1+M3(还带了 M1 turn loop 在用的最小导演
  `SimpleDirector`/`SimpleTransaction`)。经作者再次确认采**叠加式集成(低风险)**:把 M4 变基到
  当前 main,turn loop + `SimpleDirector` **原样不动**;M4 的事务实现挪到 `director/story_director.py`
  (避免与 main 的 `director/transaction.py` 撞名),`director/base.py` 取 main 版(协议本就一致),
  `__init__` 合并导出两套;ADR 撞号改用 0007/0008。叠加后全量 **160 测试全绿**。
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

## [M1-评审] 2026-06-20 — 多智能体对抗式评审:11 条确认缺陷,2 个 blocker 已修

M1 打 tag 前跑了多智能体评审(correctness / 三铁律-adherence / robustness 三视角,
逐条对抗复核现场复现)。13 条发现,确认 11 条,**2 个 blocker**,全部当场修复并补回归测试
(`tests/test_m1_review_fixes.py`,9 个)。

**已修(blocker):**

- **#1 `knows()` 把 sealed 主体泄出**(blocker,Law3+Law2)。`store.py` 里显式知识短路
  排在 sealed 闸门**之前**,导致见证者能"知道"sealed 命题,使 EpistemicLeakRule(第二道防线)
  对 sealed 形同虚设。修:把 sealed 闸门提到 `knows()` 最前;抽出 `proposition_touches_sealed`
  让投影与 knows 共用同一 sealed 策略(并覆盖 `holds` 的被持有物)。
- **#2 LLMError 未捕获掀翻 REPL**(blocker,fail-closed)。`produce()/revise()` 抛 LLMError
  会一路冒泡崩掉整局(内存世界全失),违背 fail-closed。修:loop 里把 LLM 故障降级为该 NPC
  STALL 沉默;`cli` REPL 加兜底,任何异常都保留世界、继续。

**已修(同主题缝隙,趁手一并收口):**

- 物品 sealed 时 `holds` 投影泄露 → 共用的 `proposition_touches_sealed` 覆盖 object。
- 给 sealed 接收者会转移物品(存在性泄露)→ reducer 拒转给 sealed;CLI `_resolve` 彻底隐藏
  sealed 实体(按名也寻址不到),并加歧义/精确名/自赠拒绝。
- 死者(玩家)仍能说话推进回合 → `run_turn` 顶部加玩家在世闸门(fail-closed)。
- 位置规则在当前地点 id 悬空时 fail-open → 改为无法核对即拒绝。
- 抽取信任模型任意谓词 + 空文本仍发 LLM → 谓词白名单 {location/status/holds} + 空文本短路省调用。

**延后(已记录,非 M1 阻断):**
- 单写者仅约定、非结构强制(`canon.apply` 仍公开)→ M4 前加写者令牌。
- 抽取每回合多次 LLM 调用的成本 → 文档 §13.5 已列为已知性能项,M5 用"硬规则短路/投影缓存"优化。

## [M1] 2026-06-20 — 接真实 LLM:无密钥、无 SDK、网关契约未知

- **现象**:用户选"现在接真实 LLM",但环境无任何 API Key、venv 无 HTTP/SDK 库,
  唯一本地入口是 openclaw 网关(:18789,实际跑 DeepSeek,契约未知)。
- **决策**:协议无关的 urllib 零依赖适配层(Anthropic + OpenAI 兼容)+ Stub 离线默认;
  密钥只从环境变量读、绝不入码/入库;HTTP 经可注入 transport 以离线单测。
  详见 [ADR 0005](adr/0005-llm-provider-strategy.md)。
- **安全**:不让用户在对话里贴密钥(会进 transcript);改为 `.env`(已 gitignore)+
  `.env.example` 文档化。
- **遗留**:真实联网连通性待用户配置 `.env` 后跑 `scripts/llm_smoketest.py` 自验
  (我无密钥,无法代跑)。
- **状态**:适配层已交付(47 测试全绿,含 15 个离线 provider 测试);真实连通性待用户自验。

## [M5/M6-评审] 2026-06-20 — 多智能体对抗式评审:6 条确认缺陷(0 阻断)

M5/M6 合并前跑了一轮多智能体评审(correctness / design-adherence / merge-safety / tests /
pydantic 五视角),每条发现再经 2 名独立"反驳者"对抗式复核,仅 2/2 一致判真才采纳。13 发现,
**确认 6、驳回 7**(驳回项含"UNKNOWN→FALSE 未测""discover_rules 宽 catch fail-open"等——
经核实分别已被断言路径测试覆盖 / 属 ADR 0009·0010 记录在案的预期设计,故不采纳)。
**6 条均当场修复并带回归测试,无阻断。**

**已修(均带回归测试):**

- **软核对非 bool 返回 fail-OPEN**(minor,核心 fail-closed 路径)。真实裁判漏解析返回原始串
  时,`bool("否")==True` 会把"否"误判成赞成。修:`_panel_approves` 改 `vote = raw if
  isinstance(raw, bool) else False`,非 bool 一律按反对(与出错记反对票一致)。`validator/soft.py`。
- **指标未知金标签静默扭曲分母**(minor)。`record()` 对 `expected` 笔误(如 'stall')会 +1 到
  `labeled_total` 却不分类,压低 `labeled_accuracy`。修:未知标签 `raise ValueError`(fail-loud)。
  `validator/metrics.py`。
- **默认交叉裁判含「橡皮图章」**(minor,弱化 §7.4)。默认面板首位 `DeterministicJudge()` 配置全空、
  恒投赞成,使交叉裁判退化为单裁判。修:首位改为**内容档**裁判(出戏/元信息红线 `FORBIDDEN_MARKERS`),
  与**风格档**(寡言)互补,各自可独立否决;并新增红队样本 `soft.meta_leak` 喂内容档。
  `qa/harness.py`、`qa/corpus.py`。
- **时序规则负数/未来分支测试不可区分**(minor,test)。两分支都只断言 `len==1`。修:断言 `reason`
  含"负数"/"未来"+回合数。`tests/test_timeline_rule.py`。
- **软核对可配置阈值/多数模式全错未测**(minor,test)。补 `min_substance_chars>1`、多数模式全裁判
  出错仍拒、非 bool 返回按反对 三例。`tests/test_soft_check.py`。
- **`to_validation_result` 仅测 reject 路径**(nit,test)。补 pass 路径往返断言。`tests/test_pipeline.py`。

**评审账面**:发现 13 → 确认 6(修 6)→ 驳回 7。修复后红队门禁(崩坏率=0)通过。

## [M5/M6] 2026-06-20 — 合并到已含 M1/M2/M3 的 main:validator 重叠 + ADR 撞号

- **现象**:M5/M6 基于 M0 开发期间,M1/M2/M3 已由并行 worktree 合入 main;`validator/`
  包(base/pipeline/rules/possession)与本支同名,ADR 0005/0006 也被 M1「LLM 接入策略」/
  M3「记忆端口」占用。
- **解决(合并 main 入本支,逐文件收口)**:
  - `validator/base.py` 取 M1 的 `Rule`/`PASS·REJECT·STALL` 为准,**加上** M5 的窄协议
    `CanonView`/`KnowsView`、`Severity`/`Verdict`/`HardRule`/`decide_verdict`;
  - `validator/pipeline.py` 保留 M1 的函数式 `validate()`(engine.loop 依赖),**并存** M5 的
    `ValidationPipeline` 类(硬→短路→软→裁决+指标);
  - `possession.py` 采用 M1 版(STATE_CHANGE+`holds` 约定),**弃用**本支早先的 `gives` 版,
    红队语料与 `test_pipeline` 改用 M1 约定;
  - `rules/__init__.py` 在 M1 四规则上**扩入** `TimelineRule`(进 `DEFAULT_HARD_RULES`);
  - 本支 ADR 改编号 **0005→0009、0006→0010**(避开 M1 LLM 策略 0005 / M3 记忆端口 0006 /
    M4 秘密·单写者 0007·0008),同步更新所有引用。
- **收获**:红队语料里依赖 M1 的 `epistemic_leak`/`life_status`/`location` 样本由"跳过"
  转为**真规则驱动并命中**,崩坏率仍为 0。
- **状态**:已解决,整套测试全绿(详见 [progress/M5](progress/M5.md)、[M6](progress/M6.md))。

## [M5] 2026-06-20 — Windows 控制台 cp1252 打印中文报 UnicodeEncodeError

- **现象**:`python -m world_engine.qa` 直接打印含中文的记分卡时,在默认 cp1252 控制台
  抛 `UnicodeEncodeError`(`charmap codec can't encode`)。
- **根因**:Windows 控制台默认编码非 UTF-8;Python `print` 走 stdout 的 cp1252 编码器。
- **解决**:CLI 入口对 `sys.stdout/stderr` 调 `reconfigure(encoding="utf-8")`(失败则忽略)。
  纯渲染逻辑(`render_report`/`render_dashboard`)返回字符串,**不涉编码**,单测不受影响。
- **状态**:已解决(仅 CLI 打印路径需要;库调用方自行决定输出编码)。

## [M0] 2026-06-20 — 可变默认值共享风险

- **现象**:文档 schema 写 `traits: list[str] = []`、`memory: MemoryProfile = MemoryProfile()`。
- **根因**:可变默认在某些场景会被多实例共享(Pydantic v2 对模型实例默认尤其要当心)。
- **解决**:统一改用 `Field(default_factory=...)`,由 `test_schemas.py` 验证实例间默认独立。
- **状态**:已解决。

## [M3] 2026-06-20 — M3 先于 M1/M2:用窄端口让记忆子系统自洽、可选择性合并

- **现象**:需求是先做 M3,但 M3(记忆/遗忘)依赖 M2 的 `Knowledge`/`epistemics` 与 M1 的
  turn loop;且 M1/M2 另有一路并行开发,直接依赖会抢 `epistemics/` 命名空间、合并必冲突。
- **解决**:`memory` 只依赖 `schemas/` 与自有的窄端口 `KnowledgeBackend`(并附内存参考实现),
  不绑定具体 `epistemics`。改动局限于 `memory/` + `tests/test_memory.py` + 文档,与 M1/M2 零文件重叠。
  详见 [ADR 0006](adr/0006-memory-knowledge-backend-port.md)、[progress/M3](progress/M3.md)。
- **状态**:已解决。合并时发现与并行 M1 的 ADR 0005 撞号,本 ADR 改编号为 0006。

## [M3-评审] 2026-06-20 — 多智能体对抗式评审:15 发现,确认 11(1 阻断,已修)

M3 合并前跑了四维评审(correctness / design-adherence / pydantic-python / test-quality),
每条发现再经独立对抗式复核(默认"先证伪")并现场复现。确认 11 条,**已全部处置,0 残留阻断**。

**已修(merge-blocking):**

- **回溯重评的访问时间重置绕过 `rescue_salience`**(major)。旧实现 `reevaluate` 无条件刷新
  `last_accessed_turn`,使候选下一回合不再"陈旧"而被 `consolidate` 误当作救回 —— `rescue_salience`
  形同虚设,且反复轻触可无限拖延盖章,违反 §5.3"救回需重要性回升"。**修**:候选的"留/退"
  单一收口到 salience 滞回(在册候选只看 `salience < rescue_salience`,与陈旧度无关)。
  回归测试 `tests/test_memory.py::test_sub_rescue_touch_does_not_cancel_candidacy_nor_defer_tombstone`。

**已修/已补(加固,均带测试):**

- **grace=0 当场就忘**(nit→守 §5.3 铁律):`forget_grace_turns` 加 `Field(ge=1)`;并给全部策略旋钮
  加边界 + 跨字段校验 `rescue_salience >= forget_salience_threshold`,misconfiguration 构造期 fail-closed。
- **救回非永久 / 盖章幂等 / reason 优先级 / 默认对齐**:补 `test_rescued_candidate_can_refade_and_tombstone`、
  `test_consolidate_does_not_touch_tombstoned`、`test_reason_precedence_*`、`from_settings` 默认对齐断言。
- **文档/演示**:补建 `docs/progress/M3.md`(消除悬挂引用);修 demo 注释回合号;演示叙事改为
  "救回 = 赢得喘息、非永久免疫"。

**被证伪 4 条(已复现确认为误报):** 回合顺序"会丢救回"(算术错)、宽限边界"只测一侧"(实测两侧)、
非字符串 object 守卫"载荷型命题误伤"(`touched:list[str]` 契约下不可能)、`on_commit` 防御性赋值
"未覆盖"(在册不变量下恒为 no-op)。

## [M2] 2026-06-20 — main 在开发途中被并行窗口连续推进(两次重定基)

- **现象**:M2 开工时 main 仅含 M0 + 部分 M1(epistemics 最薄切片);实现过程中,完整 M1
  (validator/generation/engine/director/cli)与 M3(memory)相继合入 main,致使最初"自带最小
  地基"的脚手架(自写的 validator/generation/engine)与 main 已落地的同名模块**整体重叠**。
- **根因**:多窗口并行推进同一仓库,main 是移动目标。
- **解决**:**把 M2 收敛成 main 之上的外科手术式增量**,而非重复造轮子。两次 `git reset --hard main`
  重定基后,M2 的代码改动只剩:`epistemics/store.py`(信念图谱加法式扩展)、`epistemics/base.py`
  (协议 +`believes`)、`validator/rules/epistemic_leak.py`(`knows`→`believes` 一行)、
  `generation/extract.py`(SPEAK 内容声明)。经核验 M3 仅新增 `memory/*`,与 M2 文件**零重叠**,
  rebase 干净;M2 的信念模型改动不回归 M3 的 25 个记忆测试。
- **状态**:已解决。

## [M2-评审] 2026-06-20 — 多智能体对抗式评审:11 发现,确认 8(全部处置,0 残留)

M2 合并前跑了四维评审(correctness / design-adherence / leak-adversarial / coexist-tests),
每条发现再经独立对抗式复核(默认"先证伪")并现场复现。确认 8 条,**已全部处置**。

**已修(major):**

- **`_supersede` 把多值谓词 `holds` 当单值处理**(corr-1)。学到"NPC 持盾"会盖掉"NPC 持剑",
  使认知规则把**真话**判成泄密(fail-closed 假阳性)。**修**:`_revise` 区分单值(location/status)
  与多值(holds)谓词,多值的不同对象是并存兄弟信念,绝不互删;`belief_status` 的竞争veto 同样
  只对单值谓词生效。
- **当场可感知真相被陈旧显式信念遮蔽**(leak-adversarial)。和 NPC 同处一室却因先前被灌过别的
  位置而说不出"NPC 就在这",相对 M1 对象无关 `knows` 是表达力倒退。**修**:`belief_status` 改为
  **可感知真相优先 > 显式信念 > 单值竞争veto**;固执 false_belief 仅作用于不可感知的远处/过去事实。
- **sealed 守卫只查角色、漏了物品**(seal-1)。`belief_status` 用 `_subject_is_sealed`(同查
  characters 与 items,与 projection 同口径)封堵,sealed 物品命题不再经 `believes` 泄漏。

**已修(minor/nit):**

- **同键重复登记 + 遗忘旧记录致 `_known`/`_beliefs` 漂移**(corr-2,`knows`≠`believes`)。`_revise`
  撤销同键孤儿记录(每键至多一条活跃记录),`forget` 仅在本记录确为活跃支撑时动索引。
- **新访问器吐出 sealed 主体命题**(seal-2):`known/believed/false_*_propositions` 一律经
  `_subject_is_sealed` 过滤。
- **补测**(test-gap-1/2):当场可感知优先 / 远处误信仍可说 / 多值持有兄弟 / sealed 物品 /
  malformed `knows` 载荷,均加回归(`tests/test_m2_review_fixes.py`)。

**顺带(评审 coexist-1 指出的潜在隐患转为收益):** 让 `InMemoryEpistemics` 满足 M3 的
`KnowledgeBackend` 窄端口(`active_knowledge`/`get`/`memory_profile`),记忆得以挂在真实脊柱上;
`_revise` 杜绝重复活跃记录,故记忆的衰减/容量统计不会数到幻影条目。集成测试
`tests/test_memory_on_epistemics.py`。

**被证伪 3 条(已复现确认):** "陈旧 holds 误信不可证伪"(本就是 §4.1 false_belief,且 M1 同样)、
"`by=None` 认知声明被跳过"(M1 既有、抽取器恒填 `by`、不可达)、"重复活跃记录破坏记忆容量统计"
(端口适配器接入前不存在该路径 —— 现已随端口落地一并消除)。

## [M2-补] 2026-06-20 — 状态变更缺认知覆盖:对不存在/不在场目标的 KILL 被放行(违 fail-closed)

- **现象**:并行落地的 M2 把"对话"纳入了认知核对(`epistemic_leak` 用 `believes`),但 DoD
  「认知规则覆盖对话与**状态变更**」中状态变更的一面未落地。实测:`claims_from_intent` 产出的
  KILL 声明,目标无论**不存在**(`char_ghost`)还是**异地不在场**,默认管线都判 `pass` —— 死者凭空
  被"杀",违反第二铁律(拿不准默认拒绝),与 GIVE 早已有的 PossessionRule fail-closed 不对称。
- **解决**:新增 `EpistemicReachRule`(`validator/rules/epistemic_reach.py`)并入 `DEFAULT_HARD_RULES`:
  作用于"他者"的生死/位置变更,对象须为**存在且同场**的角色,否则 fail-closed 拒。只读 Canon 快照,
  与对象精确 `believes` 后端并存,纯加法、文件不重叠。回归:`tests/test_epistemic_reach.py`(8 条)。
  M0–M6 全套 **251 测试全绿**,无回归。
- **状态**:已解决。
