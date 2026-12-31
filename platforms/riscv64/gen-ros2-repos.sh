#!/usr/bin/env bash
# Regenerate ros2.repos: every ROS 2 Jazzy package that the Autoware tree in
# autoware/src depends on, and every one that the component Dockerfiles install
# by name (the CUDA variants aside), with their dependencies, minus Autoware's
# own packages. The Autoware core image installs its run dependencies with
# rosdep over src/core alone, so a ROS package that it runs but that Autoware
# also keeps elsewhere in src (velodyne_description) comes from ROS as well.
# The output does not depend on the host architecture, so run this natively.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
src="$(cd "${here}/../../autoware/src" && pwd)"
# "ros-${ROS_DISTRO}-domain-bridge" in a Dockerfile -> domain_bridge
named="$({ grep -rhoE --include=Dockerfile 'ros-\$\{ROS_DISTRO\}-[a-z0-9-]+' "${here}/../../components" || true; } |
  sed 's/^ros-\${ROS_DISTRO}-//; s/-/_/g' | sort -u)"

# The bash entrypoint keeps /opt/ros/jazzy unsourced. If it were sourced,
# "rosdep keys --ignore-src" would drop every ROS package the image installs.
docker run --rm --entrypoint bash -e NAMED="${named}" -v "${src}:/src:ro" ros:jazzy-ros-base -c '
set -euo pipefail
apt-get update -qq >/dev/null
apt-get install -y -qq python3-rosinstall-generator >/dev/null 2>&1
rosdep update --rosdistro jazzy >/dev/null 2>&1
python3 - <<PY
import os
import subprocess
from catkin_pkg.packages import find_packages
from rosdistro import get_cached_distribution, get_index, get_index_url

ws = sorted({p.name for p in find_packages("/src").values()})
keys = set(subprocess.run(
    ["rosdep", "keys", "--from-paths", "/src", "--ignore-src"],
    capture_output=True, text=True, check=True).stdout.split())
core = set(subprocess.run(
    ["rosdep", "keys", "--from-paths", "/src/core", "--ignore-src"],
    capture_output=True, text=True, check=True).stdout.split())
keys |= core
ws = [p for p in ws if p not in core]
ros = set(get_cached_distribution(get_index(get_index_url()), "jazzy").release_packages)
# mimick_vendor: test-only, and Mimick has no riscv64 port.
# rmw_connextdds*: needs RTI Connext, which has no riscv64 build.
skip = ["mimick_vendor", "rmw_connextdds", "rmw_connextdds_common",
        "rti_connext_dds_cmake_module"]
subprocess.run(
    ["rosinstall_generator", "--rosdistro", "jazzy", "--deps", "--format", "repos",
     "--exclude", *ws, *skip, "--", "ros_base", "rmw_cyclonedds_cpp",
     *sorted((keys | set(os.environ["NAMED"].split())) & ros)],
    check=True)
PY
' > "${here}/ros2.repos"

echo "$(grep -c '^  [^ ].*:$' "${here}/ros2.repos") packages in ${here}/ros2.repos"
