# Configuration

`openadkit config` lists, finds and changes everything a deployment is
configured with. You do not need to know where a value lives: the command
finds it by name and writes the change to the right file.

| Kind | Named | Where it lives |
| --- | --- | --- |
| Setting | `VEHICLE_MODEL` | A [settings file](cli.md#settings) |
| Launch argument | `<service>:<argument>`, such as `planning:module_preset` | The service's `<SERVICE>_LAUNCH_ARGS` setting, in a settings file |
| Node parameter | `<node>:<parameter>`, with the node's full name | A [config override](../kits/kit-guide.md#2-config-overrides) of the file the node reads it from |

## Find

```bash
openadkit config planning-simulation                     # every setting, the file that sets it and its value
openadkit config planning-simulation --find stop_margin  # everything with "stop_margin" in its name
openadkit config planning-simulation --service planning  # planning's launch arguments and nodes
openadkit config planning-simulation --node <node>       # a node's parameters and the file each comes from
```

`--find` answers with the kind, the name to pass to `--set`, the value and
what sets it:

```text
KIND       NAME                                                                    VALUE  SET BY
parameter  /planning/.../motion_velocity_planner:obstacle_stop.stop_planning.stop_margin  5.0    autoware_planning_config/config/.../obstacle_stop.param.yaml
```

The launch arguments, the nodes and their parameters are read from each
service's image: the CLI evaluates the service's launch files there without
starting a process. It takes a few seconds, needs no running deployment, and
skips a service whose image is not pulled yet.

- **A node is named in full**, as `--service` and `--find` print it.
- **A node without a name in the launch files** takes its name from its code.
  It is listed by its namespace and its executable, such as
  `/localization/pose_twist_fusion_filter/@autoware_ekf_localizer_node`.
- **A parameter can come from no file:** the launch files pass it directly,
  such as a frame or a topic name. It shows as set by `the launch files`. When
  the launch files read a whole group of them from one file, that file is
  named.

While the deployment runs, `--node` adds a `RUNNING` column. It is empty where
the running node has the configured value, shows the node's value where it
differs, and says `not read` for a parameter of a file that the node does not
declare. A node without a name in the launch files has no such column.

## Change

```bash
openadkit config planning-simulation --set VEHICLE_MODEL=my_vehicle
openadkit config planning-simulation --set control:lateral_controller_mode=pure_pursuit
openadkit config planning-simulation --set <node>:obstacle_stop.stop_planning.stop_margin=3.0
openadkit config planning-simulation --unset control:lateral_controller_mode
openadkit restart                                        # apply a change to the running deployment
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

Settings and config overrides have the same layers, and a later one wins:

| Layer | Its files | `--set` writes there |
| --- | --- | --- |
| The deployment of the release | `deployments/<name>/` in the release | Never |
| A kit | `settings.env` and `config/autoware/` at the kit's root | In a kit, by default |
| One deployment of a kit | The same two under the kit's `deployments/<name>/` | With `--layer deployment` |
| This host | The same two under `~/.config/openadkit/<deployment>/` | Outside a kit, and with `--layer host` |

When a later layer sets the same setting or launch argument, the command says
so: that one wins.

The host's files are kept across upgrades. A host settings file at the path it
had before, `~/.config/openadkit/<deployment>.env`, is still read, before the
new one, and every command that reads it says where to move it.

## What Is Checked

- **A setting name the deployment does not use**, in the host settings file:
  every command that reads the settings warns. Compose would ignore it.
- **A launch argument** of a kit or the host: `validate`, `run` and `restart`
  refuse one that the service's command already passes, and warn about one the
  launch files do not declare.
- **A config override of a file no node reads:** a parameter file can exist in
  two packages while the nodes are given one. `validate` names an override of
  the other copy, with the file the nodes read.
- **A config override without a counterpart** in the images: `run` names it
  once the services are up.

## Limits

- A value with a backslash, or with both kinds of quote, is not written by
  `--set`: edit the file.
- A `<SERVICE>_LAUNCH_ARGS` line that is built on other settings, such as
  `${VEHICLE_MODEL}`, is not edited by argument: edit the file.
- A settings file of a kit that sets a name the deployment does not use gets
  no warning; the host settings file does.
- A config override file the command edits is written again as YAML, without
  the comments it had.
- To try a node parameter on the running deployment only, set it with
  `openadkit shell <service> ros2 param set <node> <parameter> <value>`. Only a
  node that applies parameter changes uses the new value, and a restart drops
  it.
