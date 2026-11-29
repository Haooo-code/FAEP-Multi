#!/usr/bin/env python3
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import time
import xml.etree.ElementTree as ET

import rosgraph
import rospy
from coord_msgs.msg import FrontierSnapshot, TargetDetection, TargetStatus
from geometry_msgs.msg import PoseStamped
from rosgraph_msgs.msg import Log
from sensor_msgs.msg import PointCloud2
from std_msgs.msg import Bool


ROOT = Path(__file__).resolve().parent
SCENES = {
    "office2": (-10.4, 10.4, -9.9, 9.9, (-7.5, -3.5, 4.5, -3.5, -3.5, 6.5),
                ((1, 3, 1), (5, 5, 1), (-4, 5, 1), (-5, -4, 1), (4, 0, 1))),
    "courtyard_natural": (-13.8, 13.8, -12.8, 12.8, (-9, -4, 9, -4, 0, 6),
                          ((-8, -2, 1), (6, -2, 1), (-6, 5, 1), (7, 5, 1), (0, 2, 1))),
    "collapsed_building": (-11.5, 11.5, -9.5, 7.5, (-10.5, -5.4, 9.8, -6.2, 0, 6.5),
                           ((-6, 3.5, 1), (-5, -5.2, 1), (0, 4, 1), (3.6, -3, 1), (10, -3.8, 1))),
}


def position(point):
    return (point.x, point.y, point.z)


def score(events, truth, radius=0.75):
    # 一对一匹配，优先匹配最多的真值；重复确认不能增加召回率。
    edges = [sorted((math.dist(event["position"], marker), i)
                    for i, marker in enumerate(truth)
                    if math.dist(event["position"], marker) <= radius)
             for event in events]
    assignments = {}

    def augment(event_id, visited):
        for distance, marker_id in edges[event_id]:
            if marker_id in visited:
                continue
            visited.add(marker_id)
            if marker_id not in assignments or augment(assignments[marker_id][0], visited):
                assignments[marker_id] = (event_id, distance)
                return True
        return False

    for event_id in range(len(events)):
        augment(event_id, set())
    return assignments


def wait_for(predicate, seconds, process):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and process.poll() is None:
        if predicate():
            return True
        time.sleep(0.1)
    return bool(predicate())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scene", choices=SCENES)
    parser.add_argument("port", type=int)
    parser.add_argument("trial")
    parser.add_argument("--deadline", default=235.0, type=float)
    parser.add_argument("--count", default=5, type=int, choices=(5, 10, 15))
    parser.add_argument("--known-count", action="store_true")
    parser.add_argument("--seed-offset", default=0, type=int)
    args = parser.parse_args()
    if not 0 <= args.seed_offset <= 2**31 - 1 - 3 * 7919:
        parser.error("检测随机种子超出 ROS 整数范围")
    xmin, xmax, ymin, ymax, starts, markers = SCENES[args.scene]
    if args.count != 5:
        markers = json.loads((ROOT / "marker_layouts.json").read_text())[args.scene][:args.count]
    out = ROOT / "runs" / args.trial / args.scene
    out.mkdir(parents=True)
    os.environ.update(ROS_MASTER_URI=f"http://127.0.0.1:{args.port}", ROS_IP="127.0.0.1",
                      ROS_HOME=str(out / "ros_home"), ROS_LOG_DIR=str(out / "ros_logs"),
                      PYTHONUNBUFFERED="1")
    os.environ.pop("ROS_HOSTNAME", None)
    if rosgraph.is_master_online():
        raise RuntimeError("测试端口已有 ROS master")
    pcd = ROOT / "maps" / f"{args.scene}.pcd"
    launch = ET.Element("launch")
    include = ET.SubElement(launch, "include", file=str(
        ROOT.parent / "src/faep_planner/exploration_manager/launch/multi/multi_bringup.launch"))
    launch_args = dict(use_coord="true", partition_mode="true", map_file=str(pcd),
                       box_x_min=xmin, box_x_max=xmax, box_y_min=ymin, box_y_max=ymax,
                       box_z_min=-0.1, box_z_max=2.0, target_search_enabled="true",
                       multi_target_mode="true", target_prior_enabled="false",
                       target_present="true", target_stop_on_confirm="false",
                       expected_marker_count=args.count if args.known_count else 0,
                       global_timeout=args.deadline,
                       target_positions=";".join(",".join(map(str, xyz)) for xyz in markers))
    if args.count > 5:
        # 体素地图覆盖三张图的任务边界并保留余量，同时控制两轮并发的内存。
        launch_args.update(map_size_x=38.0, map_size_y=36.0, map_size_z=8.0)
    for i, z in enumerate((1.0, 1.4, 1.8), 1):
        launch_args.update({f"d{i}_x": starts[(i - 1) * 2], f"d{i}_y": starts[i * 2 - 1], f"d{i}_z": z})
    for name, value in launch_args.items():
        ET.SubElement(include, "arg", name=name, value=str(value))
    seed_params = {}
    for i in range(1, 4):
        ET.SubElement(launch, "param", name=f"/drone{i}/exploration_node/exploration/tsp_dir",
                      value=str(out / "tsp" / f"drone{i}"))
        name = f"/drone{i}/target_perception_sim/target_perception_sim/sensing/random_seed"
        seed_params[name] = args.seed_offset + i * 7919
        ET.SubElement(launch, "param", name=name, type="int", value=str(seed_params[name]))
    launch_path = out / "trial.launch"
    ET.ElementTree(launch).write(str(launch_path))

    observed = dict(cloud_points=0, states={}, finish_after_halt={}, confirmations=[], halt=None,
                    earliest_detection=[None] * len(markers), checks=[], started=None,
                    reason=None, receipts={})

    def clock():
        started = observed["started"]
        return round(time.monotonic() - started, 3) if started is not None else None

    def on_snapshot(msg):
        observed["states"][msg.drone_id] = msg.state
        if msg.state == 1 and observed["halt"] is not None:
            observed["finish_after_halt"].setdefault(msg.drone_id, clock())

    def on_target(msg):
        if observed["started"] is None:
            return
        if msg.state == TargetStatus.CONFIRMED and not msg.message.startswith("search ended"):
            observed["confirmations"].append(dict(time=clock(), source=msg.source_id,
                                                  confidence=msg.confidence,
                                                  position=position(msg.estimated_position),
                                                  reason=msg.message))

    def on_detection(msg):
        if observed["started"] is None:
            return
        estimate = position(msg.position)
        for i, marker in enumerate(markers):
            if observed["earliest_detection"][i] is None and math.dist(estimate, marker) <= 0.75:
                observed["earliest_detection"][i] = clock()

    def on_halt(msg):
        if msg.data and observed["halt"] is None:
            observed["halt"] = clock()

    def on_log(msg):
        if "HALT:" in msg.msg and msg.name.endswith("faep_coordinator"):
            observed["reason"] = msg.msg.split("HALT:", 1)[1].strip(" =")
        if "HALT received:" in msg.msg:
            match = re.search(r"/drone([123])/", msg.name)
            if match:
                observed["receipts"].setdefault(int(match[1]), clock())

    def on_cloud(msg):
        observed["cloud_points"] = msg.width * msg.height

    with (out / "roslaunch.log").open("wb") as log:
        begin = time.monotonic()
        process = subprocess.Popen(["roslaunch", "--port", str(args.port), str(launch_path)],
                                   stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        result = "startup_failed"
        try:
            if not wait_for(rosgraph.is_master_online, 30, process):
                raise RuntimeError("ROS master 未就绪")
            rospy.init_node("aic_validation", disable_signals=True)
            subscribers = [rospy.Subscriber("/coord/halt", Bool, on_halt),
                           rospy.Subscriber("/target/status", TargetStatus, on_target),
                           rospy.Subscriber("/target/detection", TargetDetection, on_detection),
                           rospy.Subscriber("/map_generator/global_cloud", PointCloud2, on_cloud),
                           rospy.Subscriber("/rosout_agg", Log, on_log)]
            start = rospy.Publisher("/coord/start", Bool, queue_size=1)
            goals = []
            for drone in range(1, 4):
                subscribers.append(rospy.Subscriber(f"/drone{drone}/coord/frontier_snapshot",
                                                    FrontierSnapshot, on_snapshot))
                goals.append(rospy.Publisher(f"/drone{drone}/move_base_simple/goal",
                                             PoseStamped, queue_size=1))
            def ready():
                return (observed["cloud_points"] > 0 and len(observed["states"]) == 3 and
                        len(re.findall(b"from INIT to WAIT_TRIGGER", (out / "roslaunch.log").read_bytes())) >= 3 and
                        start.get_num_connections() > 0 and all(goal.get_num_connections() for goal in goals))

            if not wait_for(ready, 55, process):
                raise RuntimeError("地图或三机未进入待触发状态")
            actual_limit = rospy.get_param("/faep_coordinator/global_timeout")
            if actual_limit != args.deadline:
                raise RuntimeError(f"协调器时限不一致：{actual_limit}")
            if any(rospy.get_param(name) != seed for name, seed in seed_params.items()):
                raise RuntimeError("模拟感知节点随机种子不一致")
            recording_ready = os.environ.get("AIC_RECORDING_READY")
            if recording_ready and not wait_for(lambda: Path(recording_ready).is_file(), 35, process):
                raise RuntimeError("录制窗口未就绪")
            observed["started"] = time.monotonic()
            start.publish(Bool(data=True))
            goal_msg = PoseStamped()
            goal_msg.header.stamp = rospy.Time.now()
            goal_msg.header.frame_id = "world"
            goal_msg.pose.position.z = 1
            goal_msg.pose.orientation.w = 1
            time.sleep(0.2)
            for goal in goals:
                goal.publish(goal_msg)
            print(f"{args.scene} 已触发，地图点数 {observed['cloud_points']}", flush=True)
            def complete():
                return (observed["halt"] is not None and len(observed["finish_after_halt"]) == 3 and
                        observed["reason"] is not None and len(observed["receipts"]) == 3)
            if wait_for(complete, args.deadline + 12, process):
                reason = observed["reason"]
                if reason == "global timeout":
                    result = "deadline_halt"
                elif "timeout" in reason or reason.startswith("stagnation"):
                    result = "recovery_halt"
                else:
                    result = "automatic_halt"
                if recording_ready:
                    time.sleep(5)
            elif process.poll() is not None:
                result = "launch_exited"
            elif observed["halt"] is None:
                result = "watchdog_timeout"
            else:
                result = "incomplete_halt"
        except Exception as exc:
            observed["checks"].append(str(exc))
        finally:
            elapsed = clock()
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGINT)
                try:
                    process.wait(timeout=18)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGTERM)
                    process.wait(timeout=10)
            launch_exit = process.returncode
            rospy.signal_shutdown("验证结束")

    matches = score(observed["confirmations"], markers)
    misses = [i + 1 for i in range(len(markers)) if i not in matches]
    observed.pop("started")
    report = dict(scene=args.scene, trial=args.trial, status=result, truth=markers,
                  known_count=args.known_count, marker_count=len(markers),
                  seed_offset=args.seed_offset, sensing_random_seeds=list(seed_params.values()),
                  matching_radius_m=0.75, matched=len(matches), missed=len(misses), misses=misses,
                  unmatched_confirmations=len(observed["confirmations"]) - len(matches),
                  matched_events={i + 1: value for i, value in matches.items()},
                  recall=len(matches) / len(markers), miss_rate=len(misses) / len(markers),
                  map_sha256=hashlib.sha256(pcd.read_bytes()).hexdigest(), deadline_s=args.deadline,
                  mission_end_s=elapsed, launch_exit=launch_exit,
                  launch_to_exit_s=round(time.monotonic() - begin, 3), **observed)
    (out / "result.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{args.scene} {result}，确认 {len(matches)}/{len(markers)}，HALT {report['halt']} 秒", flush=True)


if __name__ == "__main__":
    main()
