"""``python -m world_engine.qa`` —— 跑红队回归,打印记分卡,崩坏率非 0 则退出码 1。

可用于本地与 CI:门禁失败(有对抗样本被放行)即非零退出,适合接进流水线。
"""
from __future__ import annotations

import sys

from world_engine.qa.harness import run_redteam
from world_engine.qa.report import render_report


def main() -> int:
    # Windows 控制台默认 cp1252,中文会编码失败;尽力切到 utf-8。
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:  # pragma: no cover - 老解释器/被重定向时
            pass

    report = run_redteam()
    print(render_report(report))
    if not report.gate_passed:
        print(f"\n[FAIL] 崩坏率门禁未通过:漏放 {len(report.escapes)} 条对抗样本。", file=sys.stderr)
        return 1
    print("\n[OK] 崩坏率门禁通过:无一条对抗样本被放行。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
