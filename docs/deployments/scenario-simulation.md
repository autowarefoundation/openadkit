# Scenario Simulation

Traffic scenarios in [TIER IV Scenario
Simulator](https://github.com/tier4/scenario_simulator_v2), which end in a pass
or a fail.

![Scenario Simulation runs localization-mapping, planning, control, vehicle-system, simulator, Scenario Simulator and visualizer, which talk over ROS 2](../assets/images/deployment-scenario-simulation-light.svg#only-light)
![Scenario Simulation runs localization-mapping, planning, control, vehicle-system, simulator, Scenario Simulator and visualizer, which talk over ROS 2](../assets/images/deployment-scenario-simulation-dark.svg#only-dark)

```bash
openadkit run scenario-simulation --verify
```

Autoware takes about two minutes to start. The bundled sample then runs three
times, in seven to eight minutes on 4 CPU cores. `--verify` waits for it and
ends with `verify: passed`, or fails.

The results are in `~/openadkit-output/scenario-simulation/results`. `openadkit
logs scenario-simulator` shows how many scenarios passed.

## Run Your Own Scenario

Put the scenario in a directory of yours, and name it in
`~/.config/openadkit/scenario-simulation.env`:

```bash
SCENARIO_HOST_PATH=$HOME/openadkit-scenarios
SCENARIO=/scenarios/my-scenario.yaml
```

`SCENARIO` is the path in the container, where your directory is `/scenarios`.
In a [kit](../kits/kit-guide.md#1-settings), put both in the kit deployment's
`settings.env`.

A scenario needs its own map: the sample one runs on the Kashiwanoha map. For
another, set `MAP_PATH` to a directory with the same five files:
`lanelet2_map.osm`, `pointcloud_map.pcd`, `global_map_center.pcd.yaml`,
`lanelet2_map_provider.osm.yaml` and `map.map_publisher.yaml`.

## Settings

| Setting | Default | What it is |
|---------|---------|------------|
| `SCENARIO` | The bundled sample | The scenario to run |
| `SCENARIO_HOST_PATH` | The release's `scenarios/` | Directory on the host that is `/scenarios`. Do not use the default for your own files: `uninstall` deletes it |
| `OUTPUT_HOST_PATH` | `~/openadkit-output/scenario-simulation/results` | Directory on the host for the results |
| `GLOBAL_REAL_TIME_FACTOR` | `1.0` | Simulated seconds per second. Use `0.5` on a host that cannot keep up |
| `GLOBAL_TIMEOUT` | `180` | Seconds a scenario may take. Raise it when you lower the factor: `400` for `0.5` |
| `INITIALIZE_DURATION` | `300` | Seconds each scenario gives Autoware to start driving |
| `SCENARIO_READY_TIMEOUT` | `600` | Seconds the runner waits for Autoware |
