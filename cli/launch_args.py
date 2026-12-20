"""Launch arguments: what each `ros2 launch` service accepts, and the
<SERVICE>_LAUNCH_ARGS setting that passes them, next to the ones its command
passes itself."""

from __future__ import annotations

import dataclasses
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import nodes
import settings
from catalog import Deployment
from compose import docker, image_present, pull_missing, run_compose, say_once
from manifest import OpenADKitError
from settings import Selection, configuration_environment

# Open AD Kit's wrapper of autoware_launch components (deployments/shared/launch).
WRAPPER = "/openadkit/launch/component.launch.py"
# A setting resolved as a marker; a path, so it also stands where a setting names a bind mount.
MARKER = re.compile(r"/@([A-Za-z_][A-Za-z0-9_]*)@")
ARGUMENT_NAME = re.compile(r"[\w./-]+")
# A setting in a launch argument's value, such as vehicle_model:=${VEHICLE_MODEL}.
ARGUMENT_SETTING = re.compile(r":=\S*?(?<!\$)\$\{([A-Za-z_][A-Za-z0-9_]*)")


def passthrough_setting(service: str) -> str:
    return service.upper().replace("-", "_") + "_LAUNCH_ARGS"


@dataclass
class LaunchService:
    name: str
    image: str
    # What `ros2 launch --show-args` reads: a package and a file, or a path.
    launch: list[str]
    # The arguments its command passes, each with the setting that sets it, if one does.
    fixed: dict[str, str | None]
    # The value its command passes for each argument, those of its launch arguments setting included.
    passed: dict[str, str]
    # The words after `ros2 launch`, and the container's environment, as the service runs.
    command: list[str]
    environment: dict[str, str]
    mounts: list[tuple[str, str]]

    @property
    def setting(self) -> str:
        return passthrough_setting(self.name)


def _services(deployment: Deployment, selection: Selection) -> dict[str, Any]:
    return json.loads(run_compose(deployment, selection, ["config", "--format", "json"]).stdout).get("services") or {}


def launch_services(deployment: Deployment, selection: Selection) -> dict[str, LaunchService]:
    """The services whose `ros2 launch` command ends in their <SERVICE>_LAUNCH_ARGS.

    A second model resolves as a marker each setting a launch argument reads,
    so each command shows which setting sets which argument, also in a kit
    that includes its base. Only those: a marker is no number or duration.
    One that a number or a duration reads as well keeps its value, and the
    text of the files tells which argument it sets.
    """
    model = _services(deployment, selection)
    files = configuration_environment(deployment, selection.gpu)
    texts = [path.read_text(errors="ignore") for path in settings.setting_files(deployment)]
    read = {name for text in texts for name in ARGUMENT_SETTING.findall(text)}
    # The CLI's own settings stay real, and so does the shell Compose runs in: a marker is no HOME.
    names = {
        name for name in read
        if name not in selection.injections and not name.startswith("OPENADKIT_") and (name in files or name not in os.environ)
    }
    markers = {name: f"/@{name}@" for name in names | set(map(passthrough_setting, model))}
    unmarked: dict[str, str] = {}
    while True:
        try:
            probe = _services(deployment, dataclasses.replace(selection, injections={**selection.injections, **markers}))
            break
        except OpenADKitError as error:
            refused = set(MARKER.findall(str(error))) & markers.keys()
            if not refused:
                raise
            for name in refused:
                del markers[name]
                unmarked.update(dict.fromkeys(re.findall(rf"([\w.-]+):=\$\{{{name}\}}", "\n".join(texts)), name))
    found = {}
    for name, service in sorted(probe.items()):
        words = service.get("command") or []
        if words[:2] != ["ros2", "launch"] or markers[passthrough_setting(name)] not in words:
            continue
        launch: list[str] = []
        fixed: dict[str, str | None] = {}
        for word in words[2:]:
            argument, separator, value = word.partition(":=")
            if separator:
                marker = MARKER.search(value)
                fixed[argument] = marker.group(1) if marker else unmarked.get(argument)
            elif not MARKER.fullmatch(word):
                launch.append(word)
        resolved = model[name]
        component = next((word.split(":=", 1)[1] for word in resolved["command"] if word.startswith("component:=")), None)
        if launch == [WRAPPER] and component:
            # The wrapper includes the component at runtime, so --show-args reads the component.
            launch = ["autoware_launch", Path(component).name + ".launch.xml"]
        mounts = [
            (volume["source"], volume["target"]) for volume in resolved.get("volumes") or []
            if volume.get("type") == "bind" and Path(volume["source"]).exists()
        ]
        passed = dict(word.split(":=", 1) for word in resolved["command"][2:] if ":=" in word)
        # Compose names the image of a service that only builds one after its project.
        image = resolved.get("image") or f"{deployment.project_name(selection.role, selection.instance)}-{name}"
        found[name] = LaunchService(
            name, image, launch, fixed, passed,
            resolved["command"][2:], resolved.get("environment") or {}, mounts,
        )
    return found


def require_free(service: LaunchService, argument: str) -> None:
    """Refuse a launch argument that the service's launch arguments setting
    cannot pass: a name that is none, or one its command passes itself."""
    if not ARGUMENT_NAME.fullmatch(argument):
        raise OpenADKitError(f"{argument!r} is not a launch argument's name; name one as SERVICE:ARGUMENT")
    if argument in service.fixed:
        setting = service.fixed[argument]
        raise OpenADKitError(
            f"{setting} sets {argument} of {service.name}: set {setting} instead" if setting
            else f"Open AD Kit sets {argument} of {service.name}"
        )


def parse_show_args(text: str) -> dict[str, tuple[str | None, str]]:
    """`ros2 launch --show-args` output: each argument's default and description."""
    arguments: dict[str, tuple[str | None, str]] = {}
    name = None
    for line in text.splitlines():
        heading = re.fullmatch(r"    '(.+)':", line)
        if heading:
            name = heading.group(1)
            arguments[name] = (None, "")
        elif name and line.startswith("        "):
            default, description = arguments[name]
            detail = line.strip()
            value = re.fullmatch(r"\(default: (.*)\)", detail)
            if value:
                # A plain string is quoted; a substitution stays as launch prints it.
                default = value.group(1)
                if re.fullmatch(r"'[^']*'", default):
                    default = default[1:-1]
            elif detail != "no description given":
                description = f"{description} {detail}".strip()
            arguments[name] = (default, description)
    return arguments


def declared(service: LaunchService) -> dict[str, tuple[str | None, str]]:
    """The arguments the service's launch files declare, read in its image
    with its environment, config overrides and overlay workspace."""
    environment = [f"--env={name}={value}" for name, value in service.environment.items()]
    volumes = [option for source, target in service.mounts for option in ("--volume", f"{source}:{target}:ro")]
    result = docker(
        # A source checkout's images are its own builds, never pulled (compose.require_local_images).
        ["docker", "run", "--rm", "--pull", "never", *environment, *volumes, service.image,
         "ros2", "launch", *service.launch, "--show-args"],
        check=False,
    )
    if result.returncode:
        detail = (result.stderr.strip() or result.stdout.strip() or "no output").splitlines()[-1]
        raise OpenADKitError(f"could not read the launch arguments of {service.name}: {detail}")
    return parse_show_args(result.stdout)


def undeclared(service: LaunchService, arguments: list[str]) -> list[str]:
    """Those of the arguments that no launch file of the service declares.
    --show-args misses one in a file whose path only a launch works out, such
    as a sensor kit's, so the launch pass looks for what it does not list."""
    known = declared(service)
    missing = [argument for argument in arguments if argument not in known]
    if missing:
        try:
            included, _ = nodes.probe(service)
        except OpenADKitError:
            included = {}
        missing = [argument for argument in missing if argument not in included]
    return missing


def check(deployment: Deployment, selection: Selection, model: str | None = None) -> None:
    """Refuse a <SERVICE>_LAUNCH_ARGS that is not name:=value pairs or passes
    an argument the service's command already passes. Warn about an argument
    its launch files do not declare: `ros2 launch` ignores an argument nothing
    reads, but a launch file can read one without declaring it.
    The release's own arguments are not looked up: its evidence runs them.

    Given the resolved Compose model, it pulls the images it reads. Without it, it
    skips a service whose image is missing.
    """
    release = {path for layer in (deployment.base or deployment).env_layers for path in layer.files(selection.gpu)}
    # What a kit or the shell passes.
    own: dict[str, list[tuple[str, str]]] = {}
    for name, words in settings.launch_arguments(deployment, selection.gpu).items():
        for argument, (word, source) in words.items():
            if source not in release:
                own.setdefault(name, []).append((argument, word))
    if not own:
        return
    services = {service.setting: service for service in launch_services(deployment, selection).values()}
    problems = []
    wanted: dict[str, list[str]] = {}
    # One for no service of this deployment does nothing.
    for setting in sorted(own.keys() & services.keys()):
        service = services[setting]
        for argument, word in own[setting]:
            if not argument or ":=" not in word:
                problems.append(f"{setting}: {word!r} is not name:=value")
            elif argument in service.fixed:
                via = service.fixed[argument]
                hint = f"set {via} instead" if via else "Open AD Kit sets it"
                problems.append(f"{setting}: {service.name} already passes {argument}; {hint}")
            else:
                wanted.setdefault(setting, []).append(argument)
    if model is not None:
        pull_missing(deployment, selection, model, {services[setting].name for setting in wanted})
    for setting in sorted(wanted):
        if not image_present(services[setting].image):
            say_once(f"note: {setting} not checked: {services[setting].image} is not pulled yet; run checks it")
            del wanted[setting]
    with ThreadPoolExecutor(max_workers=8) as pool:
        missing = pool.map(undeclared, [services[setting] for setting in wanted], wanted.values())
        unread = dict(zip(wanted, missing, strict=True))
    for setting, unknown in sorted(unread.items()):
        service = services[setting]
        if unknown:
            print(
                f"warning: {setting}: the launch files of {service.name} declare no {', '.join(unknown)}, "
                f"so nothing may read it; list them with: openadkit config {deployment.name} --service {service.name}",
                file=sys.stderr,
            )
    if problems:
        raise OpenADKitError("invalid launch arguments:\n  " + "\n  ".join(problems))
