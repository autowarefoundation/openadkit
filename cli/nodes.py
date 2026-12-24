"""The nodes of a deployment and the parameters each is given, read with
launch_probe.py in every launch service's image, and the config overrides that
change them."""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from compose import docker, image_present
from manifest import OpenADKitError

if TYPE_CHECKING:
    from launch_args import LaunchService

PROBE = Path(__file__).with_name("launch_probe.py")
# A file of a package's share directory, which a config override can change.
SHARE_FILE = re.compile(r"/share/([^/]+)/(.+)")
# Runs in an image, which has a YAML parser: argv[1] is an override file's text
# and its changes, each a section of the file, a parameter in it, its new value
# as YAML text (null to remove it) and the value the node has now.
EDIT = r'''
import json, re, sys, yaml
text, changes = json.loads(sys.argv[1])


def fit(value, old):
    # The value in the type the parameter has, or None when it is another type.
    if isinstance(value, str) and re.fullmatch(r"[-+]?(\d+\.?\d*|\.\d+)[eE][-+]?\d+", value):
        value = float(value)
    if isinstance(old, float) and type(value) is int:
        return float(value)
    if isinstance(old, list) and isinstance(value, list):
        items = [fit(item, old[0]) for item in value] if old else value
        return None if None in items else items
    return value if type(value) is type(old) else None


problems = []
try:
    document = yaml.safe_load(text) or {}
    for section, *_ in changes:
        body = document.setdefault(section, {}) or {}
        parameters = body.setdefault("ros__parameters", {}) or {}
        document[section], body["ros__parameters"] = body, parameters
except (yaml.YAMLError, AttributeError, TypeError):
    sys.exit("it is not a parameter file that can be edited: edit it by hand")
for section, name, new, old in changes:
    parameters = document[section]["ros__parameters"]
    *parents, leaf = name.split(".")
    path = [parameters]
    for parent in parents:
        path.append(path[-1].setdefault(parent, {}))
        if not isinstance(path[-1], dict):
            sys.exit(f"{name} is under a value, not under a group, in it: edit it by hand")
    if new is None:
        if leaf not in path[-1]:
            problems.append(f"it does not set {name}")
        path[-1].pop(leaf, None)
        # A parent left empty goes with its last parameter.
        for parent, mapping in zip(reversed(parents), reversed(path[:-1])):
            if not mapping[parent]:
                del mapping[parent]
        continue
    try:
        value = fit(yaml.safe_load(new), old)
    except yaml.YAMLError:
        value = None
    if value is None:
        problems.append(f"{name} is {old!r}, so {new!r} is not a value for it")
    path[-1][leaf] = value
for section in {section for section, *_ in changes}:
    if not document[section]["ros__parameters"]:
        del document[section]
print("RESULT " + json.dumps({"text": yaml.safe_dump(document, sort_keys=False) if document else "", "problems": problems}))
'''


@dataclass
class Parameter:
    value: Any
    # The file that gives the value; None when the launch files pass it and name no file.
    file: str | None
    # The config override layer that sets it, if one does.
    layer: str | None
    # The section of the file that gives the value: the one for every node, or the node's own.
    section: str = "/**"

    @property
    def override(self) -> str | None:
        """Its file as a config override names it: autoware/<package>/<path>."""
        match = SHARE_FILE.search(self.file or "")
        return f"autoware/{match[1]}/{match[2]}" if match else None

    @property
    def source(self) -> str:
        if self.file is None:
            return "the launch files"
        return (self.override or self.file).removeprefix("autoware/") + (f" ({self.layer})" if self.layer else "")


@dataclass
class Node:
    service: LaunchService
    # Its full name, or its namespace and @executable when the launch files give it no name.
    name: str
    parameters: dict[str, Parameter]
    # The shortest end of its name that no other node of its service has (short_name).
    short: str | None = None

    @property
    def label(self) -> str:
        """How a command names it: SERVICE:NODE."""
        return f"{self.service.name}:{self.short or self.name}"


def find_node(found: list[Node], name: str) -> list[Node]:
    """The nodes a name stands for: the node with that full name, or else each
    node whose name ends with it after a slash."""
    exact = [node for node in found if node.name == name]
    return exact or [node for node in found if node.name.endswith(f"/{name}")]


def short_name(node: Node, found: list[Node]) -> str:
    """The shortest end of the node's name that stands for it alone among the
    nodes found, or else its full name."""
    parts = node.name.split("/")
    for start in range(len(parts) - 1, 0, -1):
        end = "/".join(parts[start:])
        if find_node(found, end) == [node]:
            return end
    return node.name


def run_in_image(service: LaunchService, script: str, arguments: list[str]) -> Any:
    """Run a script in the service's image as the service starts, and read its
    RESULT line. Without one, the error is the script's last line."""
    command = ["docker", "run", "--rm", "-i", "--pull", "never", "--network", "none"]
    command += [f"--env={name}={value}" for name, value in service.environment.items()]
    command += [f"--volume={source}:{target}:ro" for source, target in service.mounts]
    result = docker([*command, service.image, "timeout", "120", "python3", "-", *arguments], input=script, check=False)
    line = next((line for line in reversed(result.stdout.splitlines()) if line.startswith("RESULT ")), None)
    if line is None:
        raise OpenADKitError((result.stderr.strip() or result.stdout.strip() or "no output").splitlines()[-1])
    return json.loads(line.removeprefix("RESULT "))


def probe(service: LaunchService) -> tuple[dict[str, tuple[str | None, str]], list[Node]]:
    """The launch arguments that the launch files this configuration includes
    declare, each with its default and description, and the service's nodes."""
    try:
        result = run_in_image(service, PROBE.read_text(), service.command)
    except OpenADKitError as error:
        raise OpenADKitError(f"could not read the launch files of {service.name}: {error}") from error
    nodes = []
    for entry in result["nodes"]:
        # A later source wins, as the node reads them.
        parameters = {
            name: Parameter(value, source["file"], source["layers"].get(name), source["sections"].get(name, "/**"))
            for source in entry["sources"] for name, value in source["values"].items()
        }
        name = entry["name"] or f"{entry['namespace']}/@{entry['executable'].rsplit('/', 1)[-1]}"
        nodes.append(Node(service, name, parameters))
    for node in nodes:
        node.short = short_name(node, nodes)
    return {
        name: (default, "" if description == "no description given" else description)
        for name, (default, description) in result["arguments"].items()
    }, nodes


def probe_all(services: Iterable[LaunchService]) -> dict[str, tuple[dict[str, tuple[str | None, str]], list[Node]]]:
    """probe() for every service whose image is here, by service name. One
    whose launch files cannot be read is named and left out, so the others'
    nodes are still found."""
    present = []
    for service in services:
        if image_present(service.image):
            present.append(service)
        else:
            print(f"note: the launch files of {service.name} are not read: {service.image} is not pulled yet", file=sys.stderr)
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {service.name: pool.submit(probe, service) for service in present}
    found: dict[str, tuple[dict[str, tuple[str | None, str]], list[Node]]] = {}
    for name, future in futures.items():
        try:
            found[name] = future.result()
        except OpenADKitError as error:
            print(f"note: the launch files of {name} are not read: {error.__cause__ or error}", file=sys.stderr)
    return found


def read(services: Iterable[LaunchService]) -> list[Node]:
    """Every node of the services whose image is here."""
    return [node for _, found in probe_all(services).values() for node in found]


def unread_overrides(directories: Iterable[Path], found: list[Node]) -> list[tuple[Path, str]]:
    """The config override files that change nothing, each with the file the
    nodes read in its place: an override of one package's copy of a parameter
    file, while the nodes are given another package's copy of it."""
    read = {parameter.override for node in found for parameter in node.parameters.values() if parameter.override}
    copies = {Path(override).name: override for override in sorted(read)}
    return [
        (path, copies[path.name])
        for directory in directories for path in sorted(directory.glob("autoware/*/**/*.yaml"))
        if path.name in copies and path.relative_to(directory).as_posix() not in read
    ]


def edit_override(service: LaunchService, path: Path, changes: dict[tuple[str, str], tuple[str | None, Any]]) -> str:
    """A config override file's text with the changes, each by its section and
    parameter: empty when nothing is left in it."""
    edits = [(*key, *change) for key, change in changes.items()]
    try:
        result = run_in_image(service, EDIT, [json.dumps([path.read_text() if path.is_file() else "", edits])])
        if result["problems"]:
            raise OpenADKitError("; ".join(result["problems"]))
    except OpenADKitError as error:
        raise OpenADKitError(f"{path}: {error}") from error
    return result["text"]
