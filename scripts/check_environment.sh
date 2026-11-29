#!/usr/bin/env bash
set -eo pipefail
[[ "$(uname -m)" == x86_64 ]] || { echo '核心程序包要求 Linux x86_64' >&2; exit 1; }
source /opt/ros/noetic/setup.bash
for command in rosrun roslaunch rospack python3; do
    command -v "$command"
done
printf '\nROS=%s\n' "${ROS_DISTRO:-未知}"
python3 -c 'import rospy, cv_bridge; print("rospy / cv_bridge 已安装")'
if command -v nvcc >/dev/null; then nvcc --version | tail -n 2; fi
