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

## [M5/M6-评审] 2026-06-20 — 多智能体对抗式评审:6 条确认缺陷(0 阻断)

合并前跑了一轮多智能体评审(correctness / design-adherence / merge-safety / tests / pydantic
五视角),每条发现再经 2 名独立"反驳者"对抗式复核,仅 2/2 一致判真才采纳。13 条发现,
**确认 6、驳回 7**(驳回项含"UNKNOWN→FALSE 未测""discover_rules 宽 catch fail-open"等——
经核实分别已被断言路径测试覆盖 / 属 ADR 0005·0006 记录在案的预期设计,故不采纳)。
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

**评审账面**:发现 13 → 确认 6(修 6)→ 驳回 7。修复后 **85 测试全绿**,红队门禁(崩坏率=0)通过。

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
