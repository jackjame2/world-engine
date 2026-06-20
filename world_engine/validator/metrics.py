"""ValidationMetrics —— 崩坏率 / 软核对触发率 指标看板。见开发文档 §7.4 第 3 点。

> 把"软核对触发率""崩坏率"做成指标,持续把语义残余往硬规则里搬。

本模块是那把**尺子**。它记录每一次核对的去向,汇总成两类指标:

  A. 无标签(线上真实回合可直接算):
     - 软核对触发率 = 进入软核对阶段的次数 / 总次数
       (过了硬规则、还需 LLM 判断的比例;此值越低,说明硬规则面积越大、越健康)
     - 拒止率     = 最终 reject / 总次数
     - 硬规则命中率 = 含硬违例 / 总次数
     - 软核对拒止率 = 软阶段判否 / 软阶段触发数

  B. 有标签(红队/回归语料带"本应通过/本应拦截"才能算 —— 由 M6 harness 喂入):
     - **崩坏率(breakage rate)= 本应拦截却放行 / 本应拦截总数**
       这是项目北极星「写不崩」的直接度量;目标恒为 0。
     - 误伤率(false-alarm)= 本应通过却拦截 / 本应通过总数
       (过高会拖垮生成手感,§13。)

记录与统计解耦:`record()` 只收原语,不 import `pipeline`,避免环依赖。
"""
from __future__ import annotations

from collections import Counter


def _safe_div(num: int, den: int) -> float:
    return (num / den) if den else 0.0


class ValidationMetrics:
    """一个可累加、可合并、可渲染的核对指标记录器。"""

    def __init__(self) -> None:
        self.total = 0
        self.final_pass = 0
        self.final_reject = 0
        self.hard_reject = 0
        self.soft_triggered = 0
        self.soft_reject = 0
        self.rule_hits: Counter[str] = Counter()  # 各规则违例计数

        # —— 有标签统计(红队/回归)——
        self.labeled_total = 0
        self.labeled_expect_reject = 0
        self.labeled_expect_pass = 0
        self.escapes = 0       # 本应拦截却放行 → 崩坏
        self.false_alarms = 0  # 本应通过却拦截 → 误伤
        self.labeled_correct = 0

    # ---- 记录 --------------------------------------------------------------

    def record(
        self,
        *,
        verdict: str,
        soft_triggered: bool,
        hard_rejected: bool,
        soft_rejected: bool,
        rule_hits: list[str] | None = None,
        expected: str | None = None,
    ) -> None:
        """记录一次核对结果。

        参数
          verdict       : "pass" | "reject"(本次裁决)
          soft_triggered: 是否进入了软核对阶段
          hard_rejected : 是否因硬违例被拒
          soft_rejected : 是否因软违例被拒
          rule_hits     : 本次触发违例的规则名列表(用于"往硬规则搬"的归因)
          expected      : 可选标签 "pass" | "reject"(红队/回归才有)
        """
        self.total += 1
        if verdict == "pass":
            self.final_pass += 1
        else:
            self.final_reject += 1
        if hard_rejected:
            self.hard_reject += 1
        if soft_triggered:
            self.soft_triggered += 1
        if soft_rejected:
            self.soft_reject += 1
        for r in rule_hits or []:
            self.rule_hits[r] += 1

        if expected is not None:
            if expected not in ("pass", "reject"):
                # 未识别的金标签多半是语料录入笔误;若只默默 +1 到 labeled_total 而不分类,
                # 会静默压低 labeled_accuracy 的分母、掩盖错误。fail-loud(§1.3 同源精神)。
                raise ValueError(f"未知的金标签 expected={expected!r}(应为 'pass' | 'reject')")
            self.labeled_total += 1
            if expected == "reject":
                self.labeled_expect_reject += 1
                if verdict == "pass":
                    self.escapes += 1  # 崩坏:漏放
                else:
                    self.labeled_correct += 1
            else:  # "pass"
                self.labeled_expect_pass += 1
                if verdict == "reject":
                    self.false_alarms += 1  # 误伤
                else:
                    self.labeled_correct += 1

    def merge(self, other: "ValidationMetrics") -> None:
        """把另一记录器累加进来(便于分组统计后合并)。"""
        self.total += other.total
        self.final_pass += other.final_pass
        self.final_reject += other.final_reject
        self.hard_reject += other.hard_reject
        self.soft_triggered += other.soft_triggered
        self.soft_reject += other.soft_reject
        self.rule_hits.update(other.rule_hits)
        self.labeled_total += other.labeled_total
        self.labeled_expect_reject += other.labeled_expect_reject
        self.labeled_expect_pass += other.labeled_expect_pass
        self.escapes += other.escapes
        self.false_alarms += other.false_alarms
        self.labeled_correct += other.labeled_correct

    # ---- 派生指标 ----------------------------------------------------------

    @property
    def soft_trigger_rate(self) -> float:
        return _safe_div(self.soft_triggered, self.total)

    @property
    def reject_rate(self) -> float:
        return _safe_div(self.final_reject, self.total)

    @property
    def hard_hit_rate(self) -> float:
        return _safe_div(self.hard_reject, self.total)

    @property
    def soft_reject_rate(self) -> float:
        return _safe_div(self.soft_reject, self.soft_triggered)

    @property
    def breakage_rate(self) -> float:
        """崩坏率:本应拦截却放行的比例。无标签时为 0.0(无可崩之处)。"""
        return _safe_div(self.escapes, self.labeled_expect_reject)

    @property
    def false_alarm_rate(self) -> float:
        return _safe_div(self.false_alarms, self.labeled_expect_pass)

    @property
    def labeled_accuracy(self) -> float:
        return _safe_div(self.labeled_correct, self.labeled_total)

    def as_dict(self) -> dict:
        return {
            "total": self.total,
            "final_pass": self.final_pass,
            "final_reject": self.final_reject,
            "hard_reject": self.hard_reject,
            "soft_triggered": self.soft_triggered,
            "soft_reject": self.soft_reject,
            "soft_trigger_rate": self.soft_trigger_rate,
            "reject_rate": self.reject_rate,
            "hard_hit_rate": self.hard_hit_rate,
            "soft_reject_rate": self.soft_reject_rate,
            "rule_hits": dict(self.rule_hits),
            "labeled_total": self.labeled_total,
            "breakage_rate": self.breakage_rate,
            "false_alarm_rate": self.false_alarm_rate,
            "labeled_accuracy": self.labeled_accuracy,
            "escapes": self.escapes,
            "false_alarms": self.false_alarms,
        }

    # ---- 渲染 --------------------------------------------------------------

    def render_dashboard(self) -> str:
        """渲染一张朴素的 Markdown 指标看板。"""
        pct = lambda x: f"{x * 100:.1f}%"  # noqa: E731
        lines = [
            "## 核对指标看板 (ValidationMetrics)",
            "",
            f"- 样本总数 total：**{self.total}**",
            f"- 最终通过 / 拒止：{self.final_pass} / {self.final_reject}（拒止率 {pct(self.reject_rate)}）",
            f"- 硬规则命中率：{pct(self.hard_hit_rate)}（{self.hard_reject} 次含硬违例）",
            f"- **软核对触发率：{pct(self.soft_trigger_rate)}**（{self.soft_triggered} 次进入软阶段；越低越健康）",
            f"- 软核对拒止率：{pct(self.soft_reject_rate)}（{self.soft_reject} / {self.soft_triggered}）",
        ]
        if self.rule_hits:
            ranked = ", ".join(f"{name}×{n}" for name, n in self.rule_hits.most_common())
            lines.append(f"- 规则违例归因：{ranked}")
        if self.labeled_total:
            lines += [
                "",
                "### 红队 / 回归(有标签)",
                f"- 标注样本：{self.labeled_total}（应拦 {self.labeled_expect_reject} / 应放 {self.labeled_expect_pass}）",
                f"- **崩坏率 breakage：{pct(self.breakage_rate)}**（漏放 {self.escapes} / 应拦 {self.labeled_expect_reject}；目标 0%）",
                f"- 误伤率 false-alarm：{pct(self.false_alarm_rate)}（误拦 {self.false_alarms} / 应放 {self.labeled_expect_pass}）",
                f"- 标注准确率：{pct(self.labeled_accuracy)}",
            ]
        return "\n".join(lines)
