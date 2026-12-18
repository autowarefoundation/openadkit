<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/images/wordmark-dark.svg">
    <img src="docs/assets/images/wordmark-light.svg" width="337" alt="Open AD Kit">
  </picture>
</p>

<p align="center">
  The deployment layer for the Autoware ecosystem:<br>
  from one command to a driving Autoware.
</p>

<p align="center">
  <a href="https://autowarefoundation.github.io/openadkit/getting-started/"><b>Quickstart</b></a> ·
  <a href="https://autowarefoundation.github.io/openadkit/"><b>Documentation</b></a> ·
  <a href="https://autowarefoundation.github.io/openadkit/deployments/"><b>Deployments</b></a> ·
  <a href="https://autowarefoundation.github.io/openadkit/kits/create-a-kit/"><b>Create a Kit</b></a> ·
  <a href="https://discord.gg/Q94UsPvReQ"><b>Discord</b></a>
</p>

<p align="center">
  <a href="https://github.com/autowarefoundation/openadkit/releases"><img src="https://img.shields.io/github/v/release/autowarefoundation/openadkit?label=release&color=4f46e5" alt="Latest release"></a>
  <a href="https://autowarefoundation.github.io/openadkit/platforms/"><img src="https://img.shields.io/badge/ROS%202-Humble%20%7C%20Jazzy-4f46e5" alt="ROS 2 Humble and Jazzy"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-4f46e5" alt="Apache License 2.0"></a>
</p>

<p>
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/images/cover-still.webp">
    <img src="docs/assets/images/cover.webp" width="100%" alt="Planning Simulation in RViz: the ego vehicle follows its planned route, drawn in green on the point cloud map. The recording is sped up 2.5 times.">
  </picture>
</p>

[Autoware](https://github.com/autowarefoundation/autoware) provides the autonomy stack; Open AD Kit makes it deployable. It packages the stack into focused container images and ready-to-run deployments, with [Autoware Safety Island](https://autowarefoundation.github.io/autoware-safety-island/) alongside, and one CLI runs them the same way on every host.

## Quickstart

On Ubuntu 22.04 or 24.04, in about 10 minutes. No GPU needed.

```bash
# Install the CLI
curl -fsSL https://github.com/autowarefoundation/openadkit/releases/latest/download/openadkit \
  | bash -s -- install
export PATH="$HOME/.local/bin:$PATH"

# Prepare the host, then enter the docker group it adds you to
openadkit setup
newgrp docker

# Start Autoware
openadkit run planning-simulation
```

Open the address that `run` prints (password: `openadkit`). In RViz, set an initial pose and a goal, then press **AUTO**. `openadkit stop` ends it. The [full Quickstart](https://autowarefoundation.github.io/openadkit/getting-started/) has the details.

## How It Fits Together

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/images/readme-hero-dark.svg">
  <img src="docs/assets/images/readme-hero-light.svg" width="100%" alt="Open AD Kit packages Autoware into component images, combines them into ready-to-run deployments with your kit on top, and one command runs them on Ubuntu, on two hosts or on in-vehicle Linux.">
</picture>

## Deployments

| Deployment | What it runs | GPU |
|---|---|---|
| [Planning Simulation](https://autowarefoundation.github.io/openadkit/deployments/planning-simulation/) | Plan and follow a route on a sample map | Optional |
| [Scenario Simulation](https://autowarefoundation.github.io/openadkit/deployments/scenario-simulation/) | Predefined traffic scenarios in Scenario Simulator | No |
| [Logging Simulation](https://autowarefoundation.github.io/openadkit/deployments/logging-simulation/) | Replay recorded sensor data, sensing to localization | Optional |
| [CARLA Simulation](https://autowarefoundation.github.io/openadkit/deployments/carla-simulation/) | Closed-loop driving in the CARLA simulator | Required |
| [Safety Island Simulation](https://autowarefoundation.github.io/openadkit/deployments/safety-island-simulation/) | Planning Simulation controlled by the Safety Island | No |

CARLA Simulation runs on amd64 with Humble; the others run on amd64 and arm64, with Humble or Jazzy. Their GPU modes need amd64.

## Create a Kit

A [kit](https://autowarefoundation.github.io/openadkit/kits/create-a-kit/) puts your vehicle on top of these deployments. It holds only your differences: ROS packages, config overrides and extra services.

```bash
openadkit new my-kit && cd my-kit
openadkit run my-kit-planning-simulation

# After you change a package in overlay_ws/src
openadkit build && openadkit restart
```

## Community

- **Working Group** — Thursdays at 13:00 UTC, open to everyone: [calendar](https://www.google.com/calendar/event?eid=YnY4dmJxZTVsM2h2cWE1cTJ2NmhtOWdwMzZfMjAyNjA5MjRUMTMwMDAwWiBhdXRvd2FyZS5vcmdfNmxvbDBobzVmdDAyMTdoOGM2MHBpMWZtMzBAZw) · [agendas](https://github.com/orgs/autowarefoundation/discussions?discussions_q=label%3Ameeting%3Aopenadkit-wg)
- **Chat** — questions and design discussions on the [Autoware Discord](https://discord.gg/Q94UsPvReQ)
- **Contribute** — [CONTRIBUTING.md](CONTRIBUTING.md) has the development workflow and validation steps
