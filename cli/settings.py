"""A deployment's settings: its env files, the shell and what the CLI sets."""

from __future__ import annotations

import dataclasses
import functools
import os
import re
import shlex
import subprocess
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from catalog import (
    Catalog,
    Deployment,
    data_root,
    default_ros_distro,
    host_architecture,
    state_root,
)
from manifest import OpenADKitError, Unsupported

# Compose settings the CLI passes itself; a shell export must not change them.
COMPOSE_CONTROL_ENV = {
    "COMPOSE_ENV_FILES",
    "COMPOSE_FILE",
    "COMPOSE_PROFILES",
    "COMPOSE_PROJECT_NAME",
}

# What Compose adds to `config --environment` on its own.
COMPOSE_OWN_SETTINGS = {"COMPOSE_PROJECT_NAME", "PWD"}

SETTING_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# An assignment in an env file.
SETTING_LINE = re.compile(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")
# A name Compose interpolates, ${NAME}, with the default of ${NAME:-default}
# or ${NAME-default}. $${NAME} is the container's own variable.
REFERENCE = re.compile(r"(?<!\$)\$\{([A-Za-z_][A-Za-z0-9_]*)(?::?-([^}]*)\})?")
# A file a Compose or env file names: what it includes, extends, loads or mounts.
FILE_REFERENCE = re.compile(r"[\w${}./-]+\.(?:ya?ml|env)\b")
# Where a launch argument comes from when the shell passes it, in place of a settings file.
SHELL = Path("the shell")
# A value a settings file holds without quotes.
PLAIN_VALUE = re.compile(r"[A-Za-z0-9_./:@%+,=-]*")

# The settings of v2.2.0 and older that only renamed one launch argument of one
# service, by the launch argument each is now, as `config --set` takes it.
MOVED_SETTINGS = {
    "CHECK_EXTERNAL_EMERGENCY_HEARTBEAT": "control:check_external_emergency_heartbeat",
    "LATERAL_CONTROLLER_MODE": "control:lateral_controller_mode",
    "LONGITUDINAL_CONTROLLER_MODE": "control:longitudinal_controller_mode",
    "CONTROL_MODULE_PRESET": "control:module_preset",
    "LANELET2_MAP_FILE": "map:lanelet2_map_file",
    "POINTCLOUD_MAP_FILE": "map:pointcloud_map_file",
    "LIDAR_DETECTION_MODEL": "perception:lidar_detection_model",
    "OCCUPANCY_GRID_MAP_METHOD": "perception:occupancy_grid_map_method",
    "ENABLE_ALL_MODULES_AUTO_MODE": "planning:enable_all_modules_auto_mode",
    "IS_SIMULATION_MODE": "planning:is_simulation",
    "PLANNING_MODULE_PRESET": "planning:module_preset",
    "PLANNING_SETTING": "planning:planning_setting",
    "LAUNCH_SENSING_DRIVER": "sensing:launch_sensing_driver",
    "LAUNCH_DUMMY_PERCEPTION": "simulated-perception:launch_dummy_perception",
    "LAUNCH_OCCUPANCY_GRID_MAP": "simulated-perception:launch_occupancy_grid_map",
    "PERCEPTION_ENABLE_DETECTION_FAILURE": "simulated-perception:perception/enable_detection_failure",
    "PERCEPTION_ENABLE_OBJECT_RECOGNITION": "simulated-perception:perception/enable_object_recognition",
    "PERCEPTION_USE_BASE_LINK_Z": "simulated-perception:perception/use_base_link_z",
    "SENSING_VISIBLE_RANGE": "simulated-perception:sensing/visible_range",
    "USE_POINTCLOUD_CONTAINER": "simulated-perception:use_pointcloud_container",
    "INITIAL_ENGAGE_STATE": "simulator:initial_engage_state",
    "LAUNCH_DUMMY_DOORS": "simulator:launch_dummy_doors",
    "LAUNCH_DUMMY_VEHICLE": "simulator:launch_dummy_vehicle",
    "LAUNCH_SCENARIO_SIMULATOR_V2_ADAPTER": "simulator:launch_scenario_simulator_v2_adapter",
    "LOCALIZATION_SIM_MODE": "simulator:localization_sim_mode",
    "LAUNCH_DUMMY_DIAG_PUBLISHER": "system:launch_dummy_diag_publisher",
    "LAUNCH_SYSTEM_MONITOR": "system:launch_system_monitor",
    "LAUNCH_VEHICLE_INTERFACE": "vehicle:launch_vehicle_interface",
}


def defined_names(path: Path) -> list[str]:
    """The settings an env file assigns, in order."""
    return [match.group(1) for line in path.read_text().splitlines() if (match := SETTING_LINE.match(line))]


def setting_sources(deployment: Deployment, gpu: bool) -> dict[str, Path]:
    """The env file that sets each setting: the last one, as Compose reads them."""
    return {name: path for path in deployment.env_files(gpu) for name in defined_names(path)}


def setting_files(deployment: Deployment) -> set[Path]:
    """The deployment's env files and Compose files, for every role and GPU
    mode, and every file they include, extend, load or mount."""
    todo = deployment.env_files(True)
    todo += {
        path for role in (None, *deployment.roles) for gpu in (False, True)
        for path in deployment.compose_files(gpu, role)
    }
    found: set[Path] = set()
    while todo:
        path = todo.pop()
        if path in found or not path.is_file():
            continue
        found.add(path)
        for reference in FILE_REFERENCE.findall(path.read_text(errors="ignore")):
            # A kit includes its base's Compose file through the base's directory.
            for name, value in deployment.kit_environment.items():
                reference = reference.replace(f"${{{name}}}", value)
            todo.append((path.parent / reference).resolve())
    return found


def known_settings(deployment: Deployment, pinned: bool = False) -> dict[str, str | None]:
    """Every setting the deployment's env files set or its Compose files
    read, with the default a Compose file gives it, if one does. Not those
    the CLI sets itself, nor, in a release, the images it pins."""
    known: dict[str, str | None] = {name: None for path in deployment.env_files(True) for name in defined_names(path)}
    for path in setting_files(deployment):
        for match in REFERENCE.finditer(path.read_text(errors="ignore")):
            if known.get(match.group(1)) is None:
                known[match.group(1)] = match.group(2)
    return {
        name: default for name, default in known.items()
        if name != "ROS_DISTRO" and not name.startswith("OPENADKIT_") and not (pinned and name.endswith("_IMAGE"))
    }


def moved_settings(deployment: Deployment) -> dict[str, str]:
    """MOVED_SETTINGS, without one that a kit's own files still read, such as
    its Compose file: there it sets what it always did."""
    texts = [path.read_text(errors="ignore") for path in setting_files(deployment)]
    return {
        name: argument for name, argument in MOVED_SETTINGS.items()
        if not any(re.search(rf"(?<!\$)\$\{{?{name}\b", text) for text in texts)
    }


def builds_on_others(path: Path, name: str) -> bool:
    """Whether the file gives the setting a value that Compose fills in, such
    as one with ${VEHICLE_MODEL}: written again, it would hold what that is now."""
    lines = path.read_text().splitlines() if path.is_file() else []
    return any("$" in line for line in lines if (match := SETTING_LINE.match(line)) and match.group(1) == name)


def edit_settings_file(path: Path, assignments: dict[str, str], removals: list[str]) -> None:
    """Set and remove settings in a settings file, keeping its other lines."""
    lines = path.read_text().splitlines() if path.is_file() else []

    def assigns(line: str, name: str) -> bool:
        match = SETTING_LINE.match(line)
        return match is not None and match.group(1) == name

    for name in removals:
        if not any(assigns(line, name) for line in lines):
            raise OpenADKitError(f"{path} does not set {name}")
        lines = [line for line in lines if not assigns(line, name)]
    for name, value in assignments.items():
        # Compose reads a value as it is inside single quotes, or inside
        # double quotes when it holds nothing those give a meaning to.
        quote = "" if PLAIN_VALUE.fullmatch(value) else next(
            (quote for quote, special in (("'", r"['\\\n]"), ('"', r'["$\\\n]')) if not re.search(special, value)), None)
        if quote is None:
            raise OpenADKitError(f"{name}: put a value with both kinds of quote, a backslash or a line break in {path} yourself")
        entry = f"{name}={quote}{value}{quote}"
        index = next((index for index, line in enumerate(lines) if assigns(line, name)), len(lines))
        lines = [line for line in lines if not assigns(line, name)]
        lines.insert(index, entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{line}\n" for line in lines))
    _env_file_settings.cache_clear()


def compose_environment(files: Iterable[Path], environment: dict[str, str], cwd: Path) -> dict[str, str]:
    """The settings of env files as Compose reads them.

    The empty project leaves out the deployment's own required variables.
    """
    command = ["docker", "compose", "--project-name", "openadkit-settings", "--file", "-"]
    for path in files:
        command.extend(("--env-file", str(path)))
    try:
        result = subprocess.run(
            [*command, "config", "--environment"],
            input="services: {}\n", capture_output=True, text=True, cwd=cwd, env=environment,
        )
    except OSError as error:
        raise OpenADKitError("Docker is unavailable. Run: openadkit setup") from error
    if result.returncode != 0:
        raise OpenADKitError(f"could not read the settings: {result.stderr.strip()}")
    return dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)


@functools.cache
def _env_file_settings(files: tuple[Path, ...]) -> dict[str, str]:
    # The process environment beats an env file in Compose, so only a clean
    # one shows what the files set. A value built on the shell stays blank
    # here; resolve resolves those.
    clean = {
        name: value for name, value in os.environ.items()
        if name in ("HOME", "PATH") or name.startswith("DOCKER_")
    }
    return {
        name: value
        for name, value in compose_environment(files, clean, Path("/")).items()
        if name not in clean and name not in COMPOSE_OWN_SETTINGS and not name.startswith("DOCKER_CLI_")
    }


def launch_argument_layers(
    deployment: Deployment, gpu: bool, environment: dict[str, str] | None = None
) -> dict[str, dict[Path, list[str]]]:
    """The words each env file gives each <SERVICE>_LAUNCH_ARGS setting, in
    the order Compose reads the files.

    With an environment, as Compose resolves them in it, a value built on the
    shell or on what the CLI sets included, and only the settings that more
    than one of them sets: Compose resolves the others itself.

    The shell comes last, as SHELL: there, too, a setting adds arguments.
    """
    files = deployment.env_files(gpu)
    setters = {path: {name for name in defined_names(path) if name.endswith("_LAUNCH_ARGS")} for path in files}
    shell = {name: value for name, value in os.environ.items() if name.endswith("_LAUNCH_ARGS")}
    if environment is not None:
        counts = Counter(name for names in (*setters.values(), shell) for name in names)
        setters = {path: {name for name in names if counts[name] > 1} for path, names in setters.items()}
        shell = {name: value for name, value in shell.items() if counts[name] > 1}
        # The shell's value of a setting would stand in for every file's.
        environment = {name: value for name, value in environment.items() if not name.endswith("_LAUNCH_ARGS")}
    layers: dict[str, dict[Path, list[str]]] = {}
    for index, path in enumerate(files):
        names = setters[path]
        # A value can build on a setting of an earlier file.
        prefix = files[: index + 1]
        values = {} if not names else (
            _env_file_settings(tuple(prefix)) if environment is None
            else compose_environment(prefix, environment, deployment.working_directory)
        )
        for name in names:
            layers.setdefault(name, {})[path] = split_launch_arguments(path, name, values.get(name, ""))
    for name, value in shell.items():
        layers.setdefault(name, {})[SHELL] = split_launch_arguments(SHELL, name, value)
    return layers


def split_launch_arguments(path: Path, name: str, value: str) -> list[str]:
    try:
        return shlex.split(value)
    except ValueError as error:
        raise OpenADKitError(f"{path}: {name}: {error}") from error


def launch_arguments(
    deployment: Deployment, gpu: bool, environment: dict[str, str] | None = None
) -> dict[str, dict[str, tuple[str, Path]]]:
    """The words of each <SERVICE>_LAUNCH_ARGS setting, name:=value by its
    name, each with the env file that gives it. A later file adds arguments
    and replaces those of the same name, where Compose alone would replace the
    setting whole."""
    return {
        name: {word.partition(":=")[0]: (word, path) for path, words in files.items() for word in words}
        for name, files in launch_argument_layers(deployment, gpu, environment).items()
    }


def host_user_environment() -> dict[str, str]:
    """Host user ids, so files written to host mounts belong to the user.

    ``shared/runtime.env`` passes them to the Open AD Kit images as
    ``HOST_UID``/``HOST_GID``; the upstream scenario runner uses them as ``user:``.
    """
    return {"OPENADKIT_UID": str(os.getuid()), "OPENADKIT_GID": str(os.getgid())}


@dataclass(frozen=True)
class Selection:
    """How a command runs a deployment, with its settings resolved as Compose resolves them."""

    ros_distro: str
    gpu: bool
    role: str | None
    # What the CLI sets: distro, host user, mounts, images, role network, and
    # a launch arguments setting of several env files as they give it together.
    injections: dict[str, str]
    # Every env-file setting and injection, as Compose interpolates them.
    environment: dict[str, str]
    # Data-only selections: the settings a GPU run sees, so GPU-only data
    # goes where a GPU run mounts it. None when no GPU-only data is selected.
    gpu_environment: dict[str, str] | None = None
    # The deployment's settings that the shell gives. They win over the env
    # files, and `restart` gives them again.
    shell: dict[str, str] = dataclasses.field(default_factory=dict)
    # run --instance N: a copy of the deployment in a network of its own (compose.namespace_file).
    instance: int | None = None

    @property
    def selector(self) -> str:
        """The option the live commands pick this run's project with."""
        if self.instance is not None:
            return f" --instance {self.instance}"
        return f" --role {self.role}" if self.role else ""


def configuration_environment(deployment: Deployment, gpu: bool = False) -> dict[str, str]:
    """What the deployment's env files set, in Compose's file order, without
    the shell, which wins over them for a run."""
    return dict(_env_file_settings(tuple(deployment.env_files(gpu))))


def docker_environment() -> dict[str, str]:
    """The process environment for a docker command, without Compose's own settings."""
    environment = dict(os.environ)
    for name in COMPOSE_CONTROL_ENV:
        environment.pop(name, None)
    return environment


def _compose_environment(injections: dict[str, str]) -> dict[str, str]:
    """Environment Compose uses to interpolate the deployment.

    Compose prefers the process environment over ``--env-file``, so a setting
    the shell gives wins over the env files, which Compose reads itself with
    its own quoting and ``$VAR`` rules. What the CLI sets (distro, component
    images) wins over both.
    """
    return {**docker_environment(), **injections}


def compose_process_environment(deployment: Deployment, selection: Selection) -> dict[str, str]:
    return _compose_environment(selection.injections)


def _require_host_support(deployment: Deployment, distro: str, architecture: str, gpu: bool) -> bool:
    """Whether the run uses the GPU, once the host and distro are supported."""
    requirements = deployment.requirements
    if architecture not in requirements["architectures"]:
        raise Unsupported(
            f"{deployment.name} does not support {architecture}; expected "
            f"{', '.join(requirements['architectures'])}"
        )
    if distro not in requirements["rosDistros"]:
        raise Unsupported(
            f"{deployment.name} does not support ROS distro {distro}; expected "
            f"{', '.join(requirements['rosDistros'])}"
        )
    # A deployment that only runs on a GPU needs no --gpu flag.
    if requirements["gpu"] == "required":
        gpu = True
    if requirements["gpu"] == "none" and gpu:
        raise Unsupported(f"{deployment.name} does not provide a GPU mode")
    if gpu and requirements["gpu"] == "optional" and not deployment.has_gpu_files:
        raise OpenADKitError(f"{deployment.name} declares optional GPU but has no GPU Compose file")
    gpu_architectures = requirements.get("gpuArchitectures")
    if gpu and gpu_architectures is not None and architecture not in gpu_architectures:
        raise Unsupported(
            f"{deployment.name} GPU mode does not support {architecture}; expected "
            f"{', '.join(gpu_architectures)}"
        )
    return gpu


def _injections(
    deployment: Deployment, distro: str, role: str | None, instance: int | None = None
) -> dict[str, str]:
    """What the CLI sets for every command, images aside."""
    # settings.env defaults OUTPUT_HOST_PATH to this directory.
    injections = {
        "ROS_DISTRO": distro,
        # Where run.json goes too. An instance keeps its own beside it, not in
        # it: Scenario Simulation's verdict reads every result below its own.
        "OPENADKIT_RESULTS_DIR": str(deployment.output_directory / (
            "results" if instance is None else f"results-{instance}")),
        # The deployments' data paths build on it (settings.env).
        "OPENADKIT_DATA_DIR": str(data_root()),
        **host_user_environment(),
        **deployment.kit_environment,
        **_overlay_mounts(deployment),
    }
    if role is not None:
        # runtime.env reads this, so each role joins its own DDS domain and
        # two roles on one host stay apart.
        injections["OPENADKIT_ROS_DOMAIN_ID"] = str(deployment.roles[role]["rosDomainId"])
    if role is not None or instance is not None:
        # DDS stays on loopback even when the shell names a LAN interface:
        # roles reach each other only through a service that their own
        # Compose files start, and an instance's network has no LAN interface.
        injections["CYCLONEDDS_NETWORK_INTERFACE"] = "lo"
    return injections


def _overlay_mounts(deployment: Deployment) -> dict[str, str]:
    """Host directories the entrypoint hook layers over Autoware's files.

    Config overrides apply in order: the base a kit builds on, the kit
    (what every deployment of it shares), then this deployment.
    The overlay workspace is sourced on top of Autoware. A missing layer
    mounts an empty directory, so Docker never creates a root-owned one
    in its place.
    """
    empty = state_root() / "empty"

    def layer(path: Path | None) -> str:
        if path is not None and path.is_dir():
            return str(path)
        empty.mkdir(parents=True, exist_ok=True)
        return str(empty)

    return {name: layer(path) for name, path in deployment.overlay_paths.items()}


def _resolved(deployment: Deployment, gpu: bool, injections: dict[str, str], shell: dict[str, str]) -> dict[str, str]:
    """The env-file settings, the shell's and the injections as Compose interpolates them.

    Data paths must match the mounts, so Compose itself interpolates the env
    files (${VAR:-default}, values built on other settings, quoting).
    """
    files = deployment.env_files(gpu)
    resolved = compose_environment(files, _compose_environment(injections), deployment.working_directory)
    settings = {**configuration_environment(deployment, gpu), **shell, **injections}
    return {name: resolved.get(name, value) for name, value in settings.items()}


def require_own_destinations(deployment: Deployment) -> None:
    """A kit's data that replaces its base's needs a directory of its own.

    Left where the base keeps its data, the two would replace each other's
    files on every run of the other.
    """
    base = deployment.base
    if base is None:
        return
    for replaced in deployment.replaced_data:
        variable, gpu = replaced["destinationEnv"], bool(replaced.get("gpu"))
        inherited = _env_file_settings(tuple(path for layer in base.env_layers for path in layer.files(gpu)))
        if configuration_environment(deployment, gpu).get(variable) == inherited.get(variable):
            own = next(item["name"] for item in deployment.data if item["destinationEnv"] == variable)
            raise OpenADKitError(
                f"data {own} replaces {replaced['name']} of {base.name}, but {variable} still names "
                f"that deployment's directory; set {variable} in deployments/{deployment.name}/settings.env"
            )


def resolve(
    deployment: Deployment,
    catalog: Catalog,
    ros_distro: str | None = None,
    gpu: bool = False,
    *,
    role: str | None = None,
    instance: int | None = None,
    data_only: bool = False,
) -> Selection:
    """How to run the deployment on this host, with every setting resolved.

    data_only (fetch, clean) needs only where the data goes, GPU-only data
    included: it skips the host requirements and the images, so a host or
    distro the deployment does not run on can still fetch or clean its data.
    """
    if role is not None and role not in deployment.roles:
        valid = ", ".join(sorted(deployment.roles)) if deployment.roles else "none"
        raise OpenADKitError(f"{deployment.name} has no role {role}\navailable roles: {valid}")
    if instance is not None:
        if role is not None:
            raise OpenADKitError("--instance is for single-host: a role reaches its other hosts over the host network")
        if instance < 1:
            raise OpenADKitError("--instance must be 1 or more")
    require_own_destinations(deployment)
    distro = ros_distro or default_ros_distro(catalog, deployment.requirements["rosDistros"])
    injections = _injections(deployment, distro, role, instance)
    # The desktop session's own, which Compose takes as it is in each shell.
    shell = {
        name: os.environ[name] for name in known_settings(deployment, catalog.pinned)
        if name in os.environ and name not in injections and name not in ("DISPLAY", "XAUTHORITY")
    }
    if data_only:
        environment = _resolved(deployment, False, injections, shell)
        gpu_environment = None
        if any(resource.get("gpu") for resource in deployment.data):
            same_files = deployment.env_files(True) == deployment.env_files(False)
            gpu_environment = environment if same_files else _resolved(deployment, True, injections, shell)
        return Selection(distro, False, role, injections, environment, gpu_environment, shell, instance)

    architecture = host_architecture()
    gpu = _require_host_support(deployment, distro, architecture, gpu)
    images = catalog.component_environment(distro, architecture, gpu)
    images.update(catalog.external_image_environment(distro))
    file_settings = configuration_environment(deployment, gpu)
    if not catalog.pinned:
        # A source checkout may set its own images in the env files or in the
        # shell; Compose reads those itself, ${VAR} and all.
        images = {name: image for name, image in images.items() if name not in file_settings and not os.environ.get(name)}
    injections.update(images)
    merged = launch_arguments(deployment, gpu, _compose_environment(injections))
    injections.update({name: shlex.join(word for word, _ in words.values()) for name, words in merged.items()})

    environment = _resolved(deployment, gpu, injections, shell)
    # A role's required settings may also come from the shell alone, such as
    # an endpoint no env file knows.
    present = {**os.environ, **environment}
    required = deployment.roles[role]["requiredEnv"] if role is not None else []
    missing = [name for name in required if not present.get(name)]
    if missing:
        raise OpenADKitError(
            f"required environment variable(s) are missing: {', '.join(missing)}\n"
            "export them in the shell, or set them in a kit's settings.env"
        )
    return Selection(distro, gpu, role, injections, environment, shell=shell, instance=instance)
