# Configuration

`openadkit config` lists, finds and changes everything a deployment is
configured with. You do not need to know where a value lives: the command
finds it by name and writes the change to the right file.

| Kind | Named | Where it lives |
| --- | --- | --- |
| Setting | `VEHICLE_MODEL` | A [settings file](cli.md#settings) |
| Launch argument | `<service>:<argument>`, such as `planning:module_preset` | The service's `<SERVICE>_LAUNCH_ARGS` setting, in a settings file |
| Node parameter | `<service>:<node>:<parameter>`, such as `planning:motion_velocity_planner:obstacle_stop.stop_planning.stop_margin` | A [config override](../kits/kit-guide.md#2-config-overrides) of the file the node reads it from |

## Find

```bash
openadkit config planning-simulation                     # every setting, the file that sets it and its value
openadkit config planning-simulation --find stop_margin  # everything with "stop_margin" in its name
openadkit config planning-simulation --service planning  # planning's launch arguments and nodes
openadkit config planning-simulation --node planning:motion_velocity_planner  # a node's parameters and the file each comes from
```

`--find` answers with the kind, the name to pass to `--set`, the value and
what sets it:

```text
KIND       NAME                                                                      VALUE  SET BY
parameter  planning:motion_velocity_planner:obstacle_stop.stop_planning.stop_margin  5.0    autoware_planning_config/config/.../obstacle_stop.param.yaml
```

The launch arguments, the nodes and their parameters are read from each
service's image: the CLI evaluates the service's launch files there without
starting a process. It takes a few seconds, needs no running deployment, and
skips a service whose image is not pulled yet or whose launch files cannot be
read, and names it.

- **A node is named by its service and the end of its name** that no other
  node of the service has, as `--service` and `--find` print it, such as
  `planning:motion_velocity_planner`. Where several nodes share an end, the
  name keeps more of it: `sensing:left/velodyne_ros_wrapper_node`. The full
  name works too: `planning:/planning/scenario_planning/lane_driving/motion_planning/motion_velocity_planner`.
- **A node without a name in the launch files** takes its name from its code.
  It is listed by its executable, such as
  `localization:@autoware_ekf_localizer_node`.
- **A parameter can come from no file:** the launch files pass it directly,
  such as a frame or a topic name. It shows as set by `the launch files`. When
  the launch files read a whole group of them from one file, that file is
  named.

While the deployment runs, `--node` adds a `RUNNING` column. It is empty where
the running node has the configured value, shows the node's value where it
differs, and says `not read` for a parameter of a file that the node does not
declare. A node without a name in the launch files has no such column.

## Change

A change is kept in a kit, so make one first: `openadkit new my-kit`. In it,
a command without a deployment changes the kit, for all of its deployments,
and one with a deployment changes that deployment only.

```bash
openadkit config --set VEHICLE_MODEL=my_vehicle                            # every deployment of the kit
openadkit config --set control:lateral_controller_mode=pure_pursuit
openadkit config --set planning:motion_velocity_planner:obstacle_stop.stop_planning.stop_margin=3.0
openadkit config <deployment> --set planning:module_preset=mine           # this deployment only
openadkit config --unset control:lateral_controller_mode
openadkit restart                                                          # apply a change to the running deployment
```

- **A setting** is what is not a launch argument of one service: a host path,
  an option of Open AD Kit's own services, or a value that several services
  share, such as `VEHICLE_MODEL`. It is written to a settings file. A name the
  deployment does not use is refused.
- **A launch argument** is written to the service's `<SERVICE>_LAUNCH_ARGS`
  setting, such as `CONTROL_LAUNCH_ARGS=lateral_controller_mode:=pure_pursuit`.
  The file holds only its own arguments: a file read later adds arguments and
  replaces those of the same name. An argument that the service's command
  passes itself is refused: Open AD Kit sets it, or a shared setting does, and
  the error names that setting.
- **A node parameter** is written as a config override of the file the node
  reads it from. The override holds only the changed parameters and keeps the
  parameter's type. It changes the file, so it changes the parameter for every
  node that reads it there, and the command names those nodes. A parameter the
  launch files pass directly without a file is refused.
- **`--unset`** removes the setting, the argument or the parameter from the
  file `--set` would write. What an earlier layer gives then applies again.

### Where a Change Is Written

**A change is written to a kit.** The release's own deployments are not
changed: `--set` outside a kit says to make one with `openadkit new`.

| Files | Where | `--set` writes there |
| --- | --- | --- |
| The release's deployment | `deployments/<name>/` in the release | Never |
| The kit | `settings.env` and `config/autoware/` at the kit's root | Without a deployment: `openadkit config --set ...` |
| One deployment of the kit | The same two under the kit's `deployments/<name>/` | With one: `openadkit config <deployment> --set ...` |

They are read in this order, and a later one wins. When a later file sets the
same setting, launch argument or node parameter, the command says so.

### For One Run

A setting given in the shell wins over every file, for that run:

```bash
MAP_PATH=/mnt/maps/my_town openadkit run planning-simulation
PLANNING_LAUNCH_ARGS=module_preset:=mine openadkit run planning-simulation
```

It is the way to give a host's own path or a password without a kit, and what
does not belong in a kit's repository. A launch arguments setting adds to the
files' arguments there, too. A command names what it takes from the shell.
`restart` gives the same settings again, from any terminal, until `stop`; a
setting the shell gave wins over a later change in a kit.

## What Is Checked

- **A setting name the deployment does not use** is refused by `--set`.
- **A setting of v2.2.0 that is a launch argument now,** such as
  `LATERAL_CONTROLLER_MODE`: `validate`, `run` and `restart` name the launch
  argument to set instead, and `--set` refuses the old name.
- **A launch argument** of a kit or the shell: `validate`, `run` and `restart`
  refuse one that the service's command already passes, and warn about one the
  launch files do not declare.
- **A value the launch files cannot be read with,** such as a controller that
  has no parameter file or a vehicle whose package is not built: `--set` reads
  the launch files of each service that the changed setting or argument
  reaches, without starting them. It refuses the change when they could be read
  before it, and names what the launch system says is wrong. `validate`, `run`
  and `restart` warn about it.
- **A node parameter's type:** `--set` refuses a value of another type than
  the parameter's, such as text for a number. Its range is not checked.
- **A config override of a file no node reads:** a parameter file can exist in
  two packages while the nodes are given one. `validate` names an override of
  the other copy, with the file the nodes read.
- **A config override without a counterpart** in the images: `run` names it
  once the services are up.

## Limits

- The pinned release runs a kit, so in a kit that pins v2.2.0 or older,
  `openadkit config` prints the Compose model and takes no `--find` or
  `--set`. Pin a newer release to use them.
- A value with a backslash, or with both kinds of quote, is not written by
  `--set`: edit the file.
- A kit can replace a launch argument its base passes, but not drop it: the
  `<SERVICE>_LAUNCH_ARGS` of all files merge by argument name.
- `--find`, `--service` and `--node` miss a node that an event handler starts:
  the launch files are read without starting a process.
- A `<SERVICE>_LAUNCH_ARGS` line that is built on other settings, such as
  `${VEHICLE_MODEL}`, is not edited by argument: edit the file.
- A settings file of a kit that sets a name the deployment does not use gets
  no warning, unless it is a setting of v2.2.0 that is a launch argument now.
- A config override file the command edits is written again as YAML, without
  the comments it had.
- Without a deployment, a change is checked against the first deployment of
  the kit that has the name: the launch files of the others are not read.
- A hand-written override with a wildcard section, such as `/adapi/node/*`,
  can hold a value that the node's own section in the image replaces. `--set`
  edits that section and does not say so.
- To try a node parameter on the running deployment only, set it with
  `openadkit shell <service> ros2 param set <node> <parameter> <value>`. Only a
  node that applies parameter changes uses the new value, and a restart drops
  it.
