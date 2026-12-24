# Compatibility

What you can build on, from v2.0.0 until the next major version:

- **A patch release** (`v2.0.1`) fixes bugs.
- **A minor release** (`v2.1.0`) adds features, and may move to a newer
  Autoware.
- **A major release** (`v3.0.0`) is the only one that removes or changes
  something in [Covered](#covered). Its notes list each case under **Breaking
  changes**.

JSON output and manifests can gain fields in a minor release. Ignore a field you
do not know. The CLI refuses an unknown field in a manifest, which is why a kit
always runs with the release it pins.

## Covered

### CLI

- The commands and options that `--help` lists, except the [options of
  `openadkit new`](#not-covered).
- `list --json`, `version --json`, `validate --json` and `results/run.json`,
  with the [fields](../kits/reference.md#json-output) of the reference.
- The exit status:

    | Status | Meaning |
    |--------|---------|
    | `0` | Success |
    | `1` | Failure, with an `error:` line on stderr |
    | `2` | Usage error, such as a missing deployment name |
    | `130` | Interrupted |

    `run --verify` exits with the status of the verify step, and `shell` with
    that of the shell or command it runs.

### Kits

- The [kit manifest](../kits/reference.md#kit-manifest) at `schemaVersion: 2`,
  and what its fields mean.
- The layout: `settings.env`, `config/autoware/` and `overlay_ws/` at the root,
  and `settings.env`, `config/autoware/` and `compose.yaml` in
  `deployments/<name>/`. They apply in the order base, kit, deployment, host
  settings file.
- `deployments/shared/services/autoware.yaml`, which a kit's services extend:
  the host network, the DDS settings, the config overrides, the overlay
  workspace, and the healthcheck that fails when a process of `ros2 launch`
  dies, recorded in `/tmp/openadkit/died`. A service with `restart: "no"` is a
  one-shot service: it may finish, but not fail.
- The variables for Compose files and settings: `OPENADKIT_ROOT`,
  `OPENADKIT_BASE_DEPLOYMENT`, `OPENADKIT_KIT`, `OPENADKIT_OVERLAY_WS` (the
  built workspace), `OPENADKIT_DATA_DIR` (the data directory), `ROS_DISTRO` and
  the [component images](../kits/reference.md#component-images).
- Of each base: its name, its `compose.yaml` as the file to include, the names
  of its Autoware services, the settings that hold its data paths, such as
  `MAP_PATH`, and its verify step.

### Settings and Paths

- `OPENADKIT_HOME` and the directories under it.
- `~/.config/openadkit/<deployment>.env`, and the `results` and `recordings`
  directories of the output directory.
- These settings: the data paths, `VEHICLE_MODEL`, `SENSOR_MODEL`, `VEHICLE_ID`,
  `CYCLONEDDS_NETWORK_INTERFACE`, `REMOTE_DISPLAY`, `REMOTE_PASSWORD`,
  `RVIZ_CONFIG`, `RVIZ_GPU`, `WEBSOCKIFY_BIND`, `NOVNC_CERT` and `NOVNC_KEY`.
- What is on the host: a release reads the run records, downloaded data and
  built workspaces of every other release of its major version. A kit on an
  older release can share the host with a newer one.

### Images

- The names of the component images, their release tags and latest
  [aliases](../deployments/components.md#tag-reference), and the image a kit
  builds its workspace in.
- The entrypoint `/opt/openadkit/entrypoint.sh`: it runs the command as the host
  user (`HOST_UID`, `HOST_GID`), with ROS, Autoware and the overlay workspace
  sourced and the config overrides applied.
- The Autoware packages that the deployments run, in the image that
  [Components](../deployments/components.md) names. They change only with the
  Autoware release; the notes say which packages Autoware removed.

### Releases

- The installer, with `install`, `upgrade`, `uninstall` and `setup`, and the
  `openadkit-vX.Y.Z.tar.gz` bundle.
- `version`, `bundles`, `evidence` and `bom` in `release-metadata.json`.

## Experimental

These work, but may change in a minor release:

- [Split-host](../deployments/split-host.md): `--role`, `roles` in
  `deployment.json`, the Compose files of a role and the Zenoh bridge
- [Instances](../getting-started/cli.md#several-at-once): `--instance` and the
  name of an instance's network
- [AutoSD](../platforms/autosd.md): `platforms/autosd/` and the units it
  generates
- The [Diffusion Planner](../deployments/planning-simulation.md#gpu-mode):
  `planning-simulation --gpu`

## Not Covered

- The options of `openadkit new` and the files it writes. A kit you have made
  does not depend on them. (In v2.0.0 the options were covered.)
- Messages, tables and other output for people.
- The output of `openadkit config`, which is Docker Compose's.
- A release's own `openadkit.json` and `deployment.json`.
- Services that are not Autoware's, such as a simulator's, and Autoware packages
  that no deployment runs.
- The other settings in `settings.env`: most are arguments of Autoware's launch
  files.
- The other fields of `release-metadata.json`, and image labels.
- Everything under `.github/`, and what runs a source checkout, such as
  `OPENADKIT_BUILD`.
- Anything else that this page does not list.
