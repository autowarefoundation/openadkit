# Planning Simulation

Set a goal on a sample map, and Autoware plans a route and drives it in the
built-in simulator.

![Planning Simulation runs localization-mapping, planning, control, vehicle-system, simulator and visualizer, which talk over ROS 2](../assets/images/deployment-planning-simulation-light.svg#only-light)
![Planning Simulation runs localization-mapping, planning, control, vehicle-system, simulator and visualizer, which talk over ROS 2](../assets/images/deployment-planning-simulation-dark.svg#only-dark)

```bash
openadkit run planning-simulation
```

Then [drive it in RViz](../getting-started/index.md#drive), or let `openadkit
run planning-simulation --verify` drive a route to its goal.

To use your own map, see [Settings and
Data](../getting-started/configuration.md#use-your-own). The sample map is
Copyright 2020 TIER IV, Inc. and is for demonstration only.

## GPU Mode {: #gpu-mode }

!!! warning "Experimental"
    The GPU mode may change in a minor release.

```bash
openadkit run planning-simulation --gpu
```

With an NVIDIA GPU on amd64, `--gpu` plans with the Diffusion Planner of
[Autoware
2.0](https://autowarefoundation.github.io/autoware-documentation/main/design/autoware-architecture-v2/)
instead of the rule-based planner. The rest of the stack is the same.

- The planner used about 0.8 GB of GPU memory in a measured run.
- The first start takes longer: it downloads the model and optimizes it for your
  GPU.
- The planner can stop up to about 2 m before the goal, so the route does not
  count as arrived and `--verify` fails on the sample route
  ([autoware_universe#13603](https://github.com/autowarefoundation/autoware_universe/issues/13603)).
