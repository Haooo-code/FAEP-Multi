"""离线核对无害标记仿真日志的事件完整性，不连接 ROS。"""

from argparse import ArgumentParser
import csv
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2] / "output/marker5_20261126"
ANSI = re.compile(r"\x1b\[[0-9;]*m")
CONFIRMATION = re.compile(r"\[target\] CONFIRMED\b")
STAGE = re.compile(r"\[target\] state=(CANDIDATE|VERIFYING)\b")
POSITION = re.compile(r"\bposition\s*=")


def audit_round(row, root):
    folder = root / row["round"]
    with (folder / "roslaunch.log").open(encoding="utf-8", errors="replace") as log:
        raw = [ANSI.sub("", line) for line in log if "[target]" in line or "target candidate expired" in line]
    excerpt = (folder / "events.txt").read_text(encoding="utf-8", errors="replace")
    raw_confirmations = sum(bool(CONFIRMATION.search(line)) for line in raw)
    stage_events = [line for line in raw if STAGE.search(line)]
    excerpt_confirmations = len(CONFIRMATION.findall(excerpt))
    # 无位置字段时仅统计整轮事件，不能将超时标到某个模拟目标。
    return {
        "round": row["round"],
        "correctly_confirmed": row["correctly_confirmed"],
        "unconfirmed": row["unconfirmed"],
        "raw_confirmation_events": raw_confirmations,
        "excerpt_confirmation_events": excerpt_confirmations,
        "confirmation_event_counts_match": raw_confirmations == excerpt_confirmations,
        "candidate_messages": sum("state=CANDIDATE" in line for line in stage_events),
        "verification_messages": sum("state=VERIFYING" in line for line in stage_events),
        "candidate_timeout_messages": sum("target candidate expired" in line for line in raw),
        "candidate_or_verification_messages_with_position": sum(bool(POSITION.search(line)) for line in stage_events),
    }



def audit_termination(row, root):
    folder = root / row["round"]
    launcher_status = (folder / "run_status.txt").read_text(encoding="utf-8").strip()
    signals = {}
    for name in ("roslaunch.log", "events.txt"):
        with (folder / name).open(encoding="utf-8", errors="replace") as source:
            published = received = 0
            for raw in source:
                line = ANSI.sub("", raw)
                published += "[coord]" in line and "HALT:" in line
                received += "HALT received" in line
        signals[name] = {"published": published, "received": received}

    raw, excerpt = signals["roslaunch.log"], signals["events.txt"]
    recorded_receipts = int(row["halt_received"])
    consistent = (launcher_status == row["status"] and raw == excerpt
                  and raw["received"] == recorded_receipts)
    if not consistent:
        classification = "记录不一致，需人工核查"
    elif launcher_status == "timeout":
        classification = ("外部时限结束，已记录收尾信号" if any(raw.values())
                          else "外部时限结束，两类日志均无收尾信号")
    else:
        classification = ("记录到收尾信号" if any(raw.values())
                          else "标为收尾，但日志无收尾信号")

    correct, configured = int(row["correctly_confirmed"]), int(row["configured"])
    return {
        "round": row["round"],
        "classification": classification,
        "launcher_status": launcher_status,
        "all_markers_confirmed": correct == configured,
        "confirmed": correct,
        "configured": configured,
        "signals": signals,
        "summary_halt_received": recorded_receipts,
        "records_agree": consistent,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="本批仿真的归档目录")
    parser.add_argument("--include-timeouts", action="store_true", help="同时核查超时轮在停止前留下的事件")
    parser.add_argument("--termination-report", action="store_true", help="向标准输出打印收尾核查 JSON")
    args = parser.parse_args()
    root = args.root
    statuses = {"halt", "timeout"} if args.include_timeouts else {"halt"}
    if args.termination_report:
        statuses = {"halt", "timeout"}
    with (root / "results.csv").open(encoding="utf-8-sig", newline="") as source:
        audit = audit_termination if args.termination_report else audit_round
        rows = [audit(row, root) for row in csv.DictReader(source) if row["status"] in statuses]
    if not rows:
        raise SystemExit("没有符合条件的可核查轮次")
    if args.termination_report:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    out = root / "log_audit.csv"
    with out.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"已核查 {len(rows)} 轮，{out.name}")


if __name__ == "__main__":
    main()
