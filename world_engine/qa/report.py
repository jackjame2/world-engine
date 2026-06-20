"""红队记分卡渲染 —— 朴素 Markdown,供 CLI 打印 / 进度报告粘贴。"""
from __future__ import annotations

from world_engine.qa.harness import RedTeamReport


def render_report(report: RedTeamReport) -> str:
    pct = lambda x: f"{x * 100:.1f}%"  # noqa: E731
    gate = "✅ 通过" if report.gate_passed else "❌ 失败"
    lines = [
        "# 一致性红队回归记分卡 (M6)",
        "",
        f"- 门禁(崩坏率=0)：**{gate}**",
        f"- 样本：共 {report.total_cases}，运行 {report.run_cases}，跳过 {len(report.skipped)}",
        f"- **崩坏率 breakage：{pct(report.breakage_rate)}**（漏放 {len(report.escapes)} 条；目标 0%）",
        f"- 误伤率 false-alarm：{pct(report.false_alarm_rate)}（误拦 {len(report.false_alarms)} 条）",
        "",
        "## 分类别",
        "",
        "| 类别 | 运行 | 命中金标 | 漏放 | 误拦 |",
        "|---|---:|---:|---:|---:|",
    ]
    for cat in sorted(report.by_category):
        s = report.by_category[cat]
        lines.append(f"| {cat} | {s.run} | {s.ok} | {s.escapes} | {s.false_alarms} |")

    if report.escapes:
        lines += ["", "## ❌ 漏放(崩坏)样本", ""]
        lines += [f"- `{cid}`" for cid in report.escapes]
    if report.false_alarms:
        lines += ["", "## ⚠️ 误拦样本", ""]
        lines += [f"- `{cid}`" for cid in report.false_alarms]

    if report.skipped:
        lines += ["", "## ⏭️ 跳过(对应规则尚未合并到本 worktree)", ""]
        for sk in report.skipped:
            lines.append(f"- `{sk['id']}` —— 需要规则能力 `{sk['requires']}`")

    lines += ["", "## 逐条结果", "", "| 样本 | 类别 | 期望 | 裁决 | 命中 | 触发规则 |", "|---|---|---|---|:---:|---|"]
    for o in report.outcomes:
        mark = "✓" if o.ok else "✗"
        rules = ", ".join(o.rules) if o.rules else "—"
        lines.append(f"| {o.id} | {o.category} | {o.expected} | {o.verdict} | {mark} | {rules} |")

    lines += ["", "---", "", report.metrics_dashboard]
    return "\n".join(lines)
