# Safety Island Simulation

Planning Simulation, with the vehicle controlled by the [Autoware Safety
Island](https://autowarefoundation.github.io/autoware-safety-island/) instead of
Autoware's own trajectory follower.

![Safety Island Simulation runs localization-mapping, planning, control, vehicle-system, simulator, Safety Island and visualizer, which talk over ROS 2](../assets/images/deployment-safety-island-simulation-light.svg#only-light)
![Safety Island Simulation runs localization-mapping, planning, control, vehicle-system, simulator, Safety Island and visualizer, which talk over ROS 2](../assets/images/deployment-safety-island-simulation-dark.svg#only-dark)

```bash
openadkit run safety-island-simulation
```

Then [drive it in RViz](../getting-started/index.md#drive), or add `--verify` to
drive a route to its goal.

## What Is Different

In a vehicle, the Safety Island runs on a real-time operating system and
hardware of its own. Here its FreeRTOS build runs in a container, on a ROS
domain of its own:

| Service | What it runs |
|---------|--------------|
| `safety-island` | The Safety Island's control, on ROS domain 2 |
| `safety-island-bridge` | [`domain_bridge`](https://github.com/ros2/domain_bridge), which carries the topics between it and Autoware, on domain 1 |

Autoware's trajectory follower is off. `run` returns only when the control
command comes from the Safety Island alone.

## Messages You Can Ignore

- `run` warns that a config override adds `autoware-safety-island.yaml`. That
  file is meant to be new: Autoware's diagnostics without the trajectory
  follower's.
- `safety-island` logs `Waiting for ... data` until you set the initial pose.
