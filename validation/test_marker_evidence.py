#!/usr/bin/env python3
import os
import signal
import subprocess
import time
from pathlib import Path

import rosgraph
import rospy
from coord_msgs.msg import TargetDetection, TargetStatus
from std_msgs.msg import Bool


def wait_until(predicate, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError("等待仿真证据或收尾信号超时")


def main():
    output = Path(__file__).resolve().parent / "runs" / "marker_evidence_regression"
    output.mkdir(parents=True, exist_ok=True)
    os.environ.update(ROS_MASTER_URI="http://127.0.0.1:11645", ROS_IP="127.0.0.1",
                      ROS_HOME=str(output / "ros_home"), ROS_LOG_DIR=str(output / "ros_logs"))
    os.environ.pop("ROS_HOSTNAME", None)
    if rosgraph.is_master_online():
        raise RuntimeError("回归测试端口已有 ROS master")

    confirmations = []
    received_halt = []
    summary = []

    def on_status(msg):
        if msg.state == TargetStatus.CONFIRMED:
            if msg.message.startswith("search ended"):
                summary.append(msg)
            else:
                confirmations.append(msg)

    processes = []
    with (output / "roslaunch.log").open("wb") as log:
        def run(command):
            processes.append(subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                                              start_new_session=True))

        try:
            run(["roscore", "-p", "11645"])
            wait_until(rosgraph.is_master_online, 12.0)
            rospy.init_node("marker_evidence_regression", disable_signals=True)
            for key, value in {"target_search_enabled": True, "target/multi_target_mode": True,
                               "target/expected_marker_count": 2, "global_timeout": 10.0}.items():
                rospy.set_param(f"/faep_coordinator/{key}", value)
            status_sub = rospy.Subscriber("/target/status", TargetStatus, on_status)
            halt_sub = rospy.Subscriber("/coord/halt", Bool, lambda msg: received_halt.append(msg.data))
            detection = rospy.Publisher("/target/detection", TargetDetection, queue_size=32)
            start = rospy.Publisher("/coord/start", Bool, queue_size=1)
            run(["rosrun", "coordinator", "faep_coordinator"])
            wait_until(lambda: all(connection.get_num_connections() for connection in
                                   (detection, start, status_sub, halt_sub)), 8.0)
            start.publish(Bool(data=True))
            time.sleep(0.15)

            def observe(x, source, confidence, stamp):
                message = TargetDetection()
                message.header.stamp = stamp
                message.source_id = source
                message.target_class = "marker"
                message.position.x = x
                message.position.z = 1.0
                message.confidence = confidence
                detection.publish(message)

            # 重复发送同一帧不应把待核验标记变为已确认。
            repeated_stamp = rospy.Time.now()
            for _ in range(6):
                observe(-2.0, 1, 0.95, repeated_stamp)
            time.sleep(0.25)
            assert not confirmations

            # 两个标记相距 0.9 米，交错送入独立帧，分别通过单机和多机证据确认。
            for frame in range(4):
                observe(0.0, 1, 0.72, rospy.Time.now())
                if frame < 3:
                    observe(0.9, 2 + (frame % 2), 0.71, rospy.Time.now())
                time.sleep(0.12)
            wait_until(lambda: len(confirmations) == 2 and True in received_halt and summary, 3.0)
            assert sorted(round(msg.estimated_position.x, 1) for msg in confirmations) == [0.0, 0.9]
            assert {msg.message for msg in confirmations} == {
                "cross-view confirmation", "sustained marker evidence"}
            assert "expected marker count reached" in summary[-1].message
            assert summary[-1].source_id > 0
            (output / "passed.txt").write_text("重复帧去重、相邻标记关联、双路径确认与按数量收尾通过\n",
                                               encoding="utf-8")
            print("重复帧去重、相邻标记关联、双路径确认与按数量收尾通过")
        finally:
            for process in reversed(processes):
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGINT)
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGTERM)
                        process.wait(timeout=5)
            rospy.signal_shutdown("回归验证结束")


if __name__ == "__main__":
    main()
