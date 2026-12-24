# Create a Kit

A kit is your own project on top of a release. It holds only what you change:
settings, parameters, ROS packages and services. The release stays as it is, so
you can move to the next one by changing one line.

```bash
openadkit new my-kit
cd my-kit
openadkit run my-kit-planning-simulation
```

The new kit drives like the release's Planning Simulation, until you change it.
The command mentions packages that are not built; you need them only for [your
own vehicle](#use-your-vehicle).

## What Is in It

```text
my-kit/
├── .github/workflows/      # tests the kit on GitHub Actions
├── openadkit.json          # the release it extends, and its deployments
├── settings.env            # settings
├── config/autoware/        # parameters
├── overlay_ws/src/         # ROS packages, with your vehicle's four
└── deployments/
    └── <name>/             # what only one deployment needs
```

The kit has a deployment on each of the release's, such as
`my-kit-planning-simulation` on `planning-simulation`, its **base**. What you
put at the kit's root applies to every deployment; what you put in
`deployments/<name>/` applies to that one, and wins.

Every base is a simulation, so a kit shows your software in simulation, not on
the vehicle.

## Change a Parameter

Write a file with only the keys you change, under `config/autoware/` at the path
it has in its Autoware package. This one is
`config/autoware/autoware_control_config/config/lane_departure_checker/lane_departure_checker.param.yaml`:

```yaml
/**:
  ros__parameters:
    update_rate: 20.0
```

```bash
openadkit restart
```

## Add a Package

Put it in `overlay_ws/src`, then build it and restart:

```bash
openadkit build
openadkit restart   # or only the service that runs it: restart <service>
```

The build runs in a container, so the host needs no ROS. It compiles only what
changed, so this is also your development loop: a changed C++ file was running
again after about 30 seconds on a 16-thread machine.

- A changed copy of an Autoware package runs where Autoware launches that
  package.
- A new node needs something that starts it: a service of your own, or a launch
  file you change under `config/autoware/`. To try it first, start it by hand:
  `openadkit shell planning ros2 run <package> <node>`.

## Add a Service

Write `deployments/<name>/compose.yaml`. It includes the base's services and
adds yours:

```yaml
include:
  - ${OPENADKIT_BASE_DEPLOYMENT}/compose.yaml

services:
  my-node:
    extends:
      file: ${OPENADKIT_ROOT}/deployments/shared/services/autoware.yaml
      service: autoware
    image: ${PLANNING_IMAGE}
    command: ros2 run my_package my_node
```

Run the deployment again: `run` adds the new service to what is running, which a
plain `restart` leaves out.

```bash
openadkit run my-kit-planning-simulation
```

The example runs a node from your `overlay_ws` in an image of the release. The
[Kit Guide](kit-guide.md#4-extra-services) covers images of your own and launch
files.

## Use Your Vehicle

The packages in `overlay_ws/src` start as a copy of the sample vehicle. [A New
Vehicle](new-vehicle.md) turns them into yours.

## Add or Remove a Deployment

The deployments are entries in `openadkit.json`:

```json
"deployments": {
  "my-kit-planning-simulation": { "base": "planning-simulation" },
  "my-kit-carla-simulation": { "base": "carla-simulation" }
}
```

Remove the entry and the directory of one you do not use: `openadkit fetch`
without a name downloads the data of all of them. For a new one, add an entry;
it needs a directory only for files of its own.

The name is yours, but not that of a deployment of the release. Use it in one
kit only: kits on the same host would share its host settings file and its
results.

## Check Your Kit

```bash
openadkit validate                                  # every deployment
openadkit run my-kit-planning-simulation --verify   # the base's test
```

On GitHub, the kit's [workflow](kit-guide.md#on-github-actions) does both for
each deployment.

To go deeper, see the [Kit Guide](kit-guide.md) for each way to change the base,
and for upgrades and debugging, and [Manifest and Output](reference.md) for
every field of `openadkit.json`.
