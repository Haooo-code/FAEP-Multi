"""独立的办公用品盘点仿真，只使用抽屉、卡片和离散检查步。"""

import argparse
import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from random import Random
from statistics import mean


@dataclass(frozen=True)
class InventoryResult:
    termination: str
    step: int
    confirmed: tuple[str, ...]
    missing: tuple[str, ...]
    events: list[dict]


def inventory(
    cards: Iterable[str], manifest: set[str], max_checks: int, *,
    require_full_audit: bool = False,
) -> InventoryResult:
    """按明确的编号清单盘点。可选逐格审计模式用于区分两种收尾条件。"""
    if not manifest or max_checks < 1:
        raise ValueError("需要非空盘点清单和正数检查预算")

    cards = tuple(cards)
    missing = set(manifest)
    confirmed = []
    events = [{"event": "开始盘点", "step": 0, "expected": len(manifest),
               "budget": max_checks, "full_audit": require_full_audit}]
    for step, card in enumerate(cards[:max_checks], 1):
        if card in missing:
            missing.remove(card)
            confirmed.append(card)
            events.append({"event": "确认卡片", "step": step, "card": card,
                           "remaining": len(missing)})
            if not missing:
                events.append({"event": "清单已找齐", "step": step})
                if not require_full_audit:
                    termination = "清单完成"
                    break
    else:
        step = min(len(cards), max_checks)
        termination = "检查完毕" if step == len(cards) else "到达步数上限"

    events.append({"event": "盘点结束", "step": step, "reason": termination,
                   "confirmed": len(confirmed), "missing": sorted(missing),
                   "unchecked_drawers": len(cards) - step})
    return InventoryResult(termination, step, tuple(confirmed), tuple(sorted(missing)), events)


def evaluate() -> dict:
    manifest = {f"文具-{number:02}" for number in range(5)}
    demo_cards = ("文具-00", "文具-01", "文具-02", "文具-03", "文具-04",
                  "文具-04", "文档-03", "配件-01")
    # 同一副卡片既可复现全量扫描超时，也可检查清单任务的正常收尾。
    reproduction = {
        "原全量扫描": asdict(inventory(demo_cards, manifest, 6, require_full_audit=True)),
        "清单收尾": asdict(inventory(demo_cards, manifest, 6)),
    }

    cards = [f"{category}-{i:02}" for category in ("文具", "文档", "配件") for i in range(20)]
    rows = []
    budget = 15
    for seed in range(100):
        shuffled = cards.copy()
        Random(seed).shuffle(shuffled)
        # 抽屉标签仅提供办公用品类别，编号仍须打开抽屉核验。
        grouped = sorted(shuffled, key=lambda card: not card.startswith("文具-"))
        for name, order in (("按抽屉顺序", shuffled), ("先查文具类别", grouped)):
            result = inventory(order, manifest, budget)
            rows.append({"seed": seed, "strategy": name, "step": result.step,
                         "confirmed": len(result.confirmed), "all_found": not result.missing,
                         "termination": result.termination})
    summary = {}
    for name in ("按抽屉顺序", "先查文具类别"):
        group = [row for row in rows if row["strategy"] == name]
        summary[name] = {"rounds": len(group), "all_found": sum(row["all_found"] for row in group),
                         "mean_confirmed": mean(row["confirmed"] for row in group),
                         "mean_checks": mean(row["step"] for row in group)}
    return {"reproduction": reproduction, "strategy_budget": budget,
            "strategy_summary": summary, "strategy_runs": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="实验 JSON 文件")
    args = parser.parse_args()
    report = evaluate()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
        file.write("\n")
    print(json.dumps(report["strategy_summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
