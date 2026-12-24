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
[Autoware](https://github.com/autowarefoundation/autoware) ecosystem. It
packages the autonomy stack into container images and combines them into
deployments that run with one command. Your own vehicle goes on top, without a
fork and without building Autoware.

<div class="grid cards" markdown>

- :lucide-rocket: **[Quickstart](getting-started/index.md)**

    Autoware driving on your Ubuntu machine in about 10 minutes. No GPU needed.

- :lucide-route: **[Deployments](deployments/index.md)**

    Five simulations, ready to run: planning, scenarios, recorded data, CARLA
    and Safety Island.

- :lucide-car-front: **[Create a Kit](kits/create-a-kit.md)**

    Your vehicle, parameters, packages and services, in a project of your own.

</div>

## How It Fits Together

![Open AD Kit: component images, deployments with your kit on top, and the hosts that run them](assets/images/readme-hero-light.svg#only-light)
![Open AD Kit: component images, deployments with your kit on top, and the hosts that run them](assets/images/readme-hero-dark.svg#only-dark)

- A **[component](deployments/components.md)** is a container image with one or
  more Autoware functions, such as `planning`.
- A **[deployment](deployments/index.md)** is the components, settings and data
  for one task, such as Planning Simulation.
- A **[kit](kits/create-a-kit.md)** is your project: only what you change, on
  top of the deployments.
- A **[release](releases/index.md)** is one version of it all: the CLI, the
  pinned images and the deployments.

Every deployment is a simulation. Open AD Kit makes no safety-certification or
production-readiness claim.
