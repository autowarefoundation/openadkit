---
hide:
  - toc
---

# From one command to a driving Autoware

```bash
openadkit run planning-simulation
```

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/images/cover-still.webp">
  <img src="assets/images/cover.webp" width="1120" height="502" alt="Planning Simulation in RViz: the ego vehicle follows its planned route, drawn in green on the point cloud map. The recording is sped up 2.5 times.">
</picture>

Open AD Kit is the deployment layer for the
[Autoware](https://github.com/autowarefoundation/autoware) ecosystem. Autoware
provides the autonomy stack; Open AD Kit makes it deployable. It splits the
stack along the driving pipeline into focused container images, so a deployment
runs only what its task needs, and keeps each deployment the same from one host
to the next.

<div class="grid cards" markdown>

- :lucide-rocket: **[Quickstart](getting-started/index.md)**

    Run Planning Simulation on Ubuntu in about 10 minutes. No GPU, no build
    from source.

- :lucide-route: **[Deployments](deployments/index.md)**

    Five ready-to-run simulations: planning, scenario, logging, CARLA and
    Safety Island.

- :lucide-car-front: **[Create a Kit](kits/create-a-kit.md)**

    Your vehicle, packages, parameters and services on top of a deployment.

- :lucide-terminal: **[CLI & Maintenance](getting-started/cli.md)**

    Every command, host settings, upgrades and cleanup.

- :lucide-container: **[Components](deployments/components.md)**

    The images behind the deployments, one per Autoware function.

- :lucide-cpu: **[Platforms](platforms/index.md)**

    Support tiers, host requirements and boards, and AutoSD images.

</div>

## How It Fits Together

![Open AD Kit: component images, deployments with your kit on top, and the hosts one command runs them on](assets/images/readme-hero-light.svg#only-light)
![Open AD Kit: component images, deployments with your kit on top, and the hosts one command runs them on](assets/images/readme-hero-dark.svg#only-dark)

A [release](releases/index.md) ships the CLI, the pinned component images and a
catalog of ready-to-run [deployments](deployments/index.md). A
[kit](kits/create-a-kit.md) holds your packages, config overrides and services
on top of one of them.

It also integrates [Autoware Safety Island](https://autowarefoundation.github.io/autoware-safety-island/),
which runs on real-time operating systems and automotive hardware in a vehicle;
Safety Island Simulation runs its POSIX build in a container. Open AD Kit is not
an OTA service, a Kubernetes stack or a fork of upstream workloads, and it makes
no ASIL or NCAP certification claim.
