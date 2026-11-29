#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/.."
source "${AIC_WS:-$PWD/workspace}/devel/setup.bash"
export ROS_PACKAGE_PATH="$PWD/src/faep_planner:$PWD/src/uav_simulator:$ROS_PACKAGE_PATH"
trial="${1:-density_repeats_$(date +%Y%m%d_%H%M%S)}"

run_case() {
    local scene="$1" count="$2" round="$3" seed_offset="$4" port="$5"
    python3 validation/validate_markers.py "$scene" "$port" "$trial/$round/$count" \
        --count "$count" --known-count --seed-offset "$seed_offset"
}

# 保持最多两个同时运行的仿真，避免路径求解和 GPU 资源出现过多争用。
(
    run_case collapsed_building 10 round2 100000 11651
    run_case office2 10 round2 100000 11651
    run_case courtyard_natural 15 round2 100000 11651
    run_case collapsed_building 15 round3 200000 11651
    run_case office2 15 round3 200000 11651
    run_case courtyard_natural 10 round3 200000 11651
) &
lane_a=$!
(
    sleep 8
    run_case collapsed_building 15 round2 100000 11652
    run_case office2 15 round2 100000 11652
    run_case courtyard_natural 10 round2 100000 11652
    run_case collapsed_building 10 round3 200000 11652
    run_case office2 10 round3 200000 11652
    run_case courtyard_natural 15 round3 200000 11652
) &
lane_b=$!
result=0
wait "$lane_a" || result=1
wait "$lane_b" || result=1
exit "$result"
