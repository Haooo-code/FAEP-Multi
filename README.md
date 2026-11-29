# FAEP-Multi · AIC 评审交付

三架无人机在点云仿真中协同探索、确认静态模拟标记并统一收尾。源码来自 [提交 2961fb0](https://github.com/Haooo-code/FAEP-Multi/commit/2961fb02490e6e13a494f2e90d47d66f3b36a013)。

| 路径 | 内容 |
|---|---|
| src/ | 公开交付的 ROS 源码与仿真资源 |
| FAEP-Multi-core-ros-noetic-linux-x86_64.tar.gz | 协调器、模拟标记感知节点、ROS 消息及对应源码 |
| scripts/ | 环境检查与完整仿真构建入口 |
| validation/ | 三张地图、固定标记布局、复跑与统计脚本、RViz 录制和事件合成 |
| evidence/ | 18 轮汇总、逐轮结果及自然庭院同轮事件演示 |
| DATA.md | 数据来源、格式、统计口径 |
| LICENSE、NOTICE、docs/THIRD_PARTY_LICENSES.md | 许可、来源和第三方依赖清单 |

## 运行已编译的核心节点

环境为 Linux x86_64、Ubuntu 20.04、ROS Noetic、Python 3.8、OpenCV 4.2。Windows 可在对应的 WSL2 环境运行。安装 ROS Noetic 后，在解压目录执行：

~~~bash
sudo apt install ros-noetic-ros-base ros-noetic-cv-bridge python3-yaml python3-numpy
bash scripts/check_environment.sh
tar -xzf FAEP-Multi-core-ros-noetic-linux-x86_64.tar.gz
source core_runtime/setup.bash
python3 validation/test_marker_evidence.py
~~~

回归脚本用 11645 端口启动隔离的 ROS master，验证重复帧过滤、相邻标记区分、单机连续观测、多机交叉确认及达成数量后的 HALT。核心节点可通过 rosrun coordinator faep_coordinator 和 rosrun target_search target_perception_sim 启动。感知节点需 remap sensor_pose 和 depth 到相机话题。它发布 /target/detection，协调器发布 /target/status、/target/marker 和 /coord/halt。

## 构建并运行完整三机仿真

完整仿真使用 ROS Noetic Desktop Full、catkin、CMake、Eigen、PCL、OpenCV、Armadillo、NLopt。原配置用 CUDA Toolkit 12.8 和 sm_120 渲染深度图，验证机为 NVIDIA RTX 5060 Laptop GPU。其他 GPU 需按设备修改 src/uav_simulator/local_sensing/CMakeLists.txt 的架构设置并重新验证。

~~~bash
sudo apt install ros-noetic-desktop-full ros-noetic-tf ros-noetic-nodelet \
  ros-noetic-cv-bridge build-essential cmake libeigen3-dev libpcl-dev \
  libopencv-dev libarmadillo-dev libnlopt-dev python3-numpy python3-yaml
# 先安装 NVIDIA 驱动与 CUDA Toolkit 12.8，并将 nvcc 加入 PATH。
bash scripts/build_full.sh /path/to/authorized/lkh_tsp_solver
source workspace/devel/setup.bash
python3 validation/validate_markers.py courtyard_natural 11661 courtyard_demo --count 10 --known-count
~~~

构建完整仿真需提供有权使用的 FAEP 适配 lkh_tsp_solver ROS 源码包，目录内应有 package.xml 和 include/lkh_tsp_solver/lkh_interface.h。原作者的独立 LKH 压缩包不能直接代替该 ROS 适配包。核心程序包和回归测试无需 LKH。第三方 LKH 源码和库不随此评审版本分发。

## 复跑、统计与录制

在包根目录依次运行：

~~~bash
bash validation/run_density_suite.sh density_first
bash validation/run_density_repeats.sh density_repeats
python3 validation/summarize_density_repeats.py density_first density_repeats
~~~

结果在 validation/runs/ 下。若构建目录另有指定，先设置 export AIC_WS=/path/to/workspace。三轮沿用固定落点并改变模拟检测随机种子，每轮可能需要约 4 分钟。

录制还需要 RViz、Xvfb、xdotool、FFmpeg 和 Noto Sans CJK。先执行 bash validation/record_courtyard.sh，再将其输出目录传给 python3 validation/compose_courtyard_evidence.py，即可把同一轮事件合成到侧栏。

ROS、CUDA、系统库及完整调试日志需由运行环境自行提供。包内保留项目许可和第三方说明。历史 NOTICE 对原仓库中随附组件的描述，不代表本包重新授权该组件。
