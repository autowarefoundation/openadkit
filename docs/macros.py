"""The docs macros — single-source repeated reference facts.

The registry prefix comes from openadkit.json, the release manifest the release
reads it from, so the published docs cannot contradict the release. The image
table is generated from the image inventory (.github/image-inventory.json) so the
docs cannot drift from what CI builds.

Used by the `macros` plugin configured in zensical.toml. Reference in any page
under docs/ as `{{ registry }}` or `{{ image_table() }}`.
"""

import json
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
INVENTORY = REPO_ROOT / ".github" / "image-inventory.json"
MANIFEST = REPO_ROOT / "openadkit.json"


def _load_json(path, label):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Failed to read {label} at {path}: {exc}") from exc


def define_env(env):
    manifest = _load_json(MANIFEST, "release manifest")
    registry = manifest["imageRepository"]
    if not isinstance(registry, str) or not registry.strip():
        raise RuntimeError(
            "release manifest imageRepository must be a non-empty string"
        )
    env.variables["registry"] = registry

    @env.macro
    def image_table():
        """Markdown table of the released images, generated from the image inventory.

        The ROS distros column reflects the per-image `ros_distros` override in
        the inventory when present, otherwise the inventory-wide `ros_distros` list.
        """
        data = _load_json(INVENTORY, "image inventory")
        global_distros = data["ros_distros"]
        rows = [
            "| Image | ROS distros | Architectures |",
            "|-------|-------------|---------------|",
        ]
        for img in data["images"]:
            if not img.get("release", True):
                continue
            target = img["target"]
            distros = ", ".join(img.get("ros_distros", global_distros))
            arches = ", ".join(p.rsplit("/", 1)[-1] for p in img["platforms"])
            rows.append(f"| `{target}` | {distros} | {arches} |")
        return "\n".join(rows)
