#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/.."
source "${AIC_WS:-$PWD/workspace}/devel/setup.bash"
export ROS_PACKAGE_PATH="$PWD/src/faep_planner:$PWD/src/uav_simulator:$ROS_PACKAGE_PATH"
export ROS_MASTER_URI=http://127.0.0.1:11657 ROS_IP=127.0.0.1 DISPLAY=:97
export LIBGL_ALWAYS_SOFTWARE=1 DISABLE_ROS1_EOL_WARNINGS=1
trial="courtyard_evidence_$(date +%Y%m%d_%H%M%S)"
out="$PWD/validation/runs/$trial"
mkdir -p "$out"
export ROS_HOME="$out/ros_home" ROS_LOG_DIR="$out/ros_logs"
export AIC_RECORDING_READY="$out/recording_ready"
export AIC_RECORDING_ODOM="$out/odometry_xyz.csv"
export AIC_RECORDING_EVENTS="$out/marker_events.jsonl"
cleanup() {
    for pid in "${ffmpeg_pid:-}" "${rviz_pid:-}" "${trail_pid:-}" "${view_pid:-}" "${sim_pid:-}" "${x_pid:-}"; do
        if [ -n "$pid" ]; then kill "$pid" 2>/dev/null || true; fi
    done
}
trap cleanup EXIT
Xvfb "$DISPLAY" -screen 0 1280x720x24 -nolisten tcp >"$out/xvfb.log" 2>&1 &
x_pid=$!
sleep 1
kill -0 "$x_pid"
python3 validation/validate_markers.py courtyard_natural 11657 "$trial" --count 10 --known-count >"$out/run.log" 2>&1 &
sim_pid=$!
for _ in $(seq 1 60); do
    if rosparam list >/dev/null 2>&1; then break; fi
    kill -0 "$sim_pid"
    sleep 1
done
python3 validation/courtyard_record_view.py src/faep_planner/plan_manage/config/target_search.rviz "$out/view.rviz"
python3 validation/courtyard_record_view.py >"$out/view.log" 2>&1 &
view_pid=$!
rviz -d "$out/view.rviz" >"$out/rviz.log" 2>&1 &
rviz_pid=$!
for _ in $(seq 1 20); do
    if xdotool search --onlyvisible --class rviz >"$out/window.txt" 2>/dev/null; then break; fi
    kill -0 "$rviz_pid"
    sleep 1
done
wid=$(head -n1 "$out/window.txt")
xdotool windowmove "$wid" 0 0 windowsize "$wid" 1280 720
sleep 2
date +%s.%N >"$out/video_start_epoch.txt"
ffmpeg -nostdin -loglevel warning -f x11grab -framerate 15 -video_size 1280x720 -draw_mouse 0 -i "$DISPLAY.0" \
    -c:v libx264 -threads 3 -preset ultrafast -crf 20 -pix_fmt yuv420p -movflags +faststart \
    "$out/courtyard_10_markers.mp4" >"$out/ffmpeg.log" 2>&1 &
ffmpeg_pid=$!
sleep 2
kill -0 "$ffmpeg_pid"
touch "$AIC_RECORDING_READY"
wait "$sim_pid"
sim_pid=
kill -INT "$ffmpeg_pid"
wait "$ffmpeg_pid" || true
ffmpeg_pid=
ffprobe -v error -show_entries stream=codec_name,width,height,duration -of compact "$out/courtyard_10_markers.mp4"
printf '%s\n' "$out"
