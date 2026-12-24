# Kit Guide

The details of each way to change a deployment, and of testing, debugging and
upgrading a kit. To start one, see [Create a Kit](create-a-kit.md).

| You change | In | At the kit's root | In `deployments/<name>/` |
|------------|----|-------------------|---------------------------|
| [Settings](#1-settings) | `settings.env`, `settings.gpu.env` | Yes | Yes |
| [Parameters and other files](#2-config-overrides) | `config/autoware/` | Yes | Yes |
| [ROS packages](#3-overlay-workspace) | `overlay_ws/` | Yes | No |
| [Services](#4-extra-services) | `compose.yaml` | No | Yes |
| [Images](#5-image-replacement) | `openadkit.json` | Yes | No |

The base applies first, then the kit's root, then the deployment, and a later
one wins.

## 1. Settings

Write only what differs from the base. A setting that names a file of the kit
builds its path on `OPENADKIT_KIT`, the kit's root:

```bash
SCENARIO_HOST_PATH=${OPENADKIT_KIT}/scenarios
```

The [host settings file](../getting-started/configuration.md#settings) of a
deployment, `~/.config/openadkit/<name>.env`, applies last. It is the place for
a password or a path of one machine.

## 2. Config Overrides

A file at `config/autoware/<package>/<path in the package's share directory>`
changes that file of Autoware. A YAML file needs only the keys you change: they
are merged into Autoware's own file, and a list replaces the whole list. Any
other file replaces its counterpart.

The override applies each time a service starts, so `openadkit restart` is
enough, and removing the file undoes it. The images do not change.

When an override matches no package, file or parameter, `run` warns. After an
upgrade, that usually means Autoware renamed it.

## 3. Overlay Workspace

`overlay_ws/` is one ROS workspace for the whole kit. `openadkit build` compiles
it in Autoware's `universe-devel` image of the release you extend, so your
packages can depend on any Autoware package. Every Autoware service then sources
it.

```bash
openadkit build
openadkit build --ros-distro jazzy   # to run on Jazzy
openadkit build --gpu                # for packages that need CUDA
openadkit build -- --packages-select my_package
openadkit build -- --cmake-args -DCMAKE_BUILD_TYPE=Debug
```

Options after `--` go to `colcon build`. The build type is Release unless you
set one.

- After an upgrade or a change of ROS distro, build again. `run` stops and says
  so.
- A workspace that holds a package for CUDA is always built with `--gpu`:
  without it, the package builds without its library and hides the image's own.
- A `build/` or `install/` that colcon made on the host stops the build: delete
  them.
- Autoware packages that link against a library you changed keep the one they
  were built with.
- A dependency that is not in your workspace must be in the image of the service
  that runs your package. A service image holds only [its own part of
  Autoware](../deployments/components.md). To add a system library, [build an
  image](#an-image-of-your-own).

### Without a Kit

To try a workspace on a deployment of the release, build it and name it with
`--ws`:

```bash
openadkit build ~/my_ws
openadkit run planning-simulation --ws ~/my_ws
```

## 4. Extra Services

A deployment's `compose.yaml` is a normal Compose file. It includes the base's
and adds services, or changes one of the base's by its name:

```yaml
include:
  - ${OPENADKIT_BASE_DEPLOYMENT}/compose.yaml

services:
  my-node:
    extends:
      file: ${OPENADKIT_ROOT}/deployments/shared/services/autoware.yaml
      service: autoware
    image: ${PLANNING_IMAGE}
    pid: service:map
    command: ros2 launch my_package my_node.launch.xml
```

**A ROS service** extends `autoware.yaml`, as above, with one of the [component
images](reference.md#component-images). That gives it the base's network, ROS
domain, config overrides and your workspace, and it turns unhealthy when one of
its nodes dies.

- With `ros2 launch`, set `pid: service:map`. Otherwise its launch node has the
  same name as Autoware's, and autonomous mode becomes unavailable.
- With `ros2 run` of an executable that also runs elsewhere, give the node a
  name: `--ros-args -r __node:=<name>`.

**Any other service** should have `init: true`: without it, a stop can take 10
seconds.

`OPENADKIT_ROOT` is the release, and `OPENADKIT_BASE_DEPLOYMENT` the base's
directory. Put a service that several deployments run in a file of its own, and
include it in each.

After you add a service, use `openadkit run <name>`: a plain `restart` leaves it
out. With `--gpu`, the base's GPU settings for a service win over yours.

### An Image of Your Own

You need one only for what the release's images lack, such as a system library
or an application without ROS. While you develop it, let Compose build it:

```yaml
services:
  ota-agent:
    build: ./ota-agent
    init: true
```

`run` and `restart` build it first, so the service runs what your files hold
now. Offline, that works only if Docker already has the image your Dockerfile
starts from.

Such an image exists only on your host. Before you share the kit, push it and
pin it by digest:

```json
"externalImages": {
  "OTA_AGENT_IMAGE": { "ref": "ghcr.io/acme/ota-agent@sha256:<digest>" }
}
```

```yaml
    image: ${OTA_AGENT_IMAGE:?pinned in openadkit.json}
```

## 5. Image Replacement

To replace a component of the release, pin your image in `externalImages` under
that component's [variable](reference.md#component-images), such as
`PLANNING_IMAGE`. Your image must keep the entrypoint, the launch files and the
parameters that the service uses. Nothing checks that for you, so test it.

To replace a simulator, include only the Autoware half of a
[split-host](../deployments/split-host.md) base, and add your own:

```yaml
include:
  - ${OPENADKIT_BASE_DEPLOYMENT}/compose.autoware.yaml
```

## Test Your Kit

`openadkit validate` checks the manifest and the Compose files. `openadkit run
<name> --verify` runs the test of the base on top of your changes. To make it
yours:

- **When is it ready?** Give your service a Compose `healthcheck`; `run` waits
  for it. If the service extends `autoware.yaml`, start the check with `! cat
  /tmp/openadkit/died 2>/dev/null &&`, or it no longer notices a dead node.
- **Does it work?** Name a command and the service to run it in, in the
  deployment's [entry](reference.md#deployment-entry):

    ```json
    "my-kit-planning-simulation": {
      "base": "planning-simulation",
      "verify": {
        "service": "my-node",
        "command": ["ros2", "run", "my_package", "check"]
      }
    }
    ```

Each release tests every extension point on an [example
kit](https://github.com/autowarefoundation/openadkit/tree/main/.github/scripts/evidence/example-kit).
It is also a good one to copy from.

### On GitHub Actions

A kit made from an installed release also has a workflow,
`.github/workflows/openadkit.yaml`. On each pull request and push to `main`, it
has one job for each deployment of the kit and each ROS distro that deployment
supports. The job builds the workspace, validates the deployment and runs it
with `--verify`, on the release the kit pins. It uploads the results and the
service logs.

- **The kit is the root of its repository:** GitHub runs workflows only from
  there.
- **Fewer jobs:** [remove the
  deployments](create-a-kit.md#add-or-remove-a-deployment) you do not use, or
  narrow their `rosDistros`.
- **No verify step:** the job of such a deployment fails, so give it one, as
  above.
- **GPU:** the runners have none. A deployment that requires one is only built
  and validated.
- **Private repositories:** the standard runner has half the cores and memory it
  has in a public one, so Planning and Logging Simulation can time out. Set
  `runs-on` of the `kit` job to a larger runner.
- **A runner of your own** must be a fresh machine for each job. A job removes
  the images it does not use and leaves its deployment running, and the next job
  cannot start beside it.

The workflow is the kit's own: `openadkit upgrade` and a new `extends` do not
change it.

## Debug a Node

[`openadkit logs`, `shell` and
`record`](../getting-started/cli.md#look-into-a-running-deployment) work on your
services too. To attach gdb, which the images do not have, start it in a
container beside the service:

1. Build with debug symbols, and restart the service:

    ```bash
    openadkit build -- --cmake-args -DCMAKE_BUILD_TYPE=RelWithDebInfo
    openadkit restart <service>
    ```

2. Find the service's container in `openadkit status`.

3. Attach to the executable, here `my_node`. Use `ubuntu:24.04` on Jazzy:

    ```bash
    docker run --rm -it --pid container:<container> --cap-add SYS_PTRACE ubuntu:22.04 bash -c '
      apt-get update -qq && apt-get install -y -qq gdb &&
      pid=$(pidof my_node) &&
      gdb -ex "set sysroot /proc/$pid/root" -ex "attach $pid"'
    ```

## Upgrade a Kit

`extends` in `openadkit.json` pins the release. `run`, `build`, `validate` and
the other commands that use the kit run with that release, whichever `openadkit`
you installed, and download it if it is missing. So `openadkit upgrade` does not
change a kit. To move it:

1. Set `extends` to the new release.
2. Run `openadkit build`.
3. Run `openadkit run <name> --verify`, and read its warnings about config
   overrides.

While you develop Open AD Kit itself, `extends` can be the path of a source
checkout.

## Reference Designs

A kit can hold the software half of an [Autoware Reference
Design](https://docs.autoware.org/main/reference-design/): it pins the Autoware
release, the modules, the models, the parameters and the test, and one command
runs it. The Deployment Profile, with the vehicle and its operating conditions,
stays in the design's own documents. None is published as a kit yet.
