# Deployments

Each deployment is an Autoware stack for one task. Start with Planning
Simulation.

| Deployment | What it runs | GPU |
|------------|--------------|-----|
| [Planning Simulation](planning-simulation.md) | Plan and drive a route on a sample map | Optional |
| [Scenario Simulation](scenario-simulation.md) | Traffic scenarios that pass or fail | No |
| [Logging Simulation](logging-simulation.md) | Recorded sensor data through sensing, perception and localization | Optional |
| [CARLA Simulation](carla-simulation.md) | The full stack in closed loop with the CARLA simulator | Required |
| [Safety Island Simulation](safety-island-simulation.md) | Planning Simulation, controlled by the Autoware Safety Island | No |

They run on amd64 and arm64, with Humble or Jazzy. CARLA Simulation and the GPU
modes need amd64, and CARLA Simulation runs on Humble only.

After the [Quickstart](../getting-started/index.md), every deployment runs the
same way:

```bash
openadkit run <deployment>            # --gpu for an optional GPU mode
openadkit run <deployment> --verify   # also run its own test; CARLA has none
openadkit stop
```

Each release passes these tests before it ships. CARLA Simulation and the GPU
modes are checked by hand ([Evidence](../releases/evidence.md)).

Scenario and CARLA Simulation can also run on [two hosts](split-host.md), and a
[kit](../kits/create-a-kit.md) puts your own vehicle on any of these.
