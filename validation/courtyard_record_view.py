import sys
import csv
import os
import json
import time
from collections import deque
from threading import Lock
import yaml
import rospy
from nav_msgs.msg import Odometry
from sensor_msgs.msg import PointCloud2
from sensor_msgs import point_cloud2
from visualization_msgs.msg import Marker, MarkerArray
from coord_msgs.msg import TargetDetection, TargetStatus

if len(sys.argv) == 3:
    with open(sys.argv[1]) as f:
        config = yaml.safe_load(f)
    vm = config["Visualization Manager"]
    displays = vm["Displays"]
    cloud = next(d for d in displays if d.get("Topic") == "/map_generator/global_cloud")
    cloud.update(Enabled=True, Value=True, Topic="/recording/cloud", Name="Courtyard",
                 **{"Color Transformer": "AxisColor", "Size (Pixels)": 2})
    kept = [cloud]
    for d in displays:
        topic = d.get("Marker Topic", "")
        if topic in ("/target/marker", "/multi_trails"):
            kept.append(d)
        elif topic.endswith("/odom_visualization/robot"):
            d["Marker Topic"] = "/recording/robot" + topic[6]
            kept.append(d)
    vm["Displays"] = kept
    vm["Views"]["Current"].update(Pitch=0.96, Yaw=-1.12, Distance=43)
    vm["Global Options"]["Background Color"] = "238; 243; 248"
    config["Panels"] = []
    config["Window Geometry"] = {"Height": 720, "Width": 1280, "X": 0, "Y": 0}
    with open(sys.argv[2], "w") as f:
        yaml.safe_dump(config, f)
else:
    rospy.init_node("courtyard_record_view")
    subscriptions = []
    trail_pub = rospy.Publisher("/multi_trails", MarkerArray, queue_size=2, latch=True)
    lock = Lock()
    trails = {i: deque(maxlen=6000) for i in range(1, 4)}
    colors = [(0.08, 0.30, 0.87), (0.99, 0.42, 0.02), (0.05, 0.57, 0.22)]
    csv_file = open(os.environ["AIC_RECORDING_ODOM"], "w", newline="", buffering=1)
    writer = csv.writer(csv_file)
    writer.writerow(["stamp", "drone", "x", "y", "z"])
    event_file = open(os.environ["AIC_RECORDING_EVENTS"], "w", buffering=1) if "AIC_RECORDING_EVENTS" in os.environ else None
    def event(msg, kind):
        received = time.time()
        p = msg.position if kind == "detection" else msg.estimated_position
        item = dict(time=received, kind=kind, drone=msg.source_id, xyz=[p.x,p.y,p.z],
                    confidence=msg.confidence)
        if kind == "status":
            item.update(state=msg.state, reason=msg.message)
        with lock:
            event_file.write(json.dumps(item) + "\n")
    if event_file:
        subscriptions += [
            rospy.Subscriber("/target/detection", TargetDetection, lambda m: event(m,"detection"), queue_size=256),
            rospy.Subscriber("/target/status", TargetStatus, lambda m: event(m,"status"), queue_size=64)]

    def odometry(drone):
        def record(msg):
            p = msg.pose.pose.position
            with lock:
                writer.writerow([msg.header.stamp.to_sec(), drone, p.x, p.y, p.z])
                track = trails[drone]
                if not track or sum((a-b)**2 for a, b in zip((p.x, p.y, p.z),
                                    (track[-1].x, track[-1].y, track[-1].z))) >= 0.12**2:
                    track.append(p)
        return record

    def publish_trails(_event):
        # 直接描绘里程计的三维位置，保留高度变化。
        markers = []
        with lock:
            for drone, points in trails.items():
                marker = Marker()
                marker.header.frame_id = "world"
                marker.ns = "trails"
                marker.id = drone
                marker.type = Marker.LINE_STRIP
                marker.pose.orientation.w = 1
                marker.scale.x = 0.07
                marker.color.r, marker.color.g, marker.color.b = colors[drone - 1]
                marker.color.a = 1
                marker.points = list(points)
                markers.append(marker)
        trail_pub.publish(MarkerArray(markers=markers))

    def relay(src, dest, cls):
        pub = rospy.Publisher(dest, cls, queue_size=2, latch=True)
        def forward(msg):
            # 录制用消息统一坐标系名称，原始话题继续供仿真使用。
            msg.header.frame_id = "world"
            msg.header.stamp = rospy.Time(0)
            pub.publish(msg)
        subscriptions.append(rospy.Subscriber(src, cls, forward, queue_size=2))

    cloud_pub = rospy.Publisher("/recording/cloud", PointCloud2, queue_size=1, latch=True)
    def view_cloud(msg):
        if cloud_pub.get_num_connections() == 0:
            return
        msg.header.frame_id = "world"
        msg.header.stamp = rospy.Time(0)
        points = [xyz for xyz in point_cloud2.read_points(msg, ("x", "y", "z"), skip_nans=True)
                  if xyz[2] > 0.2]
        cloud_pub.publish(point_cloud2.create_cloud_xyz32(msg.header, points))
        cloud_sub.unregister()
    cloud_sub = rospy.Subscriber("/map_generator/global_cloud", PointCloud2, view_cloud, queue_size=1)
    for i in range(1, 4):
        relay(f"/drone{i}/odom_visualization/robot", f"/recording/robot{i}", Marker)
        subscriptions.append(rospy.Subscriber(f"/drone{i}/state_ukf/odom", Odometry,
                                              odometry(i), queue_size=20))
    timer = rospy.Timer(rospy.Duration(0.2), publish_trails)
    rospy.spin()
