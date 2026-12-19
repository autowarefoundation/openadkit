#!/usr/bin/env python3
"""Render the architecture diagrams in docs/assets/images.

    python3 docs/diagrams.py          # write the SVG files
    python3 docs/diagrams.py --check  # fail when a file differs from what this renders

One overview of Open AD Kit, and one diagram per catalog deployment that shows
what the deployment runs, read from its Compose files. Each comes in a light and
a dark variant: an SVG in an <img> cannot follow the page's theme.

They draw a deployment the way RViz draws a drive: Autoware's images are stops
on a road, and the route is lit where the deployment runs, from Autoware's blue
to green. The colours are the same as in docs/assets/css/extra.css.
"""

import re
import sys
from html import escape
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "assets" / "images"

MONO = "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"
SANS = "'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
THEMES = {
    "light": {
        "text": "#0b0f19", "muted": "#5b6472", "off": "#858e9c", "road": "#e8ecf3",
        "accent": "#4f46e5", "ground": "#ffffff", "scan": "#bfc8d6",
        "route": ("#4f46e5", "#0b96dc", "#10a862"),
    },
    "dark": {
        "text": "#e2e8f0", "muted": "#9aa2ae", "off": "#667085", "road": "#1c2436",
        "accent": "#818cf8", "ground": "#0b0f19", "scan": "#303a52",
        "route": ("#818cf8", "#38bdf8", "#34d399"),
    },
}

# The Autoware pipeline, one component image each, in data-flow order.
PIPELINE = ["sensing-perception", "localization-mapping", "planning", "control", "vehicle-system"]
# The catalog, in the order the docs introduce it.
DEPLOYMENTS = [
    "planning-simulation", "scenario-simulation", "logging-simulation", "carla-simulation", "safety-island-simulation",
]
# What runs around the pipeline, in the order drawn. The simulator and the
# visualizer are component images too; the others a deployment brings.
AROUND = ["simulator", "Scenario Simulator", "CARLA", "rosbag", "Safety Island", "visualizer"]
IMAGES = {*PIPELINE, "simulator", "visualizer"}
IMAGE_BOX = {
    "SENSING_PERCEPTION_IMAGE": "sensing-perception",
    "SENSING_PERCEPTION_GPU_IMAGE": "sensing-perception",
    "LOCALIZATION_MAPPING_IMAGE": "localization-mapping",
    "PLANNING_IMAGE": "planning",
    "PLANNING_GPU_IMAGE": "planning",
    "CONTROL_IMAGE": "control",
    "VEHICLE_SYSTEM_IMAGE": "vehicle-system",
    "SIMULATOR_IMAGE": "simulator",
    "VISUALIZER_IMAGE": "visualizer",
    "SCENARIO_SIMULATOR_IMAGE": "Scenario Simulator",
    "CARLA_IMAGE": "CARLA",
}
# Services that are a box of their own, whatever image runs them.
SERVICE_BOX = {"rosbag": "rosbag", "safety-island": "Safety Island", "safety-island-bridge": "Safety Island"}


def compose_images(path: Path) -> dict[str, str]:
    """The image variable of each service of a Compose file and the files it includes."""
    model = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    images: dict[str, str] = {}
    for included in model.get("include") or []:
        images.update(compose_images(path.parent / included))
    for name, service in (model.get("services") or {}).items():
        match = re.match(r"\$\{(\w+)", (service or {}).get("image", ""))
        if match:
            images[name] = match.group(1)
    return images


def deployment_boxes(name: str) -> set[str]:
    """The boxes a deployment's default mode runs."""
    boxes = set()
    for service, image in compose_images(ROOT / "deployments" / name / "compose.yaml").items():
        boxes.add(SERVICE_BOX.get(service) or IMAGE_BOX[image])
    return boxes


class Svg:
    def __init__(self, theme: str, width: int, height: int, title: str, desc: str):
        start, middle, end = THEMES[theme]["route"]
        self.c = THEMES[theme] | {"route": "url(#route)"}
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
            f'height="{height}" role="img" aria-labelledby="title desc">',
            f'  <title id="title">{escape(title)}</title>',
            f'  <desc id="desc">{escape(desc)}</desc>',
            f'  <linearGradient id="route" gradientUnits="userSpaceOnUse" x1="0" x2="{width}" y1="0" y2="0">'
            f'<stop stop-color="{start}"/><stop offset="0.5" stop-color="{middle}"/>'
            f'<stop offset="1" stop-color="{end}"/></linearGradient>',
        ]

    def add(self, element: str) -> None:
        self.parts.append("  " + element)

    def text(self, x, y, content, *, font=SANS, size=15, weight=400, fill="text", anchor="middle"):
        self.add(
            f'<text x="{x:g}" y="{y:g}" text-anchor="{anchor}" font-family="{font}" font-size="{size}" '
            f'font-weight="{weight}" fill="{self.c[fill]}">{escape(content)}</text>'
        )

    def scan(self, x, y) -> None:
        """The brand's texture: the rings a lidar leaves on the ground around the vehicle."""
        for ring in range(1, 9):
            self.add(
                f'<ellipse cx="{x}" cy="{y}" rx="{ring * 62}" ry="{ring * 22}" fill="none" stroke="{self.c["scan"]}" '
                f'stroke-width="1.6" stroke-linecap="round" stroke-dasharray="0 {4 + ring}"/>'
            )

    def line(self, path: str, colour: str, width: float) -> None:
        self.add(
            f'<path d="{path}" fill="none" stroke="{self.c[colour]}" stroke-width="{width}" '
            'stroke-linecap="round" stroke-linejoin="round"/>'
        )

    def stop(self, x, y, on=True) -> None:
        fill, stroke = ("route", "ground") if on else ("ground", "off")
        self.add(
            f'<circle cx="{x:g}" cy="{y:g}" r="{8 if on else 5}" fill="{self.c[fill]}" '
            f'stroke="{self.c[stroke]}" stroke-width="2.5"/>'
        )

    def vehicle(self, path: str, seconds: int, rest: int) -> None:
        """The arrow of the Autoware mark, driving the route; it rests for who prefers no motion."""
        self.add(
            f'<style>.ego{{offset-path:path("{path}");offset-distance:{rest}%}}'
            f"@media (prefers-reduced-motion:no-preference){{.ego{{animation:drive {seconds}s linear infinite}}}}"
            "@keyframes drive{from{offset-distance:0%}to{offset-distance:100%}}</style>"
        )
        self.add(
            f'<path class="ego" d="M13 0L-9 10L-3 0L-9 -10Z" fill="{self.c["text"]}" '
            f'stroke="{self.c["ground"]}" stroke-width="2.5" stroke-linejoin="round"/>'
        )

    def render(self) -> str:
        return "\n".join([*self.parts, "</svg>"]) + "\n"


def title(name: str) -> str:
    return name.replace("-", " ").title().replace("Carla", "CARLA")


def overview(theme: str) -> str:
    svg = Svg(
        theme,
        1000,
        372,
        "Open AD Kit: Autoware as images, deployments and one command",
        "Open AD Kit packages Autoware into component images: sensing-perception, localization-mapping, "
        "planning, control and vehicle-system, with a simulator and a visualizer. Deployments combine them "
        "into ready-to-run stacks: Planning, Scenario, Logging, CARLA and Safety Island Simulation, and your "
        "own kit puts your vehicle on top of one. The same images run on an Ubuntu host with Docker Compose, "
        "split over two hosts, or on in-vehicle Linux with AutoSD.",
    )
    columns = {
        6: ("Component images", "Autoware, one image per function", [*PIPELINE, "simulator", "visualizer"], MONO),
        360: (
            "Deployments", "ready-to-run stacks of those images",
            [title(name) for name in DEPLOYMENTS], SANS,
        ),
        710: ("Hosts", "the same images on each", [], SANS),
    }
    route = "M14 52H980"
    svg.line(route, "road", 24)
    svg.line(route, "route", 5)
    svg.text(360, 26, "openadkit run", font=MONO, size=14, fill="accent", anchor="start")
    for x, (name, note, items, font) in columns.items():
        svg.stop(x + 8, 52)
        svg.text(x, 108, name, size=20, weight=600, anchor="start")
        svg.text(x, 131, note, size=14, fill="muted", anchor="start")
        for row, item in enumerate(items):
            svg.text(x, 171 + row * 29, item, font=font, anchor="start")
    svg.text(360, 171 + len(DEPLOYMENTS) * 29, "+ your kit: your vehicle on top", weight=600, fill="accent", anchor="start")
    hosts = [("Ubuntu", "Docker Compose"), ("Two hosts", "Zenoh, experimental"),
             ("In-vehicle Linux", "AutoSD, experimental")]
    for row, (name, note) in enumerate(hosts):
        svg.text(710, 171 + row * 58, name, anchor="start")
        svg.text(710, 192 + row * 58, note, size=14, fill="muted", anchor="start")
    svg.vehicle(route, 12, 100)
    return svg.render()


# The road: Autoware's images along the top, what drives them along the bottom.
TOP, BOTTOM = 84, 264
STOPS = dict(zip(PIPELINE, range(90, 700, 140)))
CORNER = "A60 60 0 0 1"
WEST = f"H90{CORNER} 30 {BOTTOM - 60}V{TOP + 60}{CORNER} 90 {TOP}"
LOOP = f"M300 {TOP}H650{CORNER} 710 {TOP + 60}V{BOTTOM - 60}{CORNER} 650 {BOTTOM}{WEST}Z"
# A simulator that stands in for sensing: the route turns off before that stop.
SHORTCUT = f"H200A40 40 0 0 1 160 {BOTTOM - 40}V{TOP + 40}A40 40 0 0 1 200 {TOP}"
# A recording plays into the stack once: no loop.
REPLAY = f"M230 {BOTTOM}{WEST}H230"
# The Safety Island gives the control command in place of control's own follower.
SIDING = f"H370C415 {TOP} 400 {TOP + 50} 440 {TOP + 50}S465 {TOP} 510 {TOP}"


def deployment(name: str, theme: str) -> str:
    on = deployment_boxes(name)
    unknown = on - set(PIPELINE) - set(AROUND)
    if unknown:
        raise SystemExit(f"{name}: no place in the diagram for {sorted(unknown)}")
    around = [box for box in AROUND if box in on]
    svg = Svg(
        theme,
        740,
        350,
        f"What {title(name)} runs",
        f"openadkit run {name} starts {', '.join([box for box in PIPELINE if box in on] + around)}, "
        "which talk over ROS 2.",
    )
    svg.scan(370, 174)
    route = REPLAY if "rosbag" in on else LOOP
    if "sensing-perception" not in on:
        route = route.replace(WEST, SHORTCUT)
    if "Safety Island" in on:
        route = route.replace("H650", SIDING + "H650", 1)
    svg.line(LOOP, "road", 24)
    svg.line(route, "road", 24)
    svg.line(route, "route", 5)

    for label, x in STOPS.items():
        svg.stop(x, TOP, label in on)
        # A long name breaks after its hyphen.
        lines = label.replace("-", "-\n").split("\n")
        for row, line in enumerate(reversed(lines)):
            svg.text(x, TOP - 26 - row * 18, line, font=MONO, weight=500, fill="text" if label in on else "off")
    if "Safety Island" in on:
        svg.stop(440, TOP + 50)
        svg.text(456, TOP + 82, "Safety Island", weight=500)
    drivers = [box for box in around if box not in ("Safety Island", "visualizer")]
    for label, x in zip(drivers, [230] if "rosbag" in on else [370] if len(drivers) == 1 else [470, 270], strict=True):
        svg.stop(x, BOTTOM)
        svg.text(x, BOTTOM + 34, label, font=MONO if label in IMAGES else SANS, weight=500)

    if "visualizer" in on:
        svg.add(
            f'<rect x="350" y="144" width="40" height="28" rx="4" fill="{svg.c["ground"]}" '
            f'stroke="{svg.c["text"]}" stroke-width="2"/><path d="M363 170L368 152H372L377 170Z" fill="{svg.c["route"]}"/>'
        )
        svg.text(370, 196, "visualizer", font=MONO, weight=500)
        svg.text(370, 216, "RViz in your browser", size=13, fill="muted")

    svg.stop(205, 336)
    svg.text(222, 341, "runs in this deployment", size=13, fill="muted", anchor="start")
    svg.stop(400, 336, on=False)
    svg.text(415, 341, "not in this deployment", size=13, fill="muted", anchor="start")
    svg.vehicle(route, 8 if "rosbag" in on else 16, 80 if "rosbag" in on else 0)
    return svg.render()


def scan() -> str:
    """The texture alone, for the site's footer: extra.css colours it."""
    svg = Svg("light", 1000, 180, "Lidar scan", "The rings a lidar leaves on the ground around the vehicle.")
    svg.scan(500, 180)
    return svg.render()


def diagrams() -> dict[str, str]:
    files = {"scan.svg": scan()}
    changed = {path.parent.name for path in (ROOT / "deployments").glob("*/deployment.json")} ^ set(DEPLOYMENTS)
    if changed:
        raise SystemExit(f"DEPLOYMENTS in docs/diagrams.py and deployments/ differ: {', '.join(sorted(changed))}")
    for theme in THEMES:
        files[f"readme-hero-{theme}.svg"] = overview(theme)
        for name in DEPLOYMENTS:
            files[f"deployment-{name}-{theme}.svg"] = deployment(name, theme)
    return files


def main() -> int:
    files = diagrams()
    check = "--check" in sys.argv[1:]
    # A deployment that is gone leaves its diagrams behind.
    stale = [path.name for path in OUT.glob("deployment-*.svg") if path.name not in files]
    if not check:
        for name in stale:
            (OUT / name).unlink()
        stale = []
    for name, content in files.items():
        path = OUT / name
        if not check:
            path.write_text(content, encoding="utf-8")
        elif not path.is_file() or path.read_text(encoding="utf-8") != content:
            stale.append(name)
    if stale:
        print(f"stale diagrams, run python3 docs/diagrams.py: {', '.join(stale)}", file=sys.stderr)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
