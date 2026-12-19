# A New Vehicle

`openadkit new` puts the four packages that describe a vehicle to Autoware in
the kit's `overlay_ws/src`. They start as the sample vehicle:

| Package | What to change in it |
|---------|----------------------|
| `kit_vehicle_description` | The dimensions, the simulator model and the 3D model |
| `kit_vehicle_launch` | The launch file that starts your vehicle interface |
| `kit_sensor_kit_description` | The sensors and their poses |
| `kit_sensor_kit_launch` | The launch files of the sensors, and the boxes that cut the vehicle's own body out of the LiDAR points |

## Steps

1. **Describe your vehicle.** Change the files in the packages' `config/`
   directories, starting with the [parameters below](#parameters-to-review). The
   3D model, the sensor list and the sensor launch files include Autoware's
   `sample_*` packages: replace an include with your own file where your vehicle
   differs.

2. **Build the packages:** `openadkit build`. Autoware needs all four, so keep
   them all.

3. **Select them.** Remove the `#` in the kit's `settings.env`:

    ```bash
    VEHICLE_MODEL=kit_vehicle
    SENSOR_MODEL=kit_sensor_kit
    ```

4. **Add your map.** Name it in the `settings.env` of each deployment that
   drives on it, such as `deployments/my-kit-planning-simulation/settings.env`:

    ```bash
    MAP_PATH=${OPENADKIT_KIT}/map
    LANELET2_MAP_FILE=my_town.osm
    POINTCLOUD_MAP_FILE=my_town.pcd
    ```

    Do not put it in the kit's own `settings.env`: CARLA, the scenarios and the
    sample recording need their own maps. For a map too large for your
    repository, set an absolute path in the [host settings
    file](../getting-started/configuration.md#settings).

5. **Run:** `openadkit run my-kit-planning-simulation`. On the sample map,
   `--verify` drives its route. On your own map, that route does not exist: give
   the deployment a [verify step](kit-guide.md#test-your-kit) of its own.

To rename the packages, replace `kit_vehicle` and `kit_sensor_kit` in the
directory names, in every file of the packages and in `settings.env`. Then
delete `overlay_ws/build` and `overlay_ws/install`, and build again.

## Parameters to Review

Autoware's defaults describe a passenger car. Start with the files in your own
packages:

| What | File | If it is wrong |
|------|------|----------------|
| Dimensions, `wheel_base`, `max_steer_angle` | `vehicle_info.param.yaml` | Planning and control use the wrong limits, such as steering angles the vehicle cannot reach |
| Sensor poses | `sensor_kit_calibration.yaml`, `sensors_calibration.yaml` | The vehicle localizes with an error of the same size |
| Body and mirrors, as boxes around `base_link` | `crop_box_filter_self.param.yaml`, `crop_box_filter_mirror.param.yaml` | The vehicle sees itself as an obstacle. The boxes do not follow the dimensions |

Then change these files of Autoware with a [config
override](kit-guide.md#2-config-overrides), at this path under
`config/autoware/`:

- `autoware_control_config/config/vehicle_cmd_gate/vehicle_cmd_gate.param.yaml`
  has the last limits before the vehicle interface: velocity, acceleration, jerk
  and steering rate.
- `autoware_control_config/config/control_validator/control_validator.param.yaml`
  has `nominal_latency` and `assumed_limit_acc`. With a car's values, a slower
  or weaker vehicle fails validation and makes an emergency stop.
- `autoware_localization_config/config/ekf_localizer.param.yaml` has
  `pose_measurement.pose_gate_dist`. If it is too small, localization rejects a
  start pose that is far from the truth, for good.

!!! warning "Use the copy in the `*_config` package"
    Files of the same name are in other packages too, such as
    `autoware_vehicle_cmd_gate`. Autoware does not read those: an override there
    changes nothing, and nothing warns you. These paths are from Autoware 2.0.0.
    To look one up in another release, while a deployment runs:

    ```bash
    openadkit shell control find /opt/autoware -name vehicle_cmd_gate.param.yaml
    ```

## What Each Simulation Shows

Only Planning Simulation uses your vehicle for everything it simulates:

- **Scenario Simulation** moves the vehicle with your wheel base and simulator
  model. Collisions use the body that the scenario names in its catalog, which
  is the sample vehicle's in the bundled scenario.
- **Logging Simulation** replays the sensors of the sample vehicle. For your
  sensor poses, replay [your own
  recording](../deployments/logging-simulation.md#replay-your-own-recording).
- **CARLA Simulation** drives CARLA's Toyota Prius with CARLA's sensors, while
  Autoware plans with your dimensions. Its deployment keeps
  `SENSOR_MODEL=carla_sensor_kit` in its own `settings.env`; one you add
  yourself needs that line too.
- **Safety Island Simulation** controls with dimensions built into the Safety
  Island, close to the sample vehicle's. The more yours differ, the less it says
  about your vehicle.
