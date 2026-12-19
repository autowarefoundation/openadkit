# Logging Simulation

A recorded drive through sensing, perception and localization.

![Logging Simulation runs sensing-perception, localization-mapping, vehicle-system, rosbag and visualizer, which talk over ROS 2](../assets/images/deployment-logging-simulation-light.svg#only-light)
![Logging Simulation runs sensing-perception, localization-mapping, vehicle-system, rosbag and visualizer, which talk over ROS 2](../assets/images/deployment-logging-simulation-dark.svg#only-dark)

```bash
openadkit run logging-simulation         # detects objects by clustering
openadkit run logging-simulation --gpu   # with CenterPoint
```

`--gpu` needs amd64 and an NVIDIA GPU with at least 4 GB of memory.

The recording plays once, at 0.4 times its speed. `openadkit restart rosbag`
plays it again. With `--verify`, `run` follows the replay and passes once
Autoware localizes the vehicle and tracks objects.

The sample recording is Copyright 2020 TIER IV, Inc. It has no camera images, so
traffic lights are not recognized.

## Replay Your Own Recording

Name the rosbag's directory, the one with `metadata.yaml`, in
`~/.config/openadkit/logging-simulation.env`:

```bash
ROSBAG_PATH=$HOME/recordings/my-drive
MAP_PATH=$HOME/maps/my_town
```

A recording of another vehicle also needs that vehicle's packages, in a
[kit](../kits/new-vehicle.md). There, put these settings in the kit deployment's
`settings.env`.

| Setting | Default | What it is |
|---------|---------|------------|
| `ROSBAG_PATH` | The sample recording | Directory of the rosbag |
| `ROSBAG_FORMAT` | `sqlite3` | Its storage format: `sqlite3` or `mcap` |
| `ROSBAG_RATE` | `0.4` | Playback speed |
| `ROSBAG_READY_TOPIC` | `/sensing/lidar/top/pointcloud_raw_ex` | Playback starts once something subscribes to this topic: name one that your sensing reads |
