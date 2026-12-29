#!/usr/bin/env python3
"""Open AD Kit command-line parser and runtime orchestrator."""

from __future__ import annotations

import argparse
import functools
import json
import os
import shlex
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn

import compose
import data
import launch_args
import live
import nodes
import settings
from catalog import (
    Catalog,
    Deployment,
    available_deployments,
    default_ros_distro,
    deployment_modified,
    get_deployment,
    holds_packages,
    install_root,
    load_catalog,
    resolve_extends,
    root_path,
)
from manifest import (
    KIT_DEPLOYMENTS_DIRECTORY,
    NAME_RE,
    VERSION_RE,
    OpenADKitError,
    UnknownName,
    Unsupported,
    UsageError,
    load_json,
    require_string,
)
from settings import Selection

KIT_TEMPLATE = Path(__file__).resolve().parent / "templates/kit"


def find_kit(start: Path) -> Path | None:
    """The extending kit (kind "kit") around the working directory, if any.

    Like git, the nearest openadkit.json wins; it is a kit only when its kind
    is "kit". A CLI that took the command over from another one is told the
    kit: the variable alone, which a kit's own files also read, names nothing.
    """
    explicit = os.environ.get("OPENADKIT_KIT")
    if explicit and os.environ.get("OPENADKIT_DELEGATED"):
        return Path(explicit).resolve()
    for directory in (start, *start.parents):
        manifest = directory / "openadkit.json"
        if manifest.is_file():
            try:
                kind = json.loads(manifest.read_text(encoding="utf-8")).get("kind")
            except (OSError, ValueError, AttributeError) as error:
                raise OpenADKitError(f"invalid manifest {manifest}: {error}") from error
            return directory if kind == "kit" else None
    return None


def read_extends(kit_root: Path) -> str:
    return require_string(load_json(kit_root / "openadkit.json").get("extends"), "extends")


def first_run(root: Path, catalog: Catalog, name: str) -> tuple[str, str]:
    """The command a new kit named name starts with, and what it does: its
    first deployment, with the base's verify step if it has one."""
    base = next(iter(catalog.deployments))
    if get_deployment(root, catalog, base).verify:
        return f"openadkit run {name}-{base} --verify", "start, wait until ready, run the base's verify step"
    return f"openadkit run {name}-{base}", "start and wait until ready"


def create_kit(root: Path, catalog: Catalog, name: str, destination: Path) -> Path:
    """A kit named name in destination, from cli/templates/kit: a deployment on
    each deployment of this Open AD Kit, and the packages of a vehicle of its own.

    An installed release is extended by its version, so the kit follows that
    install; anything else by its path, relative when the kit is inside it.
    """
    if catalog.kind == "kit":
        raise OpenADKitError("run openadkit new outside a kit: a kit extends an Open AD Kit, not another kit")
    if not NAME_RE.fullmatch(name):
        raise OpenADKitError(f"invalid kit name {name}: use lowercase letters, digits and -")
    target = destination.resolve() / name
    if target.exists() or target.is_symlink():
        raise OpenADKitError(f"{target} already exists")
    if catalog.kind == "release" and (install_root() / f"openadkit-{catalog.version}").resolve() == root.resolve():
        extends = str(catalog.version)
    elif target.is_relative_to(root.resolve()):
        extends = os.path.relpath(root.resolve(), target)
    else:
        extends = str(root.resolve())
    command, purpose = first_run(root, catalog, name)
    values = {
        "name": name, "extends": json.dumps(extends),
        "version": catalog.version or "(a source checkout)", "run": f"{command:<32} # {purpose}",
        "first": f"{name}-{next(iter(catalog.deployments))}",
        "deployments": ",\n".join(f'    "{name}-{base}": {{ "base": "{base}" }}' for base in catalog.deployments),
    }

    # The kit's sensor kit starts as the sample one. A base on another one,
    # such as CARLA Simulation, simulates those sensors: its deployment keeps it.
    sensor_kits = {}
    for base in catalog.deployments:
        base_settings = (get_deployment(root, catalog, base).directory / "settings.env").read_text(encoding="utf-8")
        sensor_kits[base] = next((line.split("=", 1)[1] for line in base_settings.splitlines()
                                  if line.startswith("SENSOR_MODEL=")), "sample_sensor_kit")

    def fill(text: str, base: str) -> str:
        for key, value in (values | {"base": base}).items():
            text = text.replace("{{" + key + "}}", value)
        return text

    for source in sorted(path for path in KIT_TEMPLATE.rglob("*") if path.is_file()):
        relative = str(source.relative_to(KIT_TEMPLATE))
        # CI installs the release a kit pins; a kit on a path pins none.
        if relative.startswith(".github/") and not VERSION_RE.fullmatch(extends):
            continue
        # What the template holds under deployments/{{name}}-{{base}} is written for each deployment.
        for base in catalog.deployments if "{{base}}" in relative else [""]:
            output = target / fill(relative, base)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(fill(source.read_text(encoding="utf-8"), base), encoding="utf-8")
    for base, sensor_kit in sensor_kits.items():
        if sensor_kit != "sample_sensor_kit":
            with (target / "deployments" / f"{name}-{base}" / "settings.env").open("a", encoding="utf-8") as own:
                own.write(f"# {base} simulates the sensors of its own sensor kit, whichever the kit selects.\n"
                          f"SENSOR_MODEL={sensor_kit}\n")
    return target


def hand_over(start: Path, *, act: bool = True) -> Path | None:
    """The kit around start, if any, once this is the CLI of the Open AD Kit it pins.

    Otherwise the pinned release's own launcher takes over the command: only
    its CLI is guaranteed to understand that release's manifests and options.
    A command that acts downloads a pinned release that is missing. One that
    only reads the kit (act=False) hands over to a pinned release that is
    installed and otherwise reads with this CLI: it downloads nothing and
    never starts a program that a path in the kit names.
    """
    kit_root = find_kit(start)
    if kit_root is None:
        return None
    extends = read_extends(kit_root)
    pinned = VERSION_RE.fullmatch(extends) is not None
    if act and pinned:
        install_pinned_release(extends)
    if act or (pinned and (install_root() / f"openadkit-{extends}" / "openadkit.json").is_file()):
        run_with(resolve_extends(kit_root, extends), {"OPENADKIT_KIT": str(kit_root)})
    return kit_root


def run_with(cli_root: Path, environment: dict[str, str] | None = None) -> None:
    """Hand this command to the CLI at cli_root, unless this is that CLI."""
    if cli_root == root_path():
        return
    if os.environ.get("OPENADKIT_DELEGATED"):
        raise OpenADKitError(f"{cli_root}/openadkit did not run this command as its own CLI")
    launcher = cli_root / "openadkit"
    if not launcher.is_file():
        raise OpenADKitError(f"{cli_root} has no openadkit launcher")
    sys.stdout.flush()
    sys.stderr.flush()
    os.execve(launcher, [str(launcher), *sys.argv[1:]], os.environ | (environment or {}) | {"OPENADKIT_DELEGATED": "1"})


def install_pinned_release(version: str) -> None:
    """Download the release a kit pins if it is missing, as a build tool's
    wrapper does; the active openadkit stays as it is."""
    if (install_root() / f"openadkit-{version}" / "openadkit.json").is_file():
        return
    print(f"[openadkit] this kit uses Open AD Kit {version}; installing it "
          "(your openadkit stays as it is)", file=sys.stderr, flush=True)
    # stdout stays the command's own, for --json.
    result = subprocess.run(
        [str(root_path() / "openadkit"), "install", "--version", version, "--no-activate", "--no-next-steps"],
        stdout=sys.stderr, check=False,
    )
    if result.returncode != 0:
        raise OpenADKitError(f"could not install Open AD Kit {version}, which this kit extends")


def load_catalog_around(start: Path, *, act: bool = True) -> tuple[Path, Catalog]:
    """The kit around start, or this CLI's own Open AD Kit.

    A command that acts on a kit runs with the CLI of the release the kit pins.
    Reading one (act=False) does too when that release is installed; it
    downloads nothing (hand_over).
    """
    root = hand_over(start, act=act) or root_path()
    return root, load_catalog(root)


class OpenADKitParser(argparse.ArgumentParser):
    help_inventory: str | None = None
    # The top-level parser's command parsers, by name.
    commands: dict[str, OpenADKitParser]

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        print(f"error: {message}", file=sys.stderr)
        raise SystemExit(2)

    def print_help(self, file=None) -> None:
        super().print_help(file)
        if self.help_inventory != "catalog":
            return
        try:
            # Help is this CLI's own: it never hands over to print a list.
            root = find_kit(Path.cwd()) or root_path()
            catalog = load_catalog(root)
        except OpenADKitError:
            return
        print(file=file)
        list_deployments(root, catalog)


def _print_table(headers: tuple[str, ...], rows: Sequence[tuple[str, ...]]) -> None:
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    print(
        "  ".join(
            header.ljust(widths[index]) for index, header in enumerate(headers)
        ).rstrip()
    )
    for row in rows:
        print(
            "  ".join(
                row[index].ljust(widths[index]) for index in range(len(headers))
            ).rstrip()
        )


def list_deployments(
    root, catalog, names: list[str] | None = None, *, json_output: bool = False
) -> int:
    selected = list(catalog.deployments if names is None else names)
    if not selected:
        if json_output:
            print(json.dumps({"schemaVersion": 1, "deployments": []}))
        else:
            print("No deployments found.")
        return 0
    entries: list[dict[str, object]] = []
    for name in selected:
        try:
            deployment = get_deployment(root, catalog, name)
            entries.append(
                {
                    "name": name,
                    "modified": deployment_modified(root, deployment, catalog),
                    "requirements": deployment.requirements,
                    "description": deployment.manifest["description"],
                }
            )
        except OpenADKitError as error:
            entries.append(
                {
                    "name": name,
                    "modified": None,
                    "requirements": None,
                    "description": None,
                    "error": str(error).replace("\n", " "),
                }
            )
    if json_output:
        print(json.dumps({"schemaVersion": 1, "deployments": entries}))
        return 0
    gpu = {"none": "no", "optional": "optional", "required": "required"}
    rows = [
        (
            str(entry["name"]),
            "" if entry["requirements"] is None else gpu[entry["requirements"]["gpu"]],  # type: ignore[index]
            str(entry.get("error") or entry.get("description") or ""),
        )
        for entry in entries
    ]
    _print_table(("NAME", "GPU", "DESCRIPTION"), rows)
    # A release's deployments are checked against it; a source checkout's are what is there.
    for entry in entries:
        if entry["modified"]:
            print(f"note: {entry['name']} differs from the release it came with")
    return 0


def report(error: Exception) -> None:
    # What the command printed comes before its error, also through a pipe.
    sys.stdout.flush()
    print(f"error: {error}", file=sys.stderr)


def is_path(argument: str) -> bool:
    """A deployment or workspace named by its directory, such as ./my-kit."""
    return "/" in argument or argument.startswith(".")


def deployment_name(root: Path, catalog: Catalog, argument: str) -> str:
    if not is_path(argument):
        return argument
    directory = Path(argument).expanduser().resolve()
    for name, reference in catalog.deployments.items():
        if (root / reference.path).resolve() == directory:
            return name
    # A kit's deployment goes by its directory also while it has none.
    if not directory.exists():
        raise OpenADKitError(f"{argument}: no such directory")
    raise OpenADKitError(f"{argument} is not a deployment of {root}")


def require_deployment_name(command: str) -> None:
    print("error: deployment name required", file=sys.stderr)
    print(f"usage: openadkit {command} <deployment>", file=sys.stderr)
    print(file=sys.stderr)


def autoware_line(autoware: dict[str, Any]) -> str:
    backports = len(autoware.get("backports", []))
    fixes = f", {backports} backported fix{'es' if backports > 1 else ''}" if backports else ""
    return f"autoware: {autoware['version']} ({autoware['ref']}{fixes})"


def show_version(root, catalog, *, json_output: bool = False) -> int:
    # A kit reports the Open AD Kit it extends: its own repository is not one.
    described, described_root = (catalog.extended, catalog.extended_root) if catalog.extended else (catalog, root)
    if described.kind == "release":
        version = described.version
        commit = None
    else:
        version = None
        try:
            result = subprocess.run(
                ["git", "-C", str(described_root), "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                check=False,
            )
            commit = result.stdout.strip() or None
        except FileNotFoundError:
            commit = None
    if json_output:
        print(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "kind": catalog.kind,
                    "version": version,
                    "commit": commit,
                    "extends": catalog.extends,
                    "bom": catalog.bom(),
                }
            )
        )
        return 0
    if catalog.extends is not None:
        print(f"kit: {root}")
        # A pinned release, or a source checkout named by its path.
        pinned = f"{catalog.extends} ({catalog.extended_root})" if VERSION_RE.fullmatch(catalog.extends) else f"at {catalog.extended_root}"
        print(f"extends: Open AD Kit {pinned}")
        if catalog.autoware:
            print(autoware_line(catalog.autoware))
    elif catalog.kind == "release":
        autoware = f" · Autoware {catalog.autoware['version']}" if catalog.autoware else ""
        print(f"Open AD Kit {catalog.version or 'unknown'}{autoware}")
        print("from: release bundle")
        if catalog.autoware:
            print(autoware_line(catalog.autoware))
    else:
        print("Open AD Kit development")
        print(f"commit: {commit or 'unknown'}")
        print("from: source checkout")
    return 0


def unread_config(directory: Path, relative: str) -> list[str]:
    """The entries of a config layer the images' entrypoint skips: it reads
    only autoware/<package>/... (components/shared/entrypoint/overlay.py)."""
    if not directory.is_dir():
        return []
    return [
        # A Compose file may still mount it; it is only not an override.
        f"{relative}/{entry.name} as overrides: they go in {relative}/autoware/<package>/..."
        for entry in sorted(directory.iterdir()) if entry.is_dir() and entry.name != "autoware"
    ]


@functools.cache
def warn_unread_kit_files(root: Path, deployments: tuple[str, ...]) -> None:
    """Name the files a kit holds where the CLI does not read them; they
    would otherwise be ignored without a word."""
    unread = []
    if (root / "compose.yaml").exists():
        unread.append("compose.yaml at its root: a deployment's services go in deployments/<name>/compose.yaml")
    unread += unread_config(root / "config", "config")
    directory = root / KIT_DEPLOYMENTS_DIRECTORY
    for candidate in sorted(directory.iterdir()) if directory.is_dir() else []:
        relative = f"{KIT_DEPLOYMENTS_DIRECTORY}/{candidate.name}"
        if candidate.name in deployments:
            if (candidate / "compose.gpu.yaml").exists():
                unread.append(f"{relative}/compose.gpu.yaml: a kit deployment's GPU mode is its base's")
            if (candidate / "compose.yml").exists():
                unread.append(f"{relative}/compose.yml: the file is named compose.yaml")
            if (candidate / "overlay_ws").exists():
                unread.append(f"{relative}/overlay_ws: the kit's packages go in overlay_ws at its root")
            if (candidate / "deployment.json").exists():
                unread.append(f"{relative}/deployment.json: a kit deployment's entry is in openadkit.json")
            unread += unread_config(candidate / "config", f"{relative}/config")
        elif any((candidate / name).exists() for name in ("settings.env", "compose.yaml", "config", "deployment.json")):
            unread.append(f"{relative}/: openadkit.json has no deployment of that name")
    for item in unread:
        print(f"warning: this kit does not read {item}", file=sys.stderr)


def note_shell_settings(selection: Selection) -> Selection:
    """Name the settings the shell gives: an export left in the shell would
    otherwise change the deployment without a word."""
    if selection.shell:
        compose.say_once(f"note: taken from the shell: {', '.join(sorted(selection.shell))}")
    return selection


def warn_old_settings(root: Path, deployment: Deployment) -> None:
    """Name what an older release's settings files hold that is elsewhere now."""
    moved = settings.moved_settings(deployment)
    warn_host_settings(root, deployment, moved)
    warn_moved_settings(root, deployment, moved)


def warn_host_settings(root: Path, deployment: Deployment, moved: dict[str, str]) -> None:
    """Say that the host settings file is deprecated, and where its settings go."""
    host_file = deployment.host_settings
    if not host_file.is_file():
        return
    # warn_moved_settings says where the others go.
    names = ", ".join(name for name in dict.fromkeys(settings.defined_names(host_file)) if name not in moved)
    kept = (
        f"{KIT_DEPLOYMENTS_DIRECTORY}/{deployment.name}/settings.env of this kit" if deployment.base
        else "the settings.env of a kit (openadkit new)"
    )
    move = f"move its settings ({names}) to {kept}, or give them in the shell; then delete it" if names else "delete it"
    compose.say_once(
        f"warning: the host settings file {shown_path(root, host_file)} is deprecated, "
        f"and v3.0.0 will not read it: {move}"
    )


def warn_moved_settings(root: Path, deployment: Deployment, moved: dict[str, str]) -> None:
    """Name each setting of a kit's or this host's files that is a launch
    argument now: nothing reads it, so it would change nothing without a word."""
    for path in deployment.env_files(True):
        found = {name: moved[name] for name in settings.defined_names(path) if name in moved}
        if not found:
            continue
        # The files `config` writes: the kit's and the deployment's. Any other needs a kit first.
        of_kit = deployment.base is not None and path.name == "settings.env" and path.parent in (deployment.root, deployment.directory)
        words = [f"--unset {name}" for name in found] if of_kit else []
        words += [f"--set {argument}=VALUE" for argument in found.values()]
        if of_kit and path.parent == deployment.directory:
            words.insert(0, deployment.name)
        compose.say_once(
            f"warning: {shown_path(root, path)} sets {', '.join(found)}, which changes nothing: "
            + ", ".join(f"{name} is now the launch argument {argument}" for name, argument in found.items())
            + f". {'Change it' if of_kit else 'Set it in a kit'} with: openadkit config {' '.join(words)}"
        )


def warn_unread_overrides(root: Path, deployment: Deployment, selection: Selection) -> None:
    """Name a config override of a file that no node reads, when the nodes
    read another package's copy of it. Only in a kit: the release's own
    deployments are checked where they are made."""
    directories = [
        path for layer in (("KIT", "DEPLOYMENT") if deployment.base else ())
        if (path := deployment.overlay_paths[f"OPENADKIT_CONFIG_{layer}"]) is not None
        and next(path.glob("autoware/*/**/*.yaml"), None)
    ]
    services = launch_args.launch_services(deployment, selection) if directories else {}
    # The launch files are read in the images: without one of them a file may only look unread.
    if not services or not all(compose.image_present(service.image) for service in services.values()):
        return
    probed = nodes.probe_all(services.values())
    # So does a service whose launch files cannot be read; probe_all names it.
    if len(probed) < len(services):
        print("note: the config overrides are not checked", file=sys.stderr)
        return
    found = [node for _, theirs in probed.values() for node in theirs]
    for path, instead in nodes.unread_overrides(directories, found):
        print(
            f"warning: {shown_path(root, path)} changes nothing: no node of {deployment.name} reads that file; "
            f"they read {instead.removeprefix('autoware/')}",
            file=sys.stderr,
        )


def warn_if_modified(root, deployment, catalog) -> None:
    if deployment_modified(root, deployment, catalog):
        print(
            f"warning: {deployment.name} has been modified from this release",
            file=sys.stderr,
        )
    if deployment.evidence_exemption:
        print(
            f"warning: {deployment.name} is not verified in CI: "
            f"{deployment.evidence_exemption}",
            file=sys.stderr,
        )


# Data a deployment can run with: what the CLI installed and still declares,
# and the user's own directory, which it does not check.
DATA_USABLE = ("ok", "own")


def report_data_gaps(deployment_name: str, results: list[dict[str, object]]) -> None:
    gaps = [item for item in results if item["status"] not in DATA_USABLE]
    if not gaps:
        return
    for item in gaps:
        if item["recovery"] != "remove":
            continue
        print(
            f"error: {item['name']} at {item['destination']} cannot be replaced "
            "in place; remove it and run: "
            f"openadkit fetch {deployment_name}",
            file=sys.stderr,
        )
    if any(item["recovery"] == "fetch-force" for item in gaps):
        print(
            "error: installed data is incomplete; run: "
            f"openadkit fetch {deployment_name} --force",
            file=sys.stderr,
        )
    elif any(item["recovery"] == "fetch" for item in gaps):
        state = "outdated" if all(item["status"] == "outdated" for item in gaps) else "missing"
        print(
            f"error: installed data is {state}; run: "
            f"openadkit fetch {deployment_name}",
            file=sys.stderr,
        )


def print_run_next_steps(deployment, services: set[str], selection: Selection) -> None:
    # A kit deployment names what it runs, which its own name may not say.
    on_base = f" ({deployment.base.name} with the kit's files on top)" if deployment.base else ""
    print(f"running: {deployment.name}{selection.selector}{on_base}")
    if "visualizer" in services:
        print(live.visualizer_address(bool(selection.environment.get("NOVNC_CERT"))))
        print("password: REMOTE_PASSWORD (default openadkit; set your own in the shell or in a kit)")
    if selection.instance is not None:
        network = deployment.project_name(None, selection.instance)
        print(f"instance: {selection.instance}, in its own network {network}, without the visualizer")
    output = selection.environment.get("OUTPUT_HOST_PATH")
    if output:
        print(f"output: {output}")
    print(f"stop with: openadkit stop{selection.selector}")


ROLE_HELP = "role from this deployment's manifest (omit for single host; experimental)"
LIVE_ROLE_HELP = "role to act on when several roles run on this host (experimental)"
INSTANCE_HELP = (
    "instance N: a copy of the deployment in a network of its own, without the visualizer, "
    "beside other deployments (experimental)"
)
LIVE_INSTANCE_HELP = (
    "instance to act on, by the number run started it with; without it, the deployment on the host network "
    "(experimental)"
)
VERBOSE_HELP = "print the docker commands it runs, status queries aside (or set OPENADKIT_VERBOSE=1)"


def json_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true", dest="json_output", help="print machine-readable JSON")


def deployment_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "deployment", nargs="?",
        help="deployment name or directory (omitted: a kit's only deployment, or else list them)",
    )


def selection_arguments(parser: argparse.ArgumentParser) -> None:
    """The deployment and how to run it."""
    deployment_argument(parser)
    parser.add_argument(
        "--ros-distro", metavar="DISTRO",
        help="ROS distro (default: this Open AD Kit's default, or the deployment's first if it does not run on that)",
    )
    parser.add_argument(
        "--gpu", action="store_true",
        help="run in GPU mode, for a deployment with an optional one (one that requires a GPU always uses it)",
    )
    parser.add_argument("--role", metavar="ROLE", help=ROLE_HELP)
    parser.add_argument("--instance", type=int, metavar="N", help=INSTANCE_HELP)
    parser.add_argument(
        "--ws", metavar="PATH",
        help="mount this built workspace as the overlay, for a deployment without its own",
    )


def validate_arguments(parser: argparse.ArgumentParser) -> None:
    selection_arguments(parser)
    parser.add_argument(
        "--data", action="store_true", help="also check that the deployment's downloaded data is complete"
    )
    json_argument(parser)


def config_arguments(parser: argparse.ArgumentParser) -> None:
    selection_arguments(parser)
    parser.add_argument(
        "--find", metavar="WORD", help="list the settings, launch arguments and node parameters whose name contains WORD"
    )
    parser.add_argument(
        "--node", metavar="SERVICE:NODE", help="list the parameters this node is given and the file each comes from"
    )
    parser.add_argument(
        "--service", metavar="SERVICE", help="list the launch arguments this service accepts and what sets them"
    )
    parser.add_argument(
        "--set", action="append", default=[], metavar="NAME=VALUE",
        help="set a setting, a launch argument named SERVICE:ARGUMENT, or a node parameter named SERVICE:NODE:PARAMETER: "
        "for the deployment, or without one for all of the kit's",
    )
    parser.add_argument(
        "--unset", action="append", default=[], metavar="NAME", help="remove a setting, a launch argument or a node parameter's override"
    )
    # Without a deployment, --set and --unset write to the kit, for all of its deployments.
    parser.set_defaults(kit_wide=False)


def fetch_arguments(parser: argparse.ArgumentParser) -> None:
    # Data destinations do not depend on the distro, so fetch takes none.
    deployment_argument(parser)
    parser.add_argument("--force", action="store_true", help="replace existing data even if it already validates")


def run_arguments(parser: argparse.ArgumentParser) -> None:
    selection_arguments(parser)
    parser.add_argument(
        "--no-visualizer", action="store_true", help="start without the visualizer, for hosts nobody watches"
    )
    parser.add_argument(
        "--verify", action="store_true",
        help="once ready, run the deployment's verify step and exit with its result",
    )


def build_arguments(parser: argparse.ArgumentParser) -> None:
    parser.usage = "openadkit build [-h] [--ros-distro DISTRO] [--gpu] [PATH] [-- COLCON_ARGS ...]"
    parser.epilog = (
        "arguments after -- go to colcon build, for example:\n"
        "  openadkit build -- --packages-select my_pkg\n"
        "  openadkit build -- --cmake-args -DCMAKE_BUILD_TYPE=Debug"
    )
    parser.formatter_class = argparse.RawDescriptionHelpFormatter
    parser.add_argument(
        "workspace", nargs="?", metavar="PATH",
        help="workspace with a src/ directory (default: the kit's overlay_ws)",
    )
    parser.add_argument(
        "--ros-distro", metavar="DISTRO",
        help="ROS distro (default: this Open AD Kit's default, or the first that every kit deployment runs on)",
    )
    parser.add_argument(
        "--gpu", action="store_true",
        help="build in the CUDA devel image, for packages that need CUDA or TensorRT",
    )


def new_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("name", metavar="NAME", help="the kit's name and directory, created here")


def clean_arguments(parser: argparse.ArgumentParser) -> None:
    deployment_argument(parser)
    parser.add_argument("--yes", action="store_true", help="delete without asking")


def logs_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("services", nargs="*", metavar="SERVICE", help="only these services")
    parser.add_argument("--follow", action="store_true", help="stream logs, from each service's last 100 lines")


def stop_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--all", action="store_true", dest="all_projects",
        help="stop every deployment here, instances included (experimental)",
    )


def restart_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "services", nargs="*", metavar="SERVICE",
        help="services to recreate (default: those that take config overrides or an overlay workspace, those the kit builds, and those whose settings changed)",
    )
    parser.add_argument(
        "--all", action="store_true", dest="all_services",
        help="recreate the whole deployment, one-shot services included",
    )


def shell_arguments(parser: argparse.ArgumentParser) -> None:
    # argparse prints a REMAINDER argument as a bare "..." in the usage line.
    parser.usage = "%(prog)s [-h] [--role ROLE] [--instance N] [--verbose] [SERVICE [COMMAND ...]]"
    parser.add_argument("service", nargs="?", default="api", metavar="SERVICE", help="service (default: api)")
    parser.add_argument("command_args", nargs=argparse.REMAINDER, metavar="COMMAND", help="command to run")


def record_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("topics", nargs="*", metavar="TOPIC", help="topics to record")
    parser.add_argument("--all", action="store_true", dest="all_topics", help="record every topic")
    parser.add_argument(
        "--output", metavar="DIRECTORY",
        help="where bags go (default: <deployment>/recordings in the output directory)",
    )


# Catalog commands: list, version, new and build.


def list_command(root: Path, catalog: Catalog, args: argparse.Namespace) -> int:
    return list_deployments(root, catalog, json_output=args.json_output)


def version_command(root: Path, catalog: Catalog, args: argparse.Namespace) -> int:
    return show_version(root, catalog, json_output=args.json_output)


def new_command(root: Path, catalog: Catalog, args: argparse.Namespace) -> int:
    target = create_kit(root, catalog, args.name, Path.cwd())
    print(f"created: {target}")
    names = ", ".join(f"{args.name}-{base}" for base in catalog.deployments)
    print(f"deployments: {names}; each runs its base with the kit's files on top")
    print(f"next: cd {args.name} && {first_run(root, catalog, args.name)[0]}")
    return 0


def build_command(root: Path, catalog: Catalog, args: argparse.Namespace) -> int:
    if os.geteuid() == 0 and os.environ.get("SUDO_USER"):
        raise OpenADKitError(
            "run build without sudo: the build would leave root-owned files"
            " that your next build cannot replace"
        )
    if args.workspace:
        workspace = Path(args.workspace).expanduser().resolve()
        if catalog.kind == "kit" and workspace == root.resolve():
            # A kit named by its directory is the kit, as for run and validate: its workspace is overlay_ws.
            workspace = root / "overlay_ws"
    elif catalog.kind == "kit":
        workspace = root / "overlay_ws"
    else:
        raise UsageError("name the workspace to build: openadkit build PATH")
    if not (workspace / "src").is_dir():
        raise OpenADKitError(f"{workspace} has no src/ to build")
    if not holds_packages(workspace):
        print(f"nothing to build: {workspace / 'src'} holds no packages")
        return 0
    ros_distro = args.ros_distro or build_ros_distro(root, catalog)
    if catalog.images and ros_distro not in catalog.images:
        raise OpenADKitError(
            f"this Open AD Kit does not support ROS distro {ros_distro}; expected {', '.join(sorted(catalog.images))}"
        )
    image = catalog.devel_image(ros_distro, args.gpu)
    if not image:
        kind = "CUDA devel" if args.gpu else "devel"
        raise OpenADKitError(f"this release pins no {ros_distro} {kind} image to build a workspace in")
    compose.build_overlay(workspace, image, ros_distro, args.colcon)
    return 0


def build_ros_distro(root: Path, catalog: Catalog) -> str:
    """In a kit, the default distro if every kit deployment runs on it, else
    the first one they all run on."""
    if catalog.kind != "kit":
        return catalog.default_ros_distro
    supported = [get_deployment(root, catalog, name).requirements["rosDistros"] for name in catalog.deployments]
    common = [distro for distro in supported[0] if all(distro in distros for distros in supported)] if supported else []
    return default_ros_distro(catalog, common)


# Deployment commands: validate, config, compose, fetch, run and clean.


def select(root: Path, catalog: Catalog, deployment: Deployment, args: argparse.Namespace) -> Selection:
    """The deployment as this command runs it."""
    warn_if_modified(root, deployment, catalog)
    if catalog.kind == "kit":
        warn_unread_kit_files(root, tuple(catalog.deployments))
    if getattr(args, "ws", None):
        deployment.use_workspace(Path(args.ws).expanduser().resolve())
    warn_old_settings(root, deployment)
    compose.ensure_runtime_user()
    return note_shell_settings(settings.resolve(
        deployment, catalog, getattr(args, "ros_distro", None), getattr(args, "gpu", False),
        role=getattr(args, "role", None), instance=getattr(args, "instance", None),
        data_only=args.command == "fetch",
    ))


def check_deployment(deployment: Deployment, catalog: Catalog, selection: Selection) -> set[str]:
    """What validate and run check before starting anything; the services Compose would start."""
    data.validate_destinations(deployment, selection)
    services = compose.render(deployment, selection)
    compose.check_overlay_build(deployment, selection, catalog)
    return services


def validate_command(root: Path, catalog: Catalog, deployment: Deployment, args: argparse.Namespace) -> int:
    selection = select(root, catalog, deployment, args)
    check_deployment(deployment, catalog, selection)
    launch_args.check(deployment, selection)
    warn_unread_overrides(root, deployment, selection)
    results = data.check_installed_data(deployment, selection) if args.data else None
    if args.json_output:
        print(json.dumps({
            "schemaVersion": 1,
            "deployment": deployment.name,
            "valid": True,
            "base": deployment.base.name if deployment.base else None,
            "rosDistro": selection.ros_distro,
            "gpu": selection.gpu,
            "role": selection.role,
            "dataValid": None if results is None else all(item["status"] in DATA_USABLE for item in results),
            "data": [{"name": item["name"], "status": item["status"]} for item in results or []],
        }))
    else:
        role = f", role {selection.role}" if selection.role else ""
        gpu = "with GPU" if selection.gpu else "without GPU"
        print(f"{deployment.name} is valid (ROS 2 {selection.ros_distro.capitalize()}, {gpu}{role})")
        for item in results or []:
            status = "your own directory, not checked" if item["status"] == "own" else item["status"]
            print(f"  data {item['name']}: {status} ({item['destination']})")
    if results is not None and any(item["status"] not in DATA_USABLE for item in results):
        report_data_gaps(deployment.name, results)
        return 1
    return 0


def compose_command(root: Path, catalog: Catalog, deployment: Deployment, args: argparse.Namespace) -> int:
    selection = select(root, catalog, deployment, args)
    print(compose.run_compose(deployment, selection, ["config", "--format", "json"]).stdout, end="")
    return 0


# Settings shown as set or not, never by value.
SECRET_SETTING_PARTS = ("PASSWORD", "SECRET", "TOKEN")


def shown_path(root: Path, path: Path) -> str:
    if path.is_relative_to(root):
        return str(path.relative_to(root))
    return f"~/{path.relative_to(Path.home())}" if path.is_relative_to(Path.home()) else str(path)


def launch_service(deployment: Deployment, services: dict[str, launch_args.LaunchService], name: str):
    if name.startswith("/"):
        raise UsageError(f"name a node parameter as SERVICE:NODE:PARAMETER, as --find prints it, not {name}:...")
    if name not in services:
        raise UnknownName(
            f"{deployment.name} has no service {name} that takes launch arguments; these do: {', '.join(services)}"
        )
    return services[name]


def setting_rows(root: Path, catalog: Catalog, deployment: Deployment, selection: Selection) -> list[tuple[str, str, str]]:
    """Each setting, the file that sets it and its value."""
    sources = settings.setting_sources(deployment, selection.gpu)
    defaults = settings.known_settings(deployment, catalog.pinned)
    rows = []
    # A setting no env file sets keeps the default its Compose file gives it; the shell wins over both.
    names = {*sources, *selection.shell, *(name for name, default in defaults.items() if default is not None)}
    for name in sorted(name for name in names if not name.endswith("_LAUNCH_ARGS")):
        value = selection.environment.get(name) or defaults.get(name) or ""
        if value and any(part in name for part in SECRET_SETTING_PARTS):
            value = "(set)"
        source = "the shell" if name in selection.shell else shown_path(root, sources[name]) if name in sources else "default"
        rows.append((name, source, value))
    return rows


def shown_value(value: Any) -> str:
    """A value as a table shows it: a long one, such as a list of plugins, is cut."""
    text = value if isinstance(value, str) else json.dumps(value)
    return text if len(text) <= 60 else text[:57] + "..."


def argument_files(root: Path, deployment: Deployment, selection: Selection) -> dict[tuple[str, str], str]:
    """The settings file that passes each launch argument, by its setting and name."""
    return {
        (setting, argument): shown_path(root, path)
        for setting, words in settings.launch_arguments(deployment, selection.gpu).items()
        for argument, (_, path) in words.items()
    }


def argument_row(
    service: launch_args.LaunchService, argument: str, default: str | None, files: dict[tuple[str, str], str]
) -> tuple[str, str]:
    """A launch argument's value and what sets it: a setting, Open AD Kit, or
    the settings file that passes it."""
    if argument not in service.passed:
        return default or "", "default"
    in_file = files.get((service.setting, argument), "the shell")
    return service.passed[argument], service.fixed.get(argument) or ("Open AD Kit" if argument in service.fixed else in_file)


def find_rows(
    services: dict[str, launch_args.LaunchService],
    settings_rows: list[tuple[str, str, str]],
    files: dict[tuple[str, str], str],
    word: str,
) -> list[tuple[str, str, str, str]]:
    """The settings, launch arguments and node parameters whose name contains
    word: kind, name, value and what sets it."""
    rows = [("setting", name, value, source) for name, source, value in settings_rows]
    probed = nodes.probe_all(services.values())
    for service in services.values():
        defaults, found = probed.get(service.name, ({}, []))
        # What its command passes is known without the image, also when no launch file declares it.
        rows += [
            ("argument", f"{service.name}:{argument}",
             *argument_row(service, argument, defaults.get(argument, (None, ""))[0], files))
            for argument in sorted({*defaults, *service.passed})
        ]
        rows += [
            ("parameter", f"{node.label}:{name}", shown_value(parameter.value), parameter.source)
            for node in found for name, parameter in sorted(node.parameters.items())
        ]
    return [row for row in rows if word.lower() in row[1].lower()]


def parameter_rows(node: nodes.Node, running: dict[str, Any] | None) -> list[tuple[str, ...]]:
    """A node's parameters with the file each comes from. With the values of
    the running node, a column says where they differ: another value, or
    `not read` for a parameter of a file that the node does not declare."""
    rows = []
    for name, parameter in sorted(node.parameters.items()):
        row = [name, shown_value(parameter.value), parameter.source]
        if running is not None:
            now = running[name] if name in running else "not read"
            row.insert(2, "" if now == parameter.value else shown_value(now))
        rows.append(tuple(row))
    return rows


def split_node_name(name: str) -> tuple[str, str]:
    service, colon, node = name.partition(":")
    if not colon:
        raise UsageError(f"{name!r} is not a node's name; name one as SERVICE:NODE, as --find prints it")
    return service, node


def node_named(
    deployment: Deployment, services: dict[str, launch_args.LaunchService], found: list[nodes.Node], name: str
) -> nodes.Node:
    """A node named SERVICE:NODE, by the end of its name or by its full name."""
    service_name, node_name = split_node_name(name)
    service = launch_service(deployment, services, service_name)
    theirs = [node for node in found if node.service.name == service.name]
    matching = nodes.find_node(theirs, node_name)
    if len(matching) > 1:
        raise OpenADKitError(f"{name} stands for several nodes: {', '.join(node.label for node in matching)}; name one of them")
    if not matching:
        close = [node.label for node in theirs if node_name.rsplit("/", 1)[-1] in node.name][:5]
        hint = f"; did you mean {', '.join(close)}" if close else ""
        raise UnknownName(
            f"{deployment.name} has no node {name}{hint}; list them with: openadkit config {deployment.name} --service {service.name}"
        )
    return matching[0]


def change_hint(catalog: Catalog, deployment: Deployment, name: str) -> str:
    """How to change what a listing shows: in a kit, with --set."""
    if catalog.kind == "kit":
        return (
            f"change one: openadkit config {deployment.name} --set {name}=VALUE, then openadkit restart "
            "(without the deployment: for all of the kit's)"
        )
    return (
        f"change one in a kit of your own (openadkit new), or give a setting for one run in the shell, "
        f"as in NAME=VALUE openadkit run {deployment.name}"
    )


def config_command(root: Path, catalog: Catalog, deployment: Deployment, args: argparse.Namespace) -> int:
    if args.set or args.unset:
        if args.service or args.find or args.node:
            raise UsageError("--service, --find and --node list; they do not combine with --set or --unset")
        if catalog.kind != "kit":
            raise UsageError(
                f"{deployment.name} is the release's: change it in a kit of your own (openadkit new), "
                f"or give a setting for one run in the shell, as in NAME=VALUE openadkit run {deployment.name}"
            )
        changes: list[tuple[str, str | None]] = [(name, None) for name in args.unset]
        for item in args.set:
            name, separator, value = item.partition("=")
            if not separator:
                raise UsageError(f"--set takes NAME=VALUE, got {item!r}")
            changes.append((name, value))
        # A node parameter is named SERVICE:NODE:PARAMETER, where a node the launch files give
        # no name goes by its plugin, as @pkg::Plugin. Its parameters are written to
        # other files than settings are, so one command changes one or the other, whole.
        parameters = [change for change in changes if change[0].count(":") >= 2]
        if parameters and len(parameters) < len(changes):
            raise UsageError("change node parameters in a command of their own, apart from settings and launch arguments")
        (edit_parameters if parameters else edit_settings)(root, catalog, deployment, args, changes)
        print("a running deployment applies it with: openadkit restart")
        return 0
    selection = select(root, catalog, deployment, args)
    services = launch_args.launch_services(deployment, selection)
    files = argument_files(root, deployment, selection)
    if args.find:
        rows = find_rows(services, setting_rows(root, catalog, deployment, selection), files, args.find)
        _print_table(("KIND", "NAME", "VALUE", "SET BY"), rows)
        print(f"\n{change_hint(catalog, deployment, 'NAME')}")
        return 0
    if args.node:
        # Only its service's launch files are read.
        service = launch_service(deployment, services, split_node_name(args.node)[0])
        node = node_named(deployment, services, nodes.probe(service)[1], args.node)
        # A node the launch files give no name has one that only its code knows.
        project = deployment.project_name(selection.role)
        running = None
        if "/@" not in node.name and project in live.running_projects():
            running = live.node_parameters(project, node.service.name, node.name)
        headers = ("PARAMETER", "VALUE", "RUNNING", "SET IN") if running is not None else ("PARAMETER", "VALUE", "SET IN")
        _print_table(headers, parameter_rows(node, running))
        if running is not None:
            print("\nRUNNING: empty where the running node has the value, or else what it has")
        print(f"\n{change_hint(catalog, deployment, f'{node.label}:PARAMETER')}")
        return 0
    if args.service:
        service = launch_service(deployment, services, args.service)
        included, found = nodes.probe(service)
        _print_table(("ARGUMENT", "VALUE", "SET BY", "DESCRIPTION"), [
            (name, *argument_row(service, name, default, files), description)
            for name, (default, description) in sorted(included.items())
        ])
        print()
        _print_table(("NODE", "PARAMETERS"), [(node.label, str(len(node.parameters))) for node in found])
        print(f"\n{change_hint(catalog, deployment, f'{service.name}:ARGUMENT')}")
        print(f"list a node's parameters: openadkit config {deployment.name} --node SERVICE:NODE")
        return 0
    _print_table(("SETTING", "SET IN", "VALUE"), setting_rows(root, catalog, deployment, selection))
    print()
    # The launch arguments a settings file passes; the settings above pass the others.
    _print_table(("LAUNCH ARGUMENT", "SET IN", "VALUE"), [
        (f"{service.name}:{argument}", *reversed(argument_row(service, argument, None, files)))
        for service in services.values() for argument in sorted(service.passed) if argument not in service.fixed
    ])
    print(f"\nfind a setting, a launch argument or a node parameter: openadkit config {deployment.name} --find WORD")
    print(
        f"list a service's launch arguments and nodes: openadkit config {deployment.name} --service SERVICE"
        f" ({', '.join(services)})"
    )
    print(change_hint(catalog, deployment, "NAME"))
    return 0


def edit_parameters(
    root: Path, catalog: Catalog, deployment: Deployment, args: argparse.Namespace, changes: list[tuple[str, str | None]]
) -> None:
    """--set and --unset for a node parameter, named SERVICE:NODE:PARAMETER: edit the
    config override of the file the node reads it from, of the deployment or
    of the kit."""
    directory = (deployment.root if args.kit_wide else deployment.directory) / "config"
    services = launch_args.launch_services(deployment, select(root, catalog, deployment, args))
    found = nodes.read(services.values())
    edits: dict[str, dict[tuple[str, str], tuple[str | None, Any]]] = {}
    readers = {}
    for name, value in changes:
        node_name, _, parameter_name = name.rpartition(":")
        node = node_named(deployment, services, found, node_name)
        parameter = node.parameters.get(parameter_name)
        if parameter is None:
            raise UnknownName(
                f"{node.label} is given no parameter {parameter_name}; list them with: openadkit config {deployment.name} --node {node.label}"
            )
        if parameter.override is None:
            raise OpenADKitError(f"{name}: the launch files pass it and its source was not found, so no config override changes it")
        edits.setdefault(parameter.override, {})[parameter.section, parameter_name] = (value, parameter.value)
        readers[parameter.override] = node.service
        # An override changes the file, so it changes the parameter for every node that reads it there.
        shared = sorted({
            other.label for other in found
            if other is not node and (theirs := other.parameters.get(parameter_name))
            and (theirs.file, theirs.section) == (parameter.file, parameter.section)
        })
        if shared:
            print(f"note: {parameter_name} of {parameter.source} is also read by {', '.join(shared)}", file=sys.stderr)
        # The deployment's layer is read after the kit's.
        if value is not None and args.kit_wide and parameter.layer == "deployment":
            later = shown_path(root, deployment.directory / "config" / parameter.override)
            print(f"note: {later} also sets {parameter_name}, and wins", file=sys.stderr)
    # Every file's new text first, so a refused change leaves all of them as they were.
    texts = {
        directory / override: nodes.edit_override(readers[override], directory / override, changed)
        for override, changed in edits.items()
    }
    for path, text in texts.items():
        if text:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        else:
            path.unlink()
            for parent in path.relative_to(directory).parents[:-1]:
                if any((directory / parent).iterdir()):
                    break
                (directory / parent).rmdir()
        print(f"{'updated' if text else 'removed'} {shown_path(root, path)}")


def edit_settings(
    root: Path, catalog: Catalog, deployment: Deployment, args: argparse.Namespace, changes: list[tuple[str, str | None]]
) -> None:
    """--set and --unset for a setting: edit a settings file, refusing a name
    the deployment does not use. A launch argument, named SERVICE:ARGUMENT, is
    a word of the service's launch arguments setting, where the file holds
    only its own arguments."""
    path = (deployment.root if args.kit_wide else deployment.directory) / "settings.env"
    assignments: dict[str, str] = {}
    removals = []
    selection = None
    # The words of each edited launch arguments setting, as this file holds them.
    words: dict[str, list[str]] = {}
    for name, value in changes:
        service_name, colon, argument = name.partition(":")
        if colon:
            if selection is None:
                selection = select(root, catalog, deployment, args)
                services = launch_args.launch_services(deployment, selection)
                layers = settings.launch_argument_layers(deployment, selection.gpu)
            service = launch_service(deployment, services, service_name)
            launch_args.require_free(service, argument)
            if service.setting not in words and settings.builds_on_others(path, service.setting):
                raise OpenADKitError(
                    f"{service.setting} is built on other settings in {shown_path(root, path)}: change it there yourself"
                )
            held = words.setdefault(service.setting, layers.get(service.setting, {}).get(path, []))
            kept = [word for word in held if word.partition(":=")[0] != argument]
            if value is None and len(kept) == len(held):
                raise OpenADKitError(f"{shown_path(root, path)} does not pass {argument} to {service_name}")
            words[service.setting] = kept if value is None else [*kept, f"{argument}:={value}"]
            continue
        if not settings.SETTING_NAME.fullmatch(name):
            raise UsageError(f"{name!r} is not a setting, nor a launch argument named SERVICE:ARGUMENT")
        if value is None:
            removals.append(name)
        else:
            assignments[name] = value
    for name, held in words.items():
        if name in assignments or name in removals:
            raise UsageError(f"change {name} whole or by argument, not both in one command")
        if held:
            assignments[name] = shlex.join(held)
        else:
            removals.append(name)
    # Its own check: a name that one of the deployment's files still sets counts as known below.
    moved = {name: argument for name, argument in settings.moved_settings(deployment).items() if name in assignments}
    if moved:
        raise UnknownName(", ".join(f"{name} is a launch argument now: set {argument}" for name, argument in moved.items()))
    unknown = sorted(set(assignments).difference(settings.known_settings(deployment, catalog.pinned)))
    if unknown:
        raise UnknownName(
            f"{deployment.name} has no setting {', '.join(unknown)}; list them with: openadkit config {deployment.name}"
        )
    changed = frozenset(assignments) | frozenset(removals)
    # A change that a service's launch files cannot be read with is refused, if they could be before it.
    reached = launch_args.reaches_launch(deployment, set(changed))
    if reached:
        if selection is None:
            selection = select(root, catalog, deployment, args)
            services = launch_args.launch_services(deployment, selection)
        unchanged = {service.name: service for service in services.values()}
    before = path.read_text() if path.is_file() else None
    settings.edit_settings_file(path, assignments, removals)
    if reached:
        try:
            # The selection above holds the settings as they were before the edit.
            selection = settings.resolve(deployment, catalog, args.ros_distro, args.gpu, role=args.role)
            launch_args.check(deployment, selection, changed=changed, before=unchanged)
        except BaseException:
            if before is None:
                path.unlink()
            else:
                path.write_text(before)
            raise
    gpu = args.gpu or deployment.requirements["gpu"] == "required"
    sources = settings.setting_sources(deployment, gpu)
    layers = settings.launch_argument_layers(deployment, gpu)
    passed = settings.launch_arguments(deployment, gpu)
    for name in assignments:
        if not name.endswith("_LAUNCH_ARGS"):
            if name in os.environ:
                print(f"note: the shell also sets {name}, and wins", file=sys.stderr)
            elif sources[name] != path:
                print(f"note: {shown_path(root, sources[name])} also sets {name}, and wins", file=sys.stderr)
            continue
        # A file read later wins by argument, not by setting.
        for word in layers[name][path]:
            if (later := passed[name][word.partition(":=")[0]])[1] != path:
                print(f"note: {shown_path(root, later[1])} also passes {later[0]} in {name}, and wins", file=sys.stderr)
    print(f"updated {shown_path(root, path)}")


def protect_outdated_data(deployment: Deployment, selection) -> None:
    """install_data replaces outdated data, which no live container may mount."""
    compose.require_data_unused(
        item["destination"] for item in data.check_installed_data(deployment, selection)
        if item["status"] == "outdated"
    )


def prepare_host(deployment: Deployment, selection) -> str:
    """Install the data and create the writable mounts the settings name, before
    Compose creates a container; return the resolved Compose model."""
    protect_outdated_data(deployment, selection)
    data.install_data(deployment, selection, force=False)
    return compose.create_writable_mounts(deployment, selection)


def fetch_command(root: Path, catalog: Catalog, deployment: Deployment, args: argparse.Namespace) -> int:
    selection = select(root, catalog, deployment, args)
    if args.force:
        # Replacing data a live container mounts deletes it under that container.
        compose.require_stopped(deployment)
        compose.require_data_unused(item["destination"] for item in data.check_installed_data(deployment, selection))
    else:
        protect_outdated_data(deployment, selection)
    data.install_data(deployment, selection, args.force)
    return 0


def run_command(root: Path, catalog: Catalog, deployment: Deployment, args: argparse.Namespace) -> int:
    selection = select(root, catalog, deployment, args)
    services = check_deployment(deployment, catalog, selection)
    if args.verify and deployment.verify is None:
        raise OpenADKitError(f"{deployment.name} declares no verify step")
    compose.check_daemon(selection)
    # An instance's network is its own, and noVNC is reached on the host's.
    skipped = services & ({"visualizer"} if args.no_visualizer or selection.instance is not None else set())
    project_name = deployment.project_name(selection.role, selection.instance)
    if selection.instance is not None:
        # An instance has a network and container names of its own, so it runs
        # beside any project but another of its number.
        clashing = compose.instance_clashes(deployment, selection)
        if clashing:
            raise OpenADKitError(
                f"{', '.join(live.display_name(project) for project in clashing)} already uses instance "
                f"{selection.instance} on this host; choose another instance or stop it "
                f"with: {compose.stop_commands(clashing)}"
            )
    else:
        # Deployments share host networking, fixed container names and the
        # default DDS domain, so only one runs at a time. Rerunning the same
        # project updates it in place; other roles of it, and instances, may share this host.
        others = compose.other_projects(deployment)
        if others:
            raise OpenADKitError(
                f"{', '.join(live.display_name(project) for project in others)} is already running; "
                f"stop it before starting this deployment: {compose.stop_commands(others)}"
            )
        conflict = compose.live_state_conflict(deployment, selection)
        if conflict:
            raise OpenADKitError(conflict)
        # A start that failed, or a Docker that restarted, leaves containers that
        # no longer run but keep their names; they stay until stop, for their logs.
        leftover = compose.stopped_other_projects(deployment, selection.role)
        if leftover:
            raise OpenADKitError(
                f"{', '.join(live.display_name(project) for project in leftover)} left stopped containers on this "
                f"host; remove them before starting this deployment: {compose.stop_commands(leftover)}"
            )
    # The checks above let only this run's own project be live: up recreates what changed.
    if project_name in compose.live_projects():
        print(f"already running: {deployment.name}{selection.selector}; updating it in place")
    model = prepare_host(deployment, selection)
    compose.require_local_images(catalog, selection, model, services - skipped)
    compose.build_images(deployment, selection, model, services - skipped)
    launch_args.check(deployment, selection, model)
    state = {
        "schemaVersion": 1,
        "cli": str(root_path()),
        "kit": str(root) if catalog.kind == "kit" else None,
        "deployment": deployment.name,
        "role": selection.role,
        "instance": selection.instance,
        "rosDistro": selection.ros_distro,
        "gpu": selection.gpu,
        "workspace": str(Path(args.ws).expanduser().resolve()) if args.ws else None,
        "skipped": sorted(skipped),
        "shell": selection.shell,
    }
    compose.write_run_state(project_name, state)
    hashes = compose.config_hashes(deployment, selection)
    started = time.monotonic()
    compose.start(deployment, selection, model, services, skipped)
    # What restart compares settings with, once every service runs with them.
    compose.write_run_state(project_name, state | {"hashes": hashes})
    run_report = compose.run_report(deployment, selection, catalog, model, started)
    compose.write_run_report(selection, run_report)
    print_run_next_steps(deployment, services - skipped, selection)
    if args.verify:
        return compose.verify(deployment, selection, services - skipped, run_report)
    return 0


def sharing_deployments(root: Path, catalog: Catalog, deployment: Deployment) -> dict[str, list[str]]:
    """The deployments that declare the same data, by resource name: the
    catalog's others and, in a kit, the release's too.

    They install it to the same place unless a host's settings move one, so
    deleting it for one deletes it for all of them.
    """
    owners = [(catalog, root)]
    if catalog.extended is not None:
        assert catalog.extended_root is not None
        owners.append((catalog.extended, catalog.extended_root))
    digests = {resource["name"]: data.source_digest(resource) for resource in deployment.data}
    sharing: dict[str, list[str]] = {}
    for owner, owner_root in owners:
        for name in sorted(owner.deployments):
            if owner is catalog and name == deployment.name:
                continue
            try:
                other = get_deployment(owner_root, owner, name)
            except OpenADKitError:
                # A deployment that does not load runs nothing; validate names its error.
                continue
            for resource in other.data:
                if digests.get(resource["name"]) == data.source_digest(resource):
                    sharing.setdefault(resource["name"], []).append(name)
    return sharing


def clean_command(root: Path, catalog: Catalog, deployment: Deployment, args: argparse.Namespace) -> int:
    if not deployment.data:
        print("no data resources declared")
        return 0
    warn_old_settings(root, deployment)
    selection = note_shell_settings(settings.resolve(deployment, catalog, data_only=True))
    installed = data.check_installed_data(deployment, selection)
    compose.require_stopped(deployment)
    compose.require_data_unused(item["destination"] for item in installed)
    # The user's own directories stay: clean deletes only what the CLI installed.
    present = {
        item["destination"]: item["name"] for item in installed
        if data.is_managed(item["destination"])
    }
    if not present:
        print(f"no data of {deployment.name} is installed")
        return 0
    sharing = sharing_deployments(root, catalog, deployment)
    print("delete:")
    for destination, name in present.items():
        shared = f" (also used by {', '.join(sharing[name])})" if name in sharing else ""
        print(f"  {destination}{shared}")
    if not args.yes:
        if not sys.stdin.isatty():
            raise OpenADKitError("clean deletes data; pass --yes to confirm without a terminal")
        try:
            answer = input("continue? [y/N] ")
        except EOFError:
            answer = ""
            print()
        if answer.strip().lower() not in ("y", "yes"):
            print("nothing deleted")
            return 0
    data.remove_installed_data(deployment, selection)
    return 0


# Live commands act on what runs on this host, from any directory: no deployment name.


def status_command(args: argparse.Namespace) -> int:
    """status and stop: what runs here, and what a stopped stack left behind."""
    every = getattr(args, "all_projects", False)
    if every and (args.role or args.instance is not None):
        raise UsageError("stop --all stops every deployment here; it takes no --role or --instance")
    # status lists instances too; stop leaves them running unless named, or with --all.
    every = every or (args.command == "status" and args.instance is None)
    projects = live.running_projects(args.role, args.instance, every=every)
    stopped = live.stopped_projects(args.role, args.instance, every=every)
    if not projects and not stopped:
        print(live.not_running(args.role, args.instance, stop=args.command == "stop"))
        return 0
    several = len(projects) + len(stopped) > 1
    for project in projects:
        if several:
            print(f"== {live.display_name(project)}", flush=True)
        if args.command == "status":
            live.status(project)
        else:
            live.stop(project)
    for project in stopped:
        if several or args.command == "status":
            print(f"== {live.display_name(project)} (stopped)", flush=True)
        if args.command == "status":
            live.status_stopped(project)
        else:
            live.stop(project)
    if stopped and args.command == "status":
        print(f"remove the stopped containers with: {compose.stop_commands(stopped)}")
    return 0


def logs_command(args: argparse.Namespace) -> int:
    live.logs(live.running_project(args.role, args.instance, stopped=True), args.follow, args.services)
    return 0


def restart_command(args: argparse.Namespace) -> int:
    """Recreate services of the running deployment, as run started them but
    with the current settings, config overrides and overlay workspace; from any directory."""
    if args.services and args.all_services:
        raise UsageError("name the services to restart, or pass --all")
    project = live.running_project(args.role, args.instance)
    state = compose.read_run_state(project)
    if state is None:
        raise OpenADKitError(
            f"{live.display_name(project)} has no record of how it was started; start it again with openadkit run"
        )
    # The CLI that ran the deployment recreates it: it resolves the kit the same way.
    run_with(Path(state["cli"]))
    root, catalog = load_catalog_around(Path(state["kit"]) if state["kit"] else root_path())
    deployment = get_deployment(root, catalog, state["deployment"])
    if state["workspace"]:
        deployment.use_workspace(Path(state["workspace"]))
    warn_old_settings(root, deployment)
    # The settings the shell gave `run`, unless this shell gives them again: they stay until `stop`.
    for name, value in state.get("shell", {}).items():
        os.environ.setdefault(name, value)
    selection = settings.resolve(
        deployment, catalog, state["rosDistro"], state["gpu"], role=state["role"],
        instance=state.get("instance"),
    )
    if selection.shell:
        print(f"note: taken from this shell, or the one that ran it: {', '.join(sorted(selection.shell))}", file=sys.stderr)
    compose.check_overlay_build(deployment, selection, catalog)
    running = set(live.running_services(project))
    model = prepare_host(deployment, selection)
    hashes = compose.config_hashes(deployment, selection)
    if args.all_services:
        # A service run skipped stays out until it has a container, even a stopped one.
        skipped = set(state["skipped"]) - running
        if skipped:
            skipped -= {container["service"] for container in live.containers(project)}
        services = compose.render(deployment, selection) - skipped
    elif args.services:
        # A service that is not up yet, such as a skipped visualizer, is still one to start.
        known = compose.render(deployment, selection)
        services = set(live.resolve_services(project, args.services, known))
    else:
        # What a restart is for: changed config, workspaces or image sources, and
        # settings changed since run or the last restart started a service.
        started = state.get("hashes") or {}
        services = set(live.hooked_services(project)) | {
            service for service in running if hashes.get(service) != started.get(service)}
        # A changed Dockerfile may fix a built service that crashed; a one-shot service that exited is done.
        done = compose.one_shot_services(deployment, selection) - running
        services |= compose.built_services(model) & {container["service"] for container in live.containers(project)} - done
    if not services:
        raise OpenADKitError(
            f"{live.display_name(project)} has no service that takes config overrides or an overlay workspace,"
            " or builds its image, to restart"
        )
    if not args.all_services:
        services |= live.namespace_followers(project, services)
    compose.build_images(deployment, selection, model, services)
    launch_args.check(deployment, selection, model)
    compose.recreate(deployment, selection, services)
    # Only now: a restart that failed leaves what the next one gives the deployment.
    state["shell"] = selection.shell
    state["hashes"] = (state.get("hashes") or {}) | {service: hashes[service] for service in services if service in hashes}
    compose.write_run_state(project, state)
    print(f"restarted: {', '.join(sorted(services))}")
    kept = sorted(running - services)
    if kept:
        print(f"kept running: {', '.join(kept)} (restart --all includes them)")
    return 0


def shell_command(args: argparse.Namespace) -> int:
    return live.shell(live.running_project(args.role, args.instance), args.service, args.command_args)


def record_command(args: argparse.Namespace) -> int:
    if bool(args.topics) == args.all_topics:
        raise UsageError("name the topics to record, or pass --all")
    output = Path(args.output).expanduser().resolve() if args.output else None
    bag = live.record(live.running_project(args.role, args.instance), args.topics, output)
    print(f"recorded: {bag}")
    return 0


@dataclass(frozen=True)
class Command:
    # install: the launcher runs it, so it has no handler. catalog: needs the kit. deployment: needs
    # a deployment of the kit. live: acts on what runs on this host.
    group: str
    help: str
    handler: Callable[..., int] | None = None
    arguments: Callable[[argparse.ArgumentParser], None] | None = None


COMMANDS = {
    "install": Command("install", "download and install a release bundle"),
    "upgrade": Command("install", "upgrade an installed release to the latest stable version"),
    "setup": Command("install", "install Ubuntu host dependencies"),
    "uninstall": Command("install", "remove the installed release and its launcher"),
    "list": Command("catalog", "list the deployments you can run", list_command, json_argument),
    "version": Command("catalog", "show the Open AD Kit version", version_command, json_argument),
    "validate": Command(
        "deployment", "validate a deployment without starting it", validate_command, validate_arguments
    ),
    "config": Command(
        "deployment", "list, find or change a deployment's settings and launch arguments",
        config_command, config_arguments,
    ),
    "compose": Command(
        "deployment", "print a deployment's resolved Compose model as JSON", compose_command, selection_arguments
    ),
    "fetch": Command("deployment", "download deployment data", fetch_command, fetch_arguments),
    "run": Command("deployment", "fetch data and start a deployment", run_command, run_arguments),
    "build": Command(
        "catalog", "build an overlay workspace in the pinned devel image", build_command, build_arguments
    ),
    "new": Command("catalog", "create a kit: a vehicle of your own on every deployment", new_command, new_arguments),
    "clean": Command("deployment", "delete a deployment's downloaded data", clean_command, clean_arguments),
    "status": Command("live", "show the running deployment", status_command),
    "logs": Command("live", "show the running deployment's logs", logs_command, logs_arguments),
    "restart": Command(
        "live", "recreate services to apply changed settings, config overrides and overlay workspaces", restart_command,
        restart_arguments,
    ),
    "shell": Command(
        "live", "open a shell, or run a command, in a running service with ROS sourced", shell_command,
        shell_arguments,
    ),
    "record": Command(
        "live", "record topics of the running deployment into a bag on the host", record_command, record_arguments
    ),
    "stop": Command("live", "stop and remove the running deployment", status_command, stop_arguments),
}

# These act on a kit, so they run with the CLI of the release it pins and
# download that release when it is missing. list, version and new only read
# the kit, and Tab completion asks list for the names: a directory someone else
# wrote must not start a download or a program it names there. They run with
# the pinned release only when it is installed, so an older openadkit never
# has to read a newer release's manifests.
ACTING_COMMANDS = frozenset({"validate", "config", "compose", "fetch", "run", "build", "clean"})
READING_COMMANDS = frozenset({"list", "version", "new"})
# Without a deployment name, these act on every deployment of the kit around them.
ALL_DEPLOYMENTS_COMMANDS = frozenset({"validate", "fetch"})

# The launcher runs these itself; main.py sees them only from a broken install.
INSTALL_USAGE = {
    "install": "openadkit install [--version vX.Y.Z] [--force]",
    "upgrade": "openadkit upgrade [--check]",
    "setup": "openadkit setup [--gpu] [--no-check]",
    "uninstall": "openadkit uninstall [--all]",
}


def build_parser() -> OpenADKitParser:
    parser = OpenADKitParser(
        prog="openadkit",
        description="Run Open AD Kit deployments.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  openadkit install --version vX.Y.Z\n"
            "  openadkit upgrade\n"
            "  openadkit setup\n"
            "  openadkit list\n"
            "  openadkit run planning-simulation\n"
            "  openadkit run logging-simulation --gpu\n"
            "  openadkit status\n"
            "  openadkit logs\n"
            "  openadkit stop"
        ),
    )
    # The metavar keeps argparse from printing every command name in the usage
    # line and again above the list of commands.
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND", parser_class=OpenADKitParser)
    parser.commands = subparsers.choices
    for name, command in COMMANDS.items():
        # Not capitalize(): it would lower the case of ROS, Compose and JSON.
        description = command.help[0].upper() + command.help[1:] + "."
        subparser = subparsers.add_parser(name, help=command.help, description=description)
        if command.arguments:
            command.arguments(subparser)
        if command.group == "deployment":
            subparser.help_inventory = "catalog"
        if command.group == "live":
            subparser.add_argument("--role", metavar="ROLE", help=LIVE_ROLE_HELP)
            subparser.add_argument("--instance", type=int, metavar="N", help=LIVE_INSTANCE_HELP)
        if command.group != "install":
            subparser.add_argument("--verbose", action="store_true", help=VERBOSE_HELP)
    return parser


def handle_each(handler: Callable[..., int], root: Path, catalog: Catalog, args: argparse.Namespace) -> list[int]:
    """Run a command on every deployment of a kit: one that fails does not hide
    the next, and one that does not run on this host as asked is only named."""
    results = []
    for name in catalog.deployments:
        try:
            results.append(handler(root, catalog, get_deployment(root, catalog, name), args))
        except UsageError:
            raise
        except Unsupported as error:
            print(f"skipped: {error}", file=sys.stderr)
        except OpenADKitError as error:
            print(f"error: {name}: {error}", file=sys.stderr)
            results.append(1)
    if not results:
        raise OpenADKitError("none of this kit's deployments runs on this host as asked")
    return results


def command_and_target(parser: OpenADKitParser, arguments: list[str]) -> tuple[str | None, str | None]:
    """The command and the deployment or workspace it names, read before parsing."""
    words = iter(arguments)
    name = next((word for word in words if not word.startswith("-")), None)
    if name not in COMMANDS or COMMANDS[name].group not in ("catalog", "deployment"):
        return name, None
    takes_value = {
        flag for action in parser.commands[name]._actions if action.nargs != 0 for flag in action.option_strings
    }
    for word in words:
        if word in takes_value:
            next(words, None)
        elif not word.startswith("-"):
            return name, word
    return name, None


def hand_over_before_parsing(parser: OpenADKitParser, arguments: list[str]) -> None:
    """Run a kit's command with the CLI of the release it pins before reading
    its options: this CLI may be older and not know them.

    The kit is the one around the deployment or workspace the command names by
    its directory, or else around the working directory. Only a command that
    acts or reads the kit hands over, and never to print its help.
    """
    name, target = command_and_target(parser, arguments)
    if name not in ACTING_COMMANDS | READING_COMMANDS or {"-h", "--help"} & set(arguments):
        return
    start = Path(target).expanduser().resolve() if target and is_path(target) else Path.cwd()
    hand_over(start, act=name in ACTING_COMMANDS)


def main() -> int:
    # A pipe would buffer stdout and let later errors on stderr come first when
    # both streams go to one pipe (`2>&1 | less`).
    sys.stdout.reconfigure(line_buffering=True)  # type: ignore[union-attr]
    # `openadkit --version` is `openadkit version`, also for the CLI a kit hands
    # the command to, which reads sys.argv.
    if sys.argv[1:2] == ["--version"]:
        sys.argv[1] = "version"
    arguments = sys.argv[1:]
    # `build ... -- ARGS` hands ARGS to colcon build as they are.
    colcon: list[str] = []
    if arguments[:1] == ["build"] and "--" in arguments:
        split = arguments.index("--")
        arguments, colcon = arguments[:split], arguments[split + 1:]
    parser = build_parser()
    try:
        hand_over_before_parsing(parser, arguments)
        args = parser.parse_args(arguments)
        args.colcon = colcon
        return dispatch(parser, args)
    except OpenADKitError as error:
        name, target = command_and_target(parser, arguments)
        if name != "validate" or "--json" not in arguments:
            raise
        # validate --json: one JSON document on stdout, also when the kit or
        # the deployment is invalid.
        print(json.dumps({"schemaVersion": 1, "deployment": target, "valid": False, "error": str(error)}))
        report(error)
        return 2 if isinstance(error, UsageError) else 1


def dispatch(parser: OpenADKitParser, args: argparse.Namespace) -> int:
    """Run the parsed command."""
    if getattr(args, "verbose", False):
        os.environ["OPENADKIT_VERBOSE"] = "1"
    if not args.command:
        parser.print_help()
        return 2
    command = COMMANDS[args.command]
    handler = command.handler
    if handler is None:
        print(f"error: run: {INSTALL_USAGE[args.command]}", file=sys.stderr)
        return 2
    if command.group == "live":
        compose.ensure_runtime_user()
        compose.require_docker()
        return handler(args)

    # A deployment or workspace named by its directory belongs to the kit around it.
    target = getattr(args, "deployment", None) or getattr(args, "workspace", None)
    start = Path(target).expanduser().resolve() if target and is_path(target) else Path.cwd()
    root, catalog = load_catalog_around(start, act=args.command in ACTING_COMMANDS)
    if command.group == "catalog":
        return handler(root, catalog, args)
    kit_argument = None
    if args.deployment and catalog.kind == "kit" and is_path(args.deployment) and start == root.resolve():
        # A kit named by its directory is the kit, as when the command runs inside it.
        kit_argument, args.deployment = args.deployment, None
    if not args.deployment and catalog.kind == "kit" and args.command == "config" and (args.set or args.unset):
        # Without a deployment the change is the kit's, for all of its deployments: one that has the name vouches for it.
        args.kit_wide = True
        errors = []
        for name in catalog.deployments:
            try:
                return handler(root, catalog, get_deployment(root, catalog, name), args)
            except (UnknownName, Unsupported) as error:
                # Another deployment may have the name; any other refusal is the change's.
                errors.append(error)
        raise next((error for error in errors if isinstance(error, UnknownName)), errors[0])
    if not args.deployment and catalog.kind == "kit" and len(catalog.deployments) == 1:
        # Naming a kit's only deployment adds nothing.
        args.deployment = next(iter(catalog.deployments))
    json_output = getattr(args, "json_output", False)
    if not args.deployment and catalog.kind == "kit" and args.command in ALL_DEPLOYMENTS_COMMANDS and not json_output:
        # Checking a kit, or fetching its data, covers each of its deployments.
        return max(handle_each(handler, root, catalog, args))
    if not args.deployment:
        if kit_argument:
            # From outside the kit, only its directory names a deployment.
            names = ", ".join(
                f"{kit_argument.rstrip('/')}/{KIT_DEPLOYMENTS_DIRECTORY}/{name}" for name in catalog.deployments
            )
            raise UsageError(f"{kit_argument} has several deployments; name one by its directory: {names}")
        if json_output:
            # One JSON document covers one deployment.
            raise UsageError(f"deployment name required; available: {available_deployments(catalog)}")
        require_deployment_name(args.command)
        list_deployments(root, catalog)
        return 2
    deployment = get_deployment(root, catalog, deployment_name(root, catalog, args.deployment))
    return handler(root, catalog, deployment, args)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except UsageError as error:
        report(error)
        raise SystemExit(2) from None
    except OpenADKitError as error:
        report(error)
        raise SystemExit(1) from None
    except KeyboardInterrupt:
        # Ctrl+C (for example during `logs --follow`) is a normal way to stop.
        print(file=sys.stderr)
        raise SystemExit(130) from None
    except PermissionError as error:
        print(f"error: permission denied: {error.filename or error}", file=sys.stderr)
        print("hint: check that your user owns this path", file=sys.stderr)
        raise SystemExit(1) from None
    except OSError as error:
        report(error)
        raise SystemExit(1) from None
