#!/usr/bin/env bash
set -eo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
workspace="${AIC_WS:-$root/workspace}"
solver="${1:?请提供有权使用的 FAEP 兼容 lkh_tsp_solver ROS 源码目录}"
if [[ ! -r "$solver/package.xml" || ! -r "$solver/include/lkh_tsp_solver/lkh_interface.h" ]]; then
    echo '找不到兼容求解器的 package.xml 或 lkh_interface.h' >&2
    exit 2
fi
source /opt/ros/noetic/setup.bash
command -v nvcc >/dev/null || { echo '请先将 CUDA Toolkit 12.8 的 nvcc 加入 PATH' >&2; exit 3; }
mkdir -p "$workspace"
mkdir "$workspace/src" || { echo '请用 AIC_WS 指定新的构建目录' >&2; exit 4; }
cp -a "$root/src/." "$workspace/src/"
cp -a "$solver" "$workspace/src/faep_planner/utils/lkh_tsp_solver"
cd "$workspace"
catkin_make -j"${AIC_BUILD_JOBS:-2}"
