# Build from Source

You need this only to change the images themselves. To run Open AD Kit, or to
add your own packages in a [kit](../kits/create-a-kit.md), the published images
are enough.

The build below takes about four hours, and `universe-common-devel` alone is
about 10 GB.

## Build and Run

1. Get the source and set up the host:

    ```bash
    git clone https://github.com/autowarefoundation/openadkit.git
    cd openadkit
    ./openadkit setup
    newgrp docker
    ```

2. Install the tool that imports Autoware's sources:

    ```bash
    sudo apt-get install -y pipx python3-yaml
    pipx install vcs2l
    export PATH="$HOME/.local/bin:$PATH"
    ```

3. Import the Autoware release this branch pins:

    ```bash
    export UPSTREAM_TAG=$(cat .github/autoware.ref)
    git init autoware
    git -C autoware fetch --depth 1 \
      https://github.com/autowarefoundation/autoware.git "$UPSTREAM_TAG"
    git -C autoware checkout --detach FETCH_HEAD
    python3 .github/scripts/export_autoware_lock.py \
      autoware/repositories/autoware.repos autoware.lock
    mkdir -p autoware/src
    vcs import --shallow autoware/src < autoware.lock
    python3 .github/scripts/autoware_patches.py apply autoware/src
    mkdir -p autoware/src/middleware/external
    touch autoware/src/middleware/external/.keep
    ```

4. Build the shared layer, then the images of Planning Simulation:

    ```bash
    docker buildx bake -f components/docker-bake.hcl common
    docker buildx bake -f components/docker-bake.hcl --load planning-simulation
    ```

5. Run them:

    ```bash
    ./openadkit run planning-simulation
    ```

A source checkout runs your local images, tagged `<image>-<arch>-<distro>`. When
one is missing, `run` names the command that builds it.

To build one image, name it: `... --load sensing-perception`. `component` builds
them all. `--load` puts the result in Docker; without it, only the build cache
has it.

| Variable | What it is |
|----------|------------|
| `UPSTREAM_TAG` | The Autoware release to build on; required |
| `ROS_DISTRO` | `humble`, the default, or `jazzy`. Run the result with `--ros-distro jazzy` |
| `ROS_SNAPSHOT_HUMBLE`, `ROS_SNAPSHOT_JAZZY` | The date of the ROS packages. It must match `UPSTREAM_TAG`; see [ROS snapshot](https://github.com/autowarefoundation/openadkit/blob/main/components/shared/ros-snapshot/README.md) |

## Run a CI Build Instead

To run the images of one CI build without building anything, take its tag from
the summary of its `build-all-images` run:

```bash
export OPENADKIT_BUILD={{ registry }}:<build-tag>    # such as 123456789-1
./openadkit run planning-simulation
```

## How the Images Fit Together

```mermaid
flowchart LR
    CORE["autoware:core-devel<br/>autoware:base"] --> UC["universe-common"]
    CORE --> UCD["universe-common-devel"]
    UC --> COMP["sensing-perception<br/>localization-mapping<br/>planning, control<br/>vehicle-system<br/>visualizer, simulator"]
    CUDA["autoware:base-cuda"] --> GPU["sensing-perception-cuda<br/>planning-cuda"]
    UCD -.-> GPU
```

`universe-common` compiles the shared part of Autoware Universe on Autoware's
devel image and copies the result onto its lean runtime image, so no build tool
reaches a runtime image. Each component adds its own packages to that. The CUDA
variants build on Autoware's CUDA images.

[`components/docker-bake.hcl`](https://github.com/autowarefoundation/openadkit/blob/main/components/docker-bake.hcl)
defines the builds, here and in CI.
[CI.md](https://github.com/autowarefoundation/openadkit/blob/main/.github/CI.md)
describes the pipeline.
