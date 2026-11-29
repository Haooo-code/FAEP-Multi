# 数据与复跑说明

| 资源 | 来源与用途 |
|---|---|
| office2.pcd | FAEP 上游示例点云，经 FAEP-Multi 随源码提供 |
| courtyard_natural.pcd | 项目仿真场景，在庭院底图中加入树木和石块采样 |
| collapsed_building.pcd | 项目生成的合成场景 |
| marker_layouts.json | 模拟标记固定坐标，单位为米，前 10 个供 10 目标组使用 |
| evidence/summary_18_runs.json | 3 张地图 × 2 种目标数 × 3 轮汇总，含随机种子及逐轮索引 |
| evidence/runs/ 下的 result.json | 逐轮确认、HALT 原因和各机 FINISH 记录 |
| evidence/courtyard_10_evidence.mp4 | 单独复跑的事件同步演示，不计入 18 轮 |

点云为 PCD，使用 world 坐标系。可在 validation/maps/ 运行 sha256sum -c SHA256SUMS.txt 核对点云。标记位置只供模拟感知和离线评分。测试关闭位置先验，协调器可使用预设标记总数。确认位置与真值在 0.75 米内一对一匹配。

18 轮共确认 216/225 个，11 轮在时限内找齐，7 轮触发 235 秒时限兜底，全部三机进入 FINISH。ROS 进程退出阶段有互斥锁异常。

数据来自仿真，未包含真实航拍数据、个人数据或外部训练权重。
