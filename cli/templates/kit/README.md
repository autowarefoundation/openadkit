# {{name}}

A kit on Open AD Kit {{version}}. It has a deployment on each deployment of
the release: `{{name}}-<base>` runs `<base>` with this kit's files on top.

| File | What it holds | Applies to |
| --- | --- | --- |
| `openadkit.json` | The release the kit extends, its deployments with the base of each, and the extra images it pins (`externalImages`) | |
| `settings.env` | Settings that differ from the base | Every deployment |
| `config/autoware/` | Config overrides: `<package>/<path in its share directory>`, with only the keys you change | Every deployment |
| `overlay_ws/src/` | Your ROS packages, the vehicle's four among them | Every deployment |
| `deployments/<name>/settings.env` | Settings one deployment alone needs | That deployment |
| `deployments/<name>/config/autoware/` | Config overrides one deployment alone needs | That deployment |
| `deployments/<name>/compose.yaml` | Its services, when it adds or changes any | That deployment |

Settings apply in this order, and a later one wins: the base, the kit, the
deployment. Config overrides apply in the same order. A setting given in the
shell wins over them, for that run.

`openadkit config` finds a setting, a service's launch argument or a node's
parameter by name, as in `openadkit config {{first}} --find stop_margin`.
`--set NAME=VALUE` writes it to the right file of this kit: without a
deployment to the kit's, with one to that deployment's. See
[Configuration](https://autowarefoundation.github.io/openadkit/getting-started/configuration/).

`run` takes the name of a deployment, or its directory under `deployments/`.
`validate` without one checks all of them, and `fetch` without one downloads
the data of all of them: name the ones you use, `openadkit fetch {{first}}`.

```bash
{{run}}
openadkit build                  # after you change the ROS packages in overlay_ws/src
openadkit restart                # the services pick up the build
openadkit stop
```

## Your Vehicle

The kit runs the sample vehicle until you select its own. The four
`kit_*` packages in `overlay_ws/src` start as the sample vehicle:

1. Change them to your vehicle: its dimensions in
   `kit_vehicle_description/config`, its sensor poses in
   `kit_sensor_kit_description/config`, and the boxes that cut its own body and
   mirrors out of the lidar points in `kit_sensor_kit_launch/config`.
2. Build them: `openadkit build`.
3. Remove the `#` from `VEHICLE_MODEL` and `SENSOR_MODEL` in `settings.env`.

CARLA Simulation keeps its own sensor kit, whose sensors it simulates: its
deployment's `settings.env` selects it. Not every simulation uses all of your
vehicle: see the limits in
[A New Vehicle](https://autowarefoundation.github.io/openadkit/kits/new-vehicle/).

## Add a Service

A deployment without a `compose.yaml` runs its base's services. To add one,
write `deployments/{{first}}/compose.yaml`:

```yaml
include:
  - ${OPENADKIT_BASE_DEPLOYMENT}/compose.yaml

services:
  my-service:
    image: ${MY_SERVICE_IMAGE:?pinned in openadkit.json externalImages}
    init: true
```

## Add or Remove a Deployment

A deployment is an entry of `deployments` in `openadkit.json`, which names its
base, and its directory under `deployments/`, which holds only what it alone
needs. To drop one you do not use, remove both. To add one, add the entry: it
gets the kit's settings, config overrides and packages.

See the [Kit Guide](https://autowarefoundation.github.io/openadkit/kits/kit-guide/)
for every extension point and how to upgrade.
