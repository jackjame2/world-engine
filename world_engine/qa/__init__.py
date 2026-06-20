"""质量保障 `qa` —— M6:一致性红队与回归基线。

M5 造出了加固版核对管线与指标尺子;M6 是**驱动那把尺子的对抗载荷**:

  一份**带标签**的红队语料(每条都标注"本应拦截 / 本应放行"),全量过一遍管线,
  汇总成记分卡,并把核心指标**崩坏率(breakage)钉死为 0**作为回归门禁——
  任何一条对抗样本被放行(漏拦)即门禁失败。这正是项目北极星「写不崩」的可执行证明。

为「多 worktree 并行」而设计的诚实性:语料覆盖 5 类违例,其中 3 类(possession /
timeline / soft)由 M5 现成承接;另 2 类(epistemic_leak / life_status / location)
依赖 M1 脊柱与生死/位置规则。M1 尚未合并时,这些样本**优雅跳过并在报告里点名**,
绝不伪装成"已覆盖";待 M1 合并,`build_default_pipeline` 自动接上规则,样本自动转为生效。

入口:``python -m world_engine.qa`` → 打印记分卡,崩坏率非 0 则退出码 1。
"""
from __future__ import annotations

from world_engine.qa.corpus import RedTeamCase, cases
from world_engine.qa.harness import RedTeamReport, run_redteam
from world_engine.qa.report import render_report

__all__ = ["RedTeamCase", "cases", "RedTeamReport", "run_redteam", "render_report"]
