#!/usr/bin/env python3
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import mean

from summarize_density import SCENE_NAMES, read_round


def summarize_rows(rows):
    targets = sum(row["target_count"] for row in rows)
    confirmed = sum(row["confirmed"] for row in rows)
    # 单独统计找齐的完成耗时，避免把触发超时的轮次视为正常完成。
    finish_times = [row["halt_s"] for row in rows
                    if row["missed"] == 0 and row["status"] == "automatic_halt"
                    and row["halt_s"] is not None]
    return dict(
        runs=len(rows), confirmed=confirmed, targets=targets, recall=confirmed / targets,
        miss_rate=(targets - confirmed) / targets, fully_found=sum(row["missed"] == 0 for row in rows),
        global_timeouts=sum(row["status"] == "deadline_halt" for row in rows),
        external_timeouts=sum(row["status"] == "watchdog_timeout" for row in rows),
        all_three_finish=sum(row["halt_acks"] == row["finish_count"] == 3 for row in rows),
        unmatched_confirmations=sum(row["unmatched_confirmations"] for row in rows),
        process_shutdown_mutex_error_runs=sum(row["shutdown_mutex_errors"] > 0 for row in rows),
        missed_no_detection=sum(row["undetected"] for row in rows),
        missed_after_detection=sum(row["detected_but_unconfirmed"] for row in rows),
        full_success_halt_mean_s=round(mean(finish_times), 3) if finish_times else None,
        full_success_halt_range_s=[min(finish_times), max(finish_times)] if finish_times else None,
        statuses=dict(Counter(row["status"] for row in rows)))


def compile_report(runs_dir, first_trial, repeat_trial):
    rows = []
    groups = {}
    variant_rows = {}
    for count in (10, 15):
        for scene in SCENE_NAMES:
            group = []
            first_truth = None
            first_map = None
            for repeat, offset in enumerate((0, 100000, 200000), 1):
                root = runs_dir / first_trial if repeat == 1 else runs_dir / repeat_trial / f"round{repeat}"
                case = root / str(count) / scene
                result, row = read_round(case)
                if result["status"] in ("startup_failed", "launch_exited"):
                    raise ValueError(f"启动失败或仿真进程退出，需要补跑 {case}")
                if (row["scene"], row["target_count"], row["deadline_s"], row["match_radius_m"]
                    ) != (scene, count, 235.0, 0.75) or not result["known_count"]:
                    raise ValueError(f"配置不一致 {case}")
                if repeat == 1:
                    first_truth, first_map = result["truth"], result["map_sha256"]
                elif (result["truth"], result["map_sha256"]) != (first_truth, first_map):
                    raise ValueError(f"落点或地图发生变化 {case}")
                seeds = [offset + i * 7919 for i in (1, 2, 3)]
                if repeat > 1 and result["sensing_random_seeds"] != seeds:
                    raise ValueError(f"随机种子不一致 {case}")
                row.update(round=repeat, sensing_random_seeds=seeds, map_sha256=first_map,
                           results_file=str((case / "result.json").relative_to(runs_dir)))
                rows.append(row)
                group.append(row)
            variant_rows[f"{scene}/{count}"] = dict(
                summarize_rows(group), confirmed_each_run=[row["confirmed"] for row in group],
                halt_times_s=[row["halt_s"] for row in group])
        groups[str(count)] = summarize_rows([row for row in rows if row["target_count"] == count])
    return dict(total=summarize_rows(rows), by_target_count=groups,
                by_configuration=variant_rows, rounds=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("first_trial")
    parser.add_argument("repeat_trial")
    args = parser.parse_args()
    runs = Path(__file__).resolve().parent / "runs"
    report = compile_report(runs, args.first_trial, args.repeat_trial)
    path = runs / args.repeat_trial / "summary_18_runs.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(path)
