"""Check that the vehicle and sensor kit `openadkit new` makes still start as
Autoware's sample ones.

Their config files are copies of the sample packages' files, and their sensing
launch file includes the sample one. An Autoware update that changes either
would leave every new kit with stale copies, or with a sensing launch that
fails. Prints each difference and exits 1 when there is one.

Runs inside an image that has the sample packages, with ROS sourced by its
entrypoint and the CLI's cli/templates/kit/overlay_ws/src mounted at /template.
"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from ament_index_python.packages import get_package_share_directory

template = Path("/template")
problems = []
for copy in sorted(path for path in template.glob("kit_*/config/**/*") if path.is_file()):
    package, *rest = copy.relative_to(template).parts
    sample = Path(get_package_share_directory(package.replace("kit_", "sample_", 1)), *rest)
    if not sample.is_file() or sample.read_bytes() != copy.read_bytes():
        problems.append(f"{copy.relative_to(template)} is no longer a copy of {sample}")

passed = {arg.get("name") for arg in ET.parse(template / "kit_sensor_kit_launch/launch/sensing.launch.xml").iter("arg")}
sensing = Path(get_package_share_directory("sample_sensor_kit_launch"), "launch/sensing.launch.xml")
for arg in ET.parse(sensing).getroot().findall("arg"):
    if "default" not in arg.attrib and arg.get("name") not in passed:
        problems.append(f"kit_sensor_kit_launch does not pass {arg.get('name')}, which {sensing} needs")

print("\n".join(problems) or "ok     the kit template starts as the sample vehicle and sensor kit")
sys.exit(1 if problems else 0)
