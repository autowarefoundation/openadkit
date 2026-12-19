# Manifest and Output

The fields of a kit's manifest and of the CLI's JSON output.
[Compatibility](../releases/compatibility.md) says what stays the same between
releases.

## Kit Manifest

A kit's `openadkit.json`:

| Field | Meaning |
| --- | --- |
| `schemaVersion` | `2` |
| `kind` | `kit` |
| `extends` | The release the kit pins, as `vX.Y.Z`, or the path of a source checkout |
| `deployments` | The kit's deployments by name, each a [deployment entry](#deployment-entry) |
| `externalImages` | Images the kit uses, by Compose variable name; see [External Images](#external-images) |

## Deployment Entry

Only `base` is required; the rest comes from the base.

| Field | Meaning |
| --- | --- |
| `base` | The deployment of the release that this one runs |
| `description` | One line, which `openadkit list` shows |
| `waitTimeout` | Seconds the services may take to become ready |
| `requirements` | Where it runs; see [Requirements](#requirements) |
| `data` | What `run` and `fetch` download; see [Data](#data) |
| `verify` | What `run --verify` runs; see [Verify Step](#verify-step) |

For example, a Logging Simulation with a recording and a test of its own:

```json
"my-kit-logging-simulation": {
  "base": "logging-simulation",
  "description": "My vehicle on a recorded drive",
  "data": [
    {
      "name": "my-drive",
      "kind": "zip",
      "destinationEnv": "ROSBAG_PATH",
      "url": "https://example.com/my-drive.zip",
      "sha256": "<64 hex digits>",
      "expectedRoot": "my-drive",
      "requiredFiles": ["metadata.yaml"]
    }
  ],
  "verify": {
    "service": "api",
    "command": ["ros2", "topic", "echo", "--once", "/my_vehicle/status"]
  }
}
```

A deployment of the release holds the same fields, except `base`, in its
`deployment.json`. It can also hold `roles`, for
[split-host](../deployments/split-host.md) (experimental), and
`evidence.exempt`, the reason it has no [evidence](../releases/evidence.md). A
kit deployment has neither.

### Requirements

| Field | Meaning |
| --- | --- |
| `architectures` | `amd64`, `arm64` or both |
| `rosDistros` | `humble`, `jazzy` or both |
| `gpu` | `none`: no GPU mode. `optional`: `--gpu` selects it. `required`: always on a GPU |
| `gpuArchitectures` | The architectures of the GPU mode, when fewer than `architectures` |

A kit can only narrow its base: fewer architectures or distros, or `gpu` as
`none` or `required` where the base says `optional`.

### Data

A list of resources, each one directory on the host:

| Field | Meaning |
| --- | --- |
| `name` | Its name, unique in the deployment |
| `destinationEnv` | The setting that holds the directory's path, such as `MAP_PATH` |
| `kind` | `zip`, one archive, or `files`, a list of files |
| `url`, `sha256` | For `zip`: the archive and its checksum |
| `expectedRoot` | For `zip`: the archive's one top-level directory, whose contents become the resource |
| `files` | For `files`: each has a `path` in the resource, and one of `url`, `source` (a file of the kit, relative to the manifest) or `content` (the text itself). `url` and `source` need a `sha256` |
| `requiredFiles` | Paths that must exist and not be empty. For `files`, all of them unless you name fewer |
| `gpu` | `true`: only the GPU mode uses it |
| `roles` | In a release only: the split-host roles that use it |

A resource with the `destinationEnv` of one of the base's replaces it. Give it a
directory of its own: set that variable in `deployments/<name>/settings.env`. A
URL is `https`, `http` or `file`.

### Verify Step

| Field | Meaning |
| --- | --- |
| `service` | The service that decides |
| `command` | The command to run in it, as a list of words. Without one, the step waits for the service to exit and takes its exit status |

## External Images

Each entry is named after the Compose variable that receives it, and holds one
of:

| Field | Meaning |
| --- | --- |
| `ref` | An image pinned by digest (`…@sha256:…`), for every ROS distro |
| `distros` | One such image per ROS distro |

`DEVEL_IMAGE` and `DEVEL_GPU_IMAGE` are the images that `openadkit build` and
`openadkit build --gpu` compile in. A release sets them, and a kit can pin its
own.

### Component Images

A release sets these variables to its images. An entry with the same name
replaces that image:

- `SENSING_PERCEPTION_IMAGE`, `LOCALIZATION_MAPPING_IMAGE`, `PLANNING_IMAGE`,
  `CONTROL_IMAGE`, `VEHICLE_SYSTEM_IMAGE`, `SIMULATOR_IMAGE`, `VISUALIZER_IMAGE`
- `SENSING_PERCEPTION_GPU_IMAGE`, `PLANNING_GPU_IMAGE`: for the GPU mode

## JSON Output

Each document carries `schemaVersion: 1`.

### `list --json`

`deployments` is a list of:

| Field | Meaning |
| --- | --- |
| `name`, `description` | The deployment's name and its one line |
| `requirements` | Its [requirements](#requirements) |
| `modified` | Whether a release's deployment differs from the files it came with. `null` in a source checkout and for a kit |
| `error` | Only when the deployment cannot be read: the other fields but `name` are then `null` |

### `version --json`

| Field | Meaning |
| --- | --- |
| `kind` | `release`, `source` or `kit` |
| `version` | The release; in a kit, the one it pins. `null` in a source checkout |
| `commit` | The commit of a source checkout, also of one a kit extends; else `null` |
| `extends` | In a kit, what its manifest pins; else `null` |
| `bom` | What the release runs: `autoware` (`version`, `ref`, `lockSha256`, and `backports` if it has any, each with `repository`, `subject` and `upstream`), `images` per ROS distro, and `externalImages` |

### `validate --json`

It covers one deployment, so name one in a kit with several.

| Field | Meaning |
| --- | --- |
| `deployment` | The deployment's name. If `valid` is `false`, the argument as given, or `null` without one |
| `valid` | `false`, with an `error`, when it cannot run as asked: the fields below are then missing |
| `base` | A kit deployment's base, else `null` |
| `rosDistro`, `gpu`, `role` | How it was validated; `gpu` is `true` for the GPU mode |
| `dataValid` | With `--data`, whether every resource can be used; else `null` |
| `data` | With `--data`, the `name` and `status` of each resource: `ok`, `missing`, `incomplete`, `outdated`, or `own` for a directory of yours |

### `results/run.json`

Each `run` writes it to the deployment's output directory. `restart` does not
change it.

| Field | Meaning |
| --- | --- |
| `deployment`, `role`, `rosDistro`, `gpu` | What ran |
| `instance` | The number of a copy run with `--instance`; else `null` |
| `version`, `extends` | The release, and what a kit pins |
| `images` | The image of each service. For one the kit builds, the ID of the built image |
| `modelSha256` | The digest of the resolved Compose model |
| `configSha256` | The digests of the config overrides: `base`, `kit` and `deployment` |
| `overlaySha256` | The digest of the overlay workspace, without its `build` and `log` directories |
| `readySeconds` | Seconds from pulling missing images until the services were ready |
| `verify` | With `--verify`, the step's `service`, `seconds`, `exitCode` and `result`: `PASSED` or `FAILED` |
