# Settings and Data

## Settings

A setting is a `KEY=value` line. Put yours in the deployment's host settings
file, `~/.config/openadkit/<deployment>.env`:

```bash
REMOTE_PASSWORD=my-password
MAP_PATH=$HOME/maps/my_town
```

The next `openadkit run` uses it; `openadkit restart` applies it to a running
deployment. The file lies outside the release, so an upgrade keeps it.

A deployment reads these files in order, and a later one wins:

1. Its own `settings.env` in the release, with `settings.gpu.env` in GPU mode
2. In a [kit](../kits/kit-guide.md#1-settings), the kit's `settings.env`, then
   that of the kit's deployment
3. The host settings file

The host settings file goes by the deployment's own name: a kit's
`my-kit-planning-simulation` does not read `planning-simulation.env`. A variable
you export in the shell does not override these files. Most other settings in a
deployment's `settings.env` are arguments of Autoware's launch files. To change
a parameter of a node, use a [config
override](../kits/kit-guide.md#2-config-overrides).

### Common Settings

| Setting | Default | What it is |
|---------|---------|------------|
| `MAP_PATH` | The sample map | Directory of the map |
| `LANELET2_MAP_FILE` | `lanelet2_map.osm` | The vector map's file name |
| `POINTCLOUD_MAP_FILE` | `pointcloud_map.pcd` | The point cloud map's file name |
| `VEHICLE_MODEL` | `sample_vehicle` | The vehicle; see [A New Vehicle](../kits/new-vehicle.md) |
| `SENSOR_MODEL` | `sample_sensor_kit` | The sensor kit |
| `VEHICLE_ID` | `default` | Autoware's `vehicle_id`, for parameters of one individual vehicle |
| `CYCLONEDDS_NETWORK_INTERFACE` | `lo` | The network interface ROS 2 uses; see [other machines](troubleshooting.md#ros-2-nodes-on-another-machine-see-nothing) |

Each deployment's page lists the settings of its own. Use absolute paths, with
`$HOME` instead of `~`.

### Visualizer

The visualizer is RViz in a browser, through noVNC. The
[Quickstart](index.md#open-the-visualizer) shows how to open it.

| Setting | Default | What it is |
|---------|---------|------------|
| `REMOTE_PASSWORD` | `openadkit` | The password |
| `REMOTE_DISPLAY` | `true` | `false` opens RViz on this host's desktop instead of the browser |
| `RVIZ_CONFIG` | The deployment's | The RViz configuration, as a path in the container |
| `RVIZ_GPU` | `auto` | Render on an NVIDIA GPU: `auto`, `on` or `off`. Only CARLA Simulation gives the visualizer a GPU |
| `WEBSOCKIFY_BIND` | `127.0.0.1` | The address it listens on. `0.0.0.0` opens it to your network: put an authenticated reverse proxy in front |
| `NOVNC_CERT`, `NOVNC_KEY` | None | A certificate and its key, as paths in the container, to serve HTTPS. [Mount them from a kit](../kits/kit-guide.md#4-extra-services) |

## Downloaded Data

`run` downloads the maps, rosbags and models a deployment needs to
`~/autoware_data`, and updates them when a release declares new ones.

```bash
openadkit fetch planning-simulation             # download, do not run
openadkit validate planning-simulation --data   # report what is missing
openadkit fetch planning-simulation --force     # repair: download again
openadkit clean planning-simulation             # delete, after asking
```

`fetch` includes the data of the GPU mode; `validate` checks it only with
`--gpu`. `clean` also deletes what other deployments share, and names them
before it asks.

### Use Your Own

Point the setting at your directory, such as `MAP_PATH` at a map or
`ROSBAG_PATH` at a recording. The CLI uses a directory with your files as it is:
it never checks, replaces or deletes them.

Copy your files there first: into a missing or empty directory, `run` downloads
the sample data.

## Where Files Are

| Files | Default | Under `OPENADKIT_HOME` |
|-------|---------|-------------------------|
| Host settings | `~/.config/openadkit` | `settings/` |
| Results and recordings | `~/openadkit-output/<deployment>/` | `output/<deployment>/` |
| Downloaded data | `~/autoware_data` | `data/` |
| Installed releases | `~/.local/share/openadkit` | `releases/` |
| Records of what runs | `~/.local/state/openadkit` | `state/` |

Set `OPENADKIT_HOME` to an absolute path to keep all of these in one directory.
Without it, the settings, releases and records follow `XDG_CONFIG_HOME`,
`XDG_DATA_HOME` and `XDG_STATE_HOME`.
