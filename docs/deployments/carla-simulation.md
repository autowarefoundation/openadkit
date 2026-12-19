# CARLA Simulation

The full Autoware stack, from sensing to control, in closed loop with CARLA
0.9.16.

![CARLA Simulation runs sensing-perception, localization-mapping, planning, control, vehicle-system, simulator, CARLA and visualizer, which talk over ROS 2](../assets/images/deployment-carla-simulation-light.svg#only-light)
![CARLA Simulation runs sensing-perception, localization-mapping, planning, control, vehicle-system, simulator, CARLA and visualizer, which talk over ROS 2](../assets/images/deployment-carla-simulation-dark.svg#only-dark)

You need an amd64 host and an NVIDIA GPU with 8 GB of memory or more; 16 GB is
recommended. The deployment runs on Humble only.

```bash
openadkit setup --gpu
openadkit run carla-simulation
```

`run` returns once CARLA has loaded its Town01 map, and fails if that takes
longer than `CARLA_LOAD_TIMEOUT`, 180 seconds by default. Autoware can take a
little longer, so wait for **AUTO** to become available. [Open the
visualizer](../getting-started/index.md#open-the-visualizer), set a goal with
**2D Goal Pose** and press **AUTO**.

CARLA renders without a window. The LiDAR, IMU and GNSS are on. The cameras are
in the deployment's `config/sensor_mapping.yaml`, commented out, and need more
GPU memory.

## If It Does Not Drive

- After a failed start, run `openadkit stop` to free the GPU.
- If **AUTO** is unavailable, look at `/system/command_mode/availability` and
  `/diagnostics_graph/status` in `openadkit shell`.
- For the rest, see [Troubleshooting](../getting-started/troubleshooting.md).
