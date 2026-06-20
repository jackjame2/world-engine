"""M3 演示:同一段经历,主角刻骨、龙套过耳、支线被一次回溯重评救回。

`run_demo()` 返回结构化轨迹(无副作用,供单测断言);`main()` 打印人读版。
跑法:`python -m world_engine.memory.demo`

故事:三人都"看见陌生人在酒馆"(一桩当时不起眼的偶遇),主角还"亲历一场杀戮"。
随回合衰减:
- 龙套(GUARD)很快把偶遇忘干净 → 盖章遗忘(tombstone,条目仍在)。
- 主角(HERO)的杀戮记忆刻骨,始终高 salience。
- 支线(SCOUT)的偶遇本将淡忘 —— 但第 4 回合"陌生人竟是大反派"被重新提起
  (回溯重评),salience 回灌,候选被救回。这正是"早期偶遇,回头重估"。

注:一次回溯重评是"一次性"的回灌 —— 它把记忆从候选里拉回、**赢得一段喘息**,
但并非永久免疫;若此后再无人提起,它会重新衰减、再次进入候选,最终仍会被盖章
(§5.3:救回 = 撤销候选,而非冻结)。本演示在第 8 回合收尾,SCOUT 恰好"仍记得",
但它已在第 7 回合二次进入候选 —— 见 `tests/test_memory.py` 中对"救回后再淡忘"的断言。
"""
from __future__ import annotations

from world_engine.memory.consolidation import MemoryConsolidator
from world_engine.memory.inmemory import InMemoryKnowledgeBackend
from world_engine.memory.policy import MemoryPolicy
from world_engine.schemas.entities import MemoryProfile
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.facts import Proposition
from world_engine.schemas.knowledge import KnowledgeStatus

HERO = "char_hero"  # 主角:retention 高、decay 低
GUARD = "char_guard"  # 龙套:retention 低、decay 高
SCOUT = "char_scout"  # 支线:中庸,用来演示"被救回"
STRANGER = "char_stranger"  # 那个"陌生人"——其实是大反派
PEDDLER = "char_peddler"  # 一个真·无关紧要的小贩(龙套的偶遇,永不再被提起)
VILLAIN = "char_villain"
TAVERN = "loc_tavern"
MARKET = "loc_market"
REVEAL_TURN = 4  # 第 4 回合:"陌生人竟是大反派"被重新提起(宽限窗口内救回)
TOTAL_TURNS = 8


def _build() -> tuple[InMemoryKnowledgeBackend, MemoryConsolidator, dict[str, str]]:
    backend = InMemoryKnowledgeBackend()
    backend.register_profile(HERO, MemoryProfile(retention=0.9, decay_rate=0.03))
    backend.register_profile(GUARD, MemoryProfile(retention=0.2, decay_rate=0.45))
    backend.register_profile(SCOUT, MemoryProfile(retention=0.5, decay_rate=0.40))

    stranger_at_tavern = Proposition.make(STRANGER, "location", TAVERN)  # 偶遇:陌生人在酒馆
    peddler_at_market = Proposition.make(PEDDLER, "location", MARKET)  # 偶遇:小贩在集市(真·无关)
    kill = Proposition.make(VILLAIN, "status", "dead")  # 杀戮:亲历

    evt_stranger = Event(turn=0, kind=EventKind.PERCEIVE, location_id=TAVERN, witnesses=[HERO, SCOUT])
    evt_peddler = Event(turn=0, kind=EventKind.PERCEIVE, location_id=MARKET, witnesses=[GUARD])
    evt_kill = Event(turn=0, kind=EventKind.KILL, actor_id=VILLAIN, witnesses=[HERO])

    ids = {
        "hero_kill": backend.add_knowledge(HERO, kill, acquired_turn=0, source_event_id=evt_kill.id).id,
        "hero_meet": backend.add_knowledge(HERO, stranger_at_tavern, acquired_turn=0, source_event_id=evt_stranger.id).id,
        "scout_meet": backend.add_knowledge(SCOUT, stranger_at_tavern, acquired_turn=0, source_event_id=evt_stranger.id).id,
        "guard_meet": backend.add_knowledge(GUARD, peddler_at_market, acquired_turn=0, source_event_id=evt_peddler.id).id,
    }

    policy = MemoryPolicy(
        forget_salience_threshold=0.1,
        forget_grace_turns=2,
        candidate_staleness_turns=1,
        rescue_salience=0.2,
        retro_bump=0.4,
    )
    mgr = MemoryConsolidator(backend, policy)
    mgr.on_commit([evt_stranger, evt_peddler, evt_kill])  # 初始打分
    return backend, mgr, ids


def run_demo() -> dict:
    """运行演示,返回 {trace: [...每回合快照...], final: {...}}。"""
    backend, mgr, ids = _build()

    def snapshot(turn: int) -> dict:
        row: dict = {"turn": turn}
        for label, kid in ids.items():
            k = backend.get(kid)
            assert k is not None
            row[label] = {
                "salience": round(k.salience, 3),
                "status": k.status.value,
                "candidate": mgr.is_candidate(kid),
            }
        return row

    trace = [snapshot(0)]  # 第 0 回合:初始打分后
    for turn in range(1, TOTAL_TURNS + 1):
        # 推荐顺序:先 reevaluate(回灌/救回)再 consolidate(衰减/盖章),
        # 这样宽限窗口内的救回先于盖章生效(开发文档 §8.4 的后台任务)
        touched = [STRANGER] if turn == REVEAL_TURN else []  # 第 4 回合:陌生人=大反派,被重新提起
        mgr.reevaluate(turn, touched)
        mgr.consolidate(turn)
        trace.append(snapshot(turn))

    final = {label: backend.get(kid) for label, kid in ids.items()}
    return {
        "ids": ids,
        "trace": trace,
        "final": {
            label: {
                "salience": round(k.salience, 3),
                "status": k.status.value,
                "forgotten_turn": k.forgotten_turn,
                "forget_reason": k.forget_reason,
            }
            for label, k in final.items()
        },
    }


def main() -> None:
    result = run_demo()
    labels = ["hero_kill", "hero_meet", "scout_meet", "guard_meet"]
    print("=" * 72)
    print("M3 记忆与遗忘演示 —— salience 轨迹(c=遗忘候选, X=已盖章遗忘)")
    print("=" * 72)
    header = "turn | " + " | ".join(f"{lab:>10}" for lab in labels)
    print(header)
    print("-" * len(header))
    for row in result["trace"]:
        cells = []
        for lab in labels:
            cell = row[lab]
            mark = "X" if cell["status"] == KnowledgeStatus.FORGOTTEN.value else ("c" if cell["candidate"] else " ")
            cells.append(f"{cell['salience']:>8.3f}{mark} ")
        print(f"{row['turn']:>4} | " + " | ".join(cells))
    print("-" * len(header))
    print("\n结局:")
    for lab in labels:
        f = result["final"][lab]
        if f["status"] == KnowledgeStatus.FORGOTTEN.value:
            print(f"  {lab:>10}: 盖章遗忘 @t{f['forgotten_turn']}(因 {f['forget_reason']});条目仍在(可区分 A/B)")
        else:
            print(f"  {lab:>10}: 仍记得(salience={f['salience']})")
    print("\n要点:龙套把偶遇忘了,主角的杀戮刻骨,支线的偶遇被第 4 回合一次回溯重评救回")
    print("      (赢得喘息,非永久免疫 —— 若再无人提起,仍会重新衰减、二次进入候选、终被盖章)。")


if __name__ == "__main__":
    main()
