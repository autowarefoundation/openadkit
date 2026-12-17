#!/usr/bin/env bash
# Build the Open AD Kit images for linux/riscv64.
#
# Usage: platforms/riscv64/build.sh [bake target or group ...]
#        (default: planning-simulation)
#
# Prepare autoware/ first, as in docs/development/build-from-source.md. The host
# needs qemu-user-static with binfmt support when it is not riscv64 itself.
set -euo pipefail

cd "$(dirname "$0")/../.."
here=platforms/riscv64
platform=linux/riscv64
export ROS_DISTRO=jazzy
# components/docker-bake.hcl takes the Autoware images as
# <UPSTREAM_REPO>:<name>-<distro>-<UPSTREAM_TAG>. Step 3 builds them locally
# under that name.
export UPSTREAM_REPO=autoware
UPSTREAM_TAG="$(cat .github/autoware.ref)"
export UPSTREAM_TAG
# ROS comes from the source build in step 1, so no ROS snapshot applies
# (components/shared/ros-snapshot).
export ROS_SNAPSHOT_JAZZY=none
image="${LOCAL_IMAGE:-ghcr.io/autowarefoundation/openadkit}"

# 1. ROS 2 Jazzy from source, in place of ros:jazzy-ros-base.
docker buildx build --platform "${platform}" --load \
  -f "${here}/ros-base.Dockerfile" -t openadkit-riscv64/ros:jazzy-ros-base .

# 2. Let the upstream acados role build its code generator from source.
#    The reverse check skips the patch when it is already applied.
patch="$(pwd)/${here}/autoware-acados.patch"
git -C autoware apply --reverse --check "${patch}" 2>/dev/null ||
  git -C autoware apply "${patch}"

# 3. Upstream Autoware base and core-devel, which step 4 builds on, and the
#    Autoware Core runtime image, which runs on a board with little memory.
(cd autoware && docker buildx bake --load \
  -f docker/docker-bake.hcl -f "../${here}/autoware-bake.hcl" \
  --set "*.platform=${platform}" \
  --set "base.tags=${UPSTREAM_REPO}:base-${ROS_DISTRO}-${UPSTREAM_TAG}" \
  --set "core-devel.tags=${UPSTREAM_REPO}:core-devel-${ROS_DISTRO}-${UPSTREAM_TAG}" \
  --set "core.tags=${UPSTREAM_REPO}:core-${ROS_DISTRO}-${UPSTREAM_TAG}" \
  base core-devel core)

# 4. Open AD Kit images on top of the local Autoware images. Their local tags
#    name the build host's architecture, so tag each image <target>-riscv64-jazzy
#    instead, as docs/development/build-from-source.md says for cross builds.
bake=(docker buildx bake -f components/docker-bake.hcl --set "*.platform=${platform}")
targets=("${@:-planning-simulation}")
tags=()
for target in $("${bake[@]}" --print "${targets[@]}" | python3 -c '
import json, sys
for name, target in json.load(sys.stdin)["target"].items():
    if target.get("tags"):
        print(name)
'); do
  tags+=(--set "${target}.tags=${image}:${target}-riscv64-${ROS_DISTRO}")
done
"${bake[@]}" --load "${tags[@]}" "${targets[@]}"
