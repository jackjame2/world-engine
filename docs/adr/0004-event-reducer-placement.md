# ADR 0004:账本折叠(reducer)的归属

- 状态:已接受
- 日期:2026-06-20

## 背景

开发文档同时要求:
- `Canon.snapshot()` 返回 `WorldState`(canon 维护当前状态,§3.5);
- `Ledger.replay() -> WorldState`(store 能从账本重建状态,§10.2);
- 模块依赖必须有向无环,且方向为 `canon → store`(§2.3),**不允许** `store → canon`。

矛盾点:若把"事件→状态"的折叠逻辑放在 `canon`,那么 `store.replay` 要用它就得
反向依赖 `canon`,破坏 DAG。

## 决策

把折叠逻辑放在 **`schemas/world.py`**(叶子层),与 `WorldState` 模型同居:
- `WorldState.apply_event(event)`:就地应用单个事件;
- `WorldState.replay(events, upto_turn=None)`:从零回放重建。

`canon` 与 `store` 都只依赖 `schemas`,各自调用同一份折叠逻辑:
- `MemoryCanon.apply` → 逐个 `apply_event` 增量维护;
- `JsonlLedger.replay` → `WorldState.replay` 整体重建。

## 后果

- 好:**单一可信折叠逻辑**,天然保证"账本回放 == Canon 当前状态"这条核心不变量
  (由 `tests/test_store.py::test_ledger_matches_canon` 与 bootstrap 的
  `assert_ledger_matches_canon` 钉死)。依赖 DAG 保持干净。
- 取舍:在 `schemas`(通常只放数据)里放了少量纯领域逻辑。因其**只依赖 schemas 自身、
  无副作用**,可接受。若日后折叠逻辑变复杂,可抽出独立的叶子模块 `domain/`,
  依赖方向不变。
