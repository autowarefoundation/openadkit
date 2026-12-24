# Components

Open AD Kit splits Autoware into container images by function. A deployment runs
only those it needs, as services that talk over ROS 2.

| Service | Image | What it does |
|---------|-------|--------------|
| `sensing` | `sensing-perception` | Prepares the sensor data |
| `perception` | `sensing-perception` | Detects, tracks and predicts objects |
| `map` | `localization-mapping` | Serves the vector and point cloud maps |
| `localization` | `localization-mapping` | Estimates the vehicle's pose on the map |
| `planning` | `planning` | Plans the route and the trajectory |
| `control` | `control` | Follows the trajectory with control commands |
| `vehicle` | `vehicle-system` | Launches the vehicle interface |
| `system` | `vehicle-system` | Runs the diagnostics and the fail-safe |
| `api` | `vehicle-system` | Serves the [Autoware AD API](https://autowarefoundation.github.io/autoware-documentation/main/design/autoware-architecture-v1/interfaces/ad-api/) |
| `simulator` | `simulator` | Simulates the vehicle |
| `simulated-perception` | `simulator` | Simulates what perception would see |
| `carla-interface` | `simulator` | Connects Autoware to CARLA. Only the amd64 image has the CARLA client |
| `mrm-state-relay`, `traffic-light-relay` | `simulator` | Pass two topics between Autoware and Scenario Simulator |
| `rosbag` | `sensing-perception` | Plays the recording of Logging Simulation |
| `visualizer` | `visualizer` | Shows [RViz in the browser](../getting-started/configuration.md#visualizer) |

The AD API is the way in from outside: use it to initialize localization, set a
route and change the operation mode. Between them, the services use Autoware's
own component interfaces.

Two images have a CUDA variant for NVIDIA GPUs. `planning-cuda` runs the
[Diffusion Planner](planning-simulation.md#gpu-mode), and
`sensing-perception-cuda` runs CenterPoint in [Logging
Simulation](logging-simulation.md) with `--gpu`. [CARLA
Simulation](carla-simulation.md) uses that image too, but detects by clustering.
They do not fall back to the CPU.

## Images and Tags {: #tag-reference }

The images are at `{{ registry }}`:

{{ image_table() }}

| Tag | Example | Moves |
|-----|---------|-------|
| `<image>-<distro>-vX.Y.Z` | `planning-humble-v2.2.0` | Never: use it, or a digest, to pin an image |
| `<image>-<distro>` | `planning-humble` | To the latest stable release |
| `<image>-<distro>-<build>` | `planning-humble-123456789-1` | Never, but it is for tests and may be deleted after 90 days |

You rarely need a tag: a release pins its images by digest, and `openadkit run`
pulls those.

`universe-common-devel` is for older releases, which build a kit's packages in
it. Now they build in Autoware's own `universe-devel` image ([Kit
Guide](../kits/kit-guide.md#3-overlay-workspace)).

## What Is in an Image

- **Only what Autoware runs.** Headers and static libraries are in the devel
  image, and RViz is in the visualizer.
- **The ROS packages of one date.** They come from one [ROS
  snapshot](http://snapshots.ros.org/), the one that release of Autoware was
  built with, so compiled code and runtime match. Ubuntu packages are not
  pinned, so each build has the latest security updates.
- **One entrypoint,** `/opt/openadkit/entrypoint.sh`. It runs the command as
  your host user with ROS, Autoware and your kit's packages sourced, and your
  config overrides applied.
