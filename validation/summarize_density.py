#!/usr/bin/env python3
import argparse
import json
from pathlib import Path


SCENE_NAMES = ("office2", "courtyard_natural", "collapsed_building")


def read_round(case_dir):
    result = json.loads((case_dir / "result.json").read_text(encoding="utf-8"))
    log = (case_dir / "roslaunch.log").read_text(encoding="utf-8", errors="replace")
    details = dict(
        scene=result["scene"], target_count=len(result["truth"]), confirmed=result["matched"],
        missed=result["missed"], recall=result["recall"], miss_rate=result["miss_rate"],
        unmatched_confirmations=result["unmatched_confirmations"],
        undetected=sum(result["earliest_detection"][i - 1] is None for i in result["misses"]),
        detected_but_unconfirmed=sum(result["earliest_detection"][i - 1] is not None
                                     for i in result["misses"]),
        matched_legacy_five=sum(int(i) <= 5 for i in result["matched_events"]),
        status=result["status"], reason=result["reason"], halt_s=result["halt"],
        deadline_s=result["deadline_s"], halt_acks=len(result["receipts"]),
        finish_count=len(result["finish_after_halt"]),
        last_finish_s=max(result["finish_after_halt"].values(), default=None),
        last_confirm_s=max((x["time"] for x in result["confirmations"]), default=None),
        launch_exit_s=result["launch_to_exit_s"], launch_exit_code=result["launch_exit"],
        shutdown_mutex_errors=log.count("mutex lock failed"),
        match_radius_m=result["matching_radius_m"])
    return result, details


def summarize(run_root):
    rows = []
    for count in (10, 15):
        for scene in SCENE_NAMES:
            case_dir = run_root / str(count) / scene
            _, details = read_round(case_dir)
            details["results_file"] = str((case_dir / "result.json").relative_to(run_root))
            rows.append(details)

    groups = {}
    for count in (10, 15):
        group = [row for row in rows if row["target_count"] == count]
        hits = sum(row["confirmed"] for row in group)
        total = sum(row["target_count"] for row in group)
        groups[count] = dict(confirmed=hits, targets=total, recall=hits / total,
                             miss_rate=(total - hits) / total,
                             all_targets_rounds=sum(row["missed"] == 0 for row in group),
                             global_timeout_rounds=sum(row["status"] == "deadline_halt" for row in group),
                             all_drones_finished_rounds=sum(row["finish_count"] == 3 for row in group))
    return dict(groups=groups, rounds=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("trial")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent / "runs" / args.trial
    report = summarize(root)
    (root / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
