"""What a `ros2 launch` command would start, worked out without starting it.

Runs inside a service's image, behind its entrypoint, so ROS is sourced and
the config overrides are applied:

    python3 - <the words after `ros2 launch`>   (this file on stdin)

The launch system evaluates the launch files as it would for a run: includes,
conditions and substitutions. Only the last step is replaced: a process is not
started and a composable node is not loaded, but written down with the
parameters it would be given. Prints one line, RESULT and a JSON object, or
else exits with what the launch system says is wrong:

- arguments: each launch argument the files declare, with its default and
  description.
- nodes: each node with its name (null when the launch files give none: the
  node then takes it from its code), namespace, executable, whether a
  container loads it, and its parameter sources in the order the node reads
  them. A later source wins.
- A source is the parameters one file gives this node, or the ones the launch
  files pass directly. The second kind names the file when the launch files
  read all of them from one. It names the section of the file that gives each
  parameter.

It reaches into launch_ros (the patched classes and their private fields), so
an evidence cell runs it on every ROS distro.
"""
import builtins
import functools
import json
import logging
import os
import re
import sys
from pathlib import Path

import launch
import yaml
from launch.actions import DeclareLaunchArgument, ExecuteLocal, IncludeLaunchDescription
from launch.launch_description_sources import AnyLaunchDescriptionSource
from launch.utilities import normalize_to_list_of_substitutions, perform_substitutions
from launch_ros.actions import LoadComposableNodes, Node, load_composable_nodes
from launch_ros.parameter_descriptions import ParameterFile
from launch_ros.utilities import evaluate_parameters
from ros2launch.api import get_share_file_path_from_package

arguments: dict = {}
nodes: list = []
# The config override layers, as the images' entrypoint applies them.
LAYERS = ("base", "kit", "deployment")
# The YAML files the launch files open themselves, to pass their values directly.
opened: list = []
real_open = builtins.open


def tracking_open(file, *args, **kwargs):
    if str(file).endswith((".yaml", ".yml")) and os.path.realpath(file) not in opened:
        opened.append(os.path.realpath(file))
    return real_open(file, *args, **kwargs)


def text(context, value):
    return perform_substitutions(context, normalize_to_list_of_substitutions(value))


# A float as ROS reads it and this YAML parser does not: 1.0e3, 1e-8.
EXPONENT = re.compile(r"[-+]?(\d+\.?\d*|\.\d+)[eE][-+]?\d+")


def flat(mapping, prefix=""):
    result = {}
    for key, value in mapping.items() if isinstance(mapping, dict) else ():
        if isinstance(value, dict):
            result.update(flat(value, f"{prefix}{key}."))
        elif isinstance(value, str) and EXPONENT.fullmatch(value):
            result[f"{prefix}{key}"] = float(value)
        else:
            result[f"{prefix}{key}"] = list(value) if isinstance(value, tuple) else value
    return result


@functools.cache
def document(path):
    try:
        return yaml.safe_load(real_open(path))
    except (OSError, yaml.YAMLError):
        return None


def file_sections(path, name):
    """The parameters a file gives a node, by section: those of every section
    whose node name matches, where * stands for one level and ** for any. A
    node without a name gets the sections for every node."""
    result = {}
    content = document(path)
    for section, body in content.items() if isinstance(content, dict) else ():
        # /**/name also stands for /name.
        pattern = re.escape("/" + str(section).lstrip("/")).replace(r"/\*\*", "(/.*)?").replace(r"\*", "[^/]*")
        if isinstance(body, dict) and (section == "/**" or (name and re.fullmatch(pattern, name))):
            result[section] = flat(body.get("ros__parameters"))
    return result


def file_parameters(path, name):
    """The parameters a file gives a node. A later section wins."""
    return {key: value for values in file_sections(path, name).values() for key, value in values.items()}


def same(first, second):
    if isinstance(first, bool) or isinstance(second, bool):
        return first is second
    if isinstance(first, (int, float)) and isinstance(second, (int, float)):
        return abs(first - second) <= 1e-9 * max(1.0, abs(first))
    if isinstance(first, list) and isinstance(second, list):
        return len(first) == len(second) and all(map(same, first, second))
    return first == second


def sources(context, parameters, name):
    result = []
    for item in parameters or []:
        if isinstance(item, ParameterFile):
            path = item._ParameterFile__param_file
            # The file behind a link, such as the vehicle description's stable path.
            path = os.path.realpath(str(path) if isinstance(path, Path) else text(context, path))
            # A file with substitutions is read as the launch system fills it in.
            result.append({"file": path, "values": file_parameters(item.evaluate(context), name)})
        else:
            result.append({"file": None, "values": flat(evaluate_parameters(context, [item])[0])})
    return result


def record(context, name, namespace, executable, container, parameters):
    nodes.append({
        "name": name, "namespace": namespace, "executable": executable, "container": container,
        "sources": sources(context, parameters, name),
    })


def declare(self, context):
    # A default that cannot be worked out is not needed when the argument is passed.
    try:
        default = None if self.default_value is None else text(context, self.default_value)
    except Exception:  # noqa: BLE001
        default = None
    arguments.setdefault(self.name, [default, self.description])
    return declare_argument(self, context)


def start(self, context):
    result = start_node(self, context)
    # Without a namespace the node is at the root.
    name = self.node_name.replace(Node.UNSPECIFIED_NODE_NAMESPACE, "")
    unnamed = Node.UNSPECIFIED_NODE_NAME in name
    namespace = name.rsplit("/", 1)[0]
    executable = text(context, self.node_executable)
    if self.node_package:
        executable = f"{text(context, self.node_package)}/{executable}"
    record(context, None if unnamed else name, namespace, executable, False, self._Node__parameters)
    return result


def load(self, context):
    for description in self._LoadComposableNodes__composable_node_descriptions:
        request = load_composable_nodes.get_composable_node_load_request(description, context)
        if request is not None:
            namespace = request.node_namespace.rstrip("/")
            record(
                context, f"{namespace}/{request.node_name}" if request.node_name else None, namespace,
                f"{request.package_name}/{request.plugin_name}", True, description.parameters,
            )


builtins.open = tracking_open
ExecuteLocal.execute = lambda self, context: None
declare_argument, DeclareLaunchArgument.execute = DeclareLaunchArgument.execute, declare
start_node, Node.execute = Node.execute, start
LoadComposableNodes.execute = load

class Errors(logging.Handler):
    """What the launch system logs as an error, such as a file it cannot find."""

    def __init__(self):
        super().__init__(logging.ERROR)
        self.messages = []

    def emit(self, record):
        self.messages.append(" ".join(record.getMessage().split()))


errors = Errors()
logging.getLogger("launch").addHandler(errors)
words = sys.argv[1:]
launch_file = [word for word in words if ":=" not in word]
passed = [tuple(word.split(":=", 1)) for word in words if ":=" in word]
path = launch_file[0] if len(launch_file) == 1 else get_share_file_path_from_package(
    package_name=launch_file[0], file_name=launch_file[1])
service = launch.LaunchService(argv=[f"{name}:={value}" for name, value in passed])
service.include_launch_description(launch.LaunchDescription([
    IncludeLaunchDescription(AnyLaunchDescriptionSource(path), launch_arguments=passed)]))
if service.run() != 0:
    reason = errors.messages[-1].partition("(see debug for traceback): ")[2] if errors.messages else ""
    # Without the search path of a package not found, or the object a substitution is.
    reason = re.sub(r", searching: \[.*?\]|, expanded from '<[^']*>'", "", reason).strip('"')
    sys.exit(reason or "the launch files could not be evaluated")

# A group passed directly comes from a file when every value of it equals that
# file's. One parameter alone would match many files by chance.
for node in nodes:
    for source in node["sources"]:
        values = source["values"]
        if source["file"] is None and len(values) > 1:
            files = [
                file for file in opened
                if (content := file_parameters(file, node["name"]))
                and all(key in content and same(value, content[key]) for key, value in values.items())
            ]
            if len(files) == 1:
                source["file"] = files[0]
# The section that gives a parameter its value, and the layer whose config
# override does: the last one of each that has it.
for node in nodes:
    for source in node["sources"]:
        values = source["values"]
        sections = file_sections(source["file"], node["name"]) if source["file"] else {}
        source["sections"] = {key: section for section, content in sections.items() for key in content}
        source["layers"] = {}
        share = re.search(r"/share/([^/]+/.+)", source["file"] or "")
        if share:
            for layer in LAYERS:
                override = file_parameters(f"/openadkit/config/{layer}/autoware/{share[1]}", node["name"])
                source["layers"].update({
                    key: layer for key, value in override.items() if key in values and same(value, values[key])})
print("RESULT " + json.dumps({"arguments": arguments, "nodes": nodes}, default=str))
