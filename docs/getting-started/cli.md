# Commands

`openadkit <command> --help` lists every option. In a source checkout, the
command is `./openadkit`.

| Command | What it does |
|---------|--------------|
| `list` | Show the deployments you can run |
| `run` | Download what is missing, start a deployment and wait until it is ready |
| `status`, `logs`, `shell`, `record` | Look into the running deployment |
| `restart` | Apply changed settings, parameters and packages |
| `stop` | Stop and remove the running deployment |
| `validate`, `config` | Check a deployment, or print its Compose model, without starting it |
| `fetch`, `clean` | Download or delete a deployment's [data](configuration.md#downloaded-data) |
| `new`, `build` | Create a [kit](../kits/create-a-kit.md), and build its ROS packages |
| `setup` | [Prepare the host](index.md#set-up-the-host) |
| `install`, `upgrade`, `uninstall`, `version` | Manage the installed release |

## Run

```bash
openadkit list
openadkit run planning-simulation
openadkit stop
```

`run` returns once every service is healthy and has stayed up for 10 seconds.
One deployment runs at a time: stop it before you start another.

| Option | What it does |
|--------|--------------|
| `--gpu` | Use the GPU mode of a deployment that has one |
| `--ros-distro jazzy` | Use Jazzy instead of Humble, the default |
| `--verify` | Once ready, run the deployment's own test and exit with its result |
| `--no-visualizer` | Leave out RViz, whose rendering takes CPU from Autoware on a small host |
| `--ws PATH` | Add a ROS workspace [without a kit](../kits/kit-guide.md#without-a-kit) |
| `--role ROLE` | Run one half of a [split-host](../deployments/split-host.md) deployment (experimental) |
| `--instance N` | Run a [copy beside others](#several-at-once) (experimental) |

## Look Into a Running Deployment

```bash
openadkit status                          # services and Autoware's state
openadkit logs --follow                   # or: logs --follow planning
openadkit shell planning                  # a shell with ROS sourced
openadkit shell planning ros2 node list   # or one command
openadkit record /tf /localization/kinematic_state
```

These act on what runs on this host, from any directory.

- **`status`** also prints the visualizer's address. It says `no data` for a
  state that Autoware does not publish yet. For an `unhealthy` service, see
  [Troubleshooting](troubleshooting.md#a-service-is-unhealthy).
- **`shell`** without a service opens in `api`. It does not apply config
  overrides: a launch file you start there reads Autoware's own parameter files.
  The running nodes have the overrides.
- **`record`** writes a rosbag of the topics, or of `--all`, until Ctrl+C. It
  goes to `~/openadkit-output/<deployment>/recordings/`.

## Restart

```bash
openadkit restart            # what a change can affect
openadkit restart planning   # only this service
openadkit restart --all      # everything
```

Without a name, `restart` recreates the services that a change can affect and
leaves the others running, such as CARLA. A rosbag or a scenario that is still
playing starts over.

## Check Without Starting

```bash
openadkit validate planning-simulation --data
```

`validate` checks the manifest and the Compose files, and with `--data` also
what is downloaded. `openadkit config planning-simulation` prints the resolved
Compose model as JSON.

## Several at Once

!!! warning "Experimental"
    `--instance` may change in a minor release.

An instance is a copy of a deployment in a network of its own, for example for
parallel tests on one host. It has no visualizer.

```bash
openadkit run planning-simulation --instance 7
openadkit logs --instance 7
openadkit stop --instance 7     # openadkit stop --all stops everything
```

The commands take `--instance` to pick a copy; without it they act on the
deployment on the host's own network. Results go to `results-7/`. In Scenario
Simulation, leave `OUTPUT_HOST_PATH` at its default, or the copies count each
other's results.

To reach an instance from a container of yours, such as a test harness, start
the container with one of:

- `--network openadkit-planning-simulation_7`, for its services by name
- `--network container:openadkit-planning-simulation_7-namespace-1`, also for
  its ROS topics

## Upgrade and Uninstall

```bash
openadkit upgrade --check            # is there a newer release?
openadkit upgrade
openadkit install --version vX.Y.Z   # go back to a version you had
openadkit uninstall                  # --all for the older versions too
```

- `upgrade` moves to the latest stable release, also across a major version, and
  says so: read that release's breaking changes first.
- A kit keeps the release it pins. A source checkout updates with `git pull`.
- `uninstall` leaves your settings, results, downloaded data and Docker images,
  and what `setup` installed. Delete the data before it with `openadkit clean
  <deployment>`, and the images after it with `docker image rm`. `docker image ls` lists them: Open AD Kit's and Autoware's under `ghcr.io/autowarefoundation`, and `carlasim/carla`, `ghcr.io/tier4/scenario_simulator_v2` and `eclipse/zenoh-bridge-ros2dds` if you ran those deployments.

## In Scripts

- `list`, `version` and `validate` take `--json`, and every `run` writes
  `results/run.json` to the deployment's output directory. See the
  [fields](../kits/reference.md#json-output) and the [exit
  statuses](../releases/compatibility.md#cli).
- `--verbose` prints the Docker commands that `openadkit` runs.
- A deployment's directory stands for its name: `openadkit run
  ./my-kit/deployments/<name>`.
