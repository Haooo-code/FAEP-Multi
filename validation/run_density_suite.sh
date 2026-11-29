#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/.."
source "${AIC_WS:-$PWD/workspace}/devel/setup.bash"
export ROS_PACKAGE_PATH="$PWD/src/faep_planner:$PWD/src/uav_simulator:$ROS_PACKAGE_PATH"
trial="${1:-density_$(date +%Y%m%d_%H%M%S)}"

# 两个独立的 ROS master，各自串行执行，避免同时启动六个仿真。
(
    python3 validation/validate_markers.py office2 11643 "$trial/10" --count 10 --known-count
    python3 validation/validate_markers.py courtyard_natural 11643 "$trial/10" --count 10 --known-count
    python3 validation/validate_markers.py collapsed_building 11643 "$trial/10" --count 10 --known-count
) &
lane_10=$!
(
    sleep 8
    python3 validation/validate_markers.py courtyard_natural 11644 "$trial/15" --count 15 --known-count
    python3 validation/validate_markers.py office2 11644 "$trial/15" --count 15 --known-count
    python3 validation/validate_markers.py collapsed_building 11644 "$trial/15" --count 15 --known-count
) &
lane_15=$!
result=0
wait "$lane_10" || result=1
wait "$lane_15" || result=1
exit "$result"
