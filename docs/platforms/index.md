# Platforms

## Host Requirements

Ubuntu 22.04 or 24.04, on amd64 or arm64. Other Linux distributions may work but
are not tested.

| | Minimum | Recommended |
|---|---------|-------------|
| CPU | 8 cores | 16 cores |
| RAM | 16 GB | 32 GB |
| Disk | 50 GB | 100 GB SSD |

A GPU is optional, except for CARLA Simulation. It must be from NVIDIA, on
amd64:

| For | GPU memory |
|-----|------------|
| Planning Simulation with `--gpu` | 2 GB |
| Logging Simulation with `--gpu` | 4 GB |
| CARLA Simulation | 8 GB, 16 GB recommended |

## Support

| What | Level | Notes |
|------|-------|-------|
| Docker Compose on Ubuntu | **Supported** | |
| Humble and Jazzy images, amd64 and arm64 | **Supported** | Humble is the default |
| CARLA Simulation, and Logging Simulation with `--gpu` | **Supported** | amd64 only, checked by hand |
| [Planning Simulation with `--gpu`](../deployments/planning-simulation.md#gpu-mode) | **Experimental** | amd64 only, checked by hand |
| [Split-host roles](../deployments/split-host.md) | **Experimental** | |
| [Instances](../getting-started/cli.md#several-at-once) | **Experimental** | |
| [AutoSD](autosd.md) with Podman | **Experimental** | Planning Simulation only |

- **Supported:** each release ships it and keeps it
  [compatible](../releases/compatibility.md).
- **Experimental:** it works, but may change in a minor release.

## Boards

| Board | Status |
|-------|--------|
| R-Car X5H (arm64) | An AutoSD 10 image, in its own repository: [openadkit-rcar-x5h](https://github.com/autowarefoundation/openadkit-rcar-x5h). Tested by hand |
