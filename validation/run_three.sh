#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/.."
source "${AIC_WS:-$PWD/workspace}/devel/setup.bash"
export ROS_PACKAGE_PATH="$PWD/src/faep_planner:$PWD/src/uav_simulator:$ROS_PACKAGE_PATH"
trial="${1:-three_maps_$(date +%Y%m%d_%H%M%S)}"
# 每轮串行运行，避免资源争用影响结束时间。
python3 validation/validate_markers.py collapsed_building 11633 "$trial"
python3 validation/validate_markers.py office2 11631 "$trial"
python3 validation/validate_markers.py courtyard_natural 11632 "$trial"
