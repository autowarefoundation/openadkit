# Quickstart

From nothing to a driving Autoware in about 10 minutes.

You need Ubuntu 22.04 or 24.04 with `sudo`, 8 CPU cores, 16 GB of RAM and 50 GB
of disk. You do not need a GPU or ROS: everything runs in containers. If `curl`
is missing, run `sudo apt install curl` first.

## 1. Install {: #install }

```bash
curl -fsSL https://github.com/autowarefoundation/openadkit/releases/latest/download/openadkit \
  | bash -s -- install
```

This puts `openadkit` in `~/.local/bin`. If that directory is not on your
`PATH`, the installer prints the line that adds it.

??? note "Install a fixed version, or check the files first"
    Name the version in both places:

    ```bash
    curl -fsSL https://github.com/autowarefoundation/openadkit/releases/download/vX.Y.Z/openadkit \
      | bash -s -- install --version vX.Y.Z
    ```

    To check where the files come from before you run them, see [Verify a
    Release](../releases/verification.md).

## 2. Set Up the Host {: #set-up-the-host }

```bash
openadkit setup
newgrp docker
```

`setup` installs Docker if the host has none, adds you to the `docker` group and
raises the kernel's UDP buffer limits, which sensor data needs. Run it as your
normal user; it asks for `sudo` itself. `newgrp docker` applies the new group to
this terminal, and your next login applies it everywhere.

For the deployments that use an NVIDIA GPU, install the NVIDIA driver and run
`openadkit setup --gpu`.

## 3. Run Planning Simulation {: #run-planning-simulation }

```bash
openadkit run planning-simulation
```

The first run downloads the images and a sample map. The command returns once
Autoware is ready, and prints the address of the visualizer.

## 4. Open the Visualizer {: #open-the-visualizer }

Open <http://localhost:6080/vnc.html?resize=remote&autoconnect=true> in your
browser. The password is `openadkit`.

If Autoware runs on another machine, forward its port first, then open the same
address on yours:

```bash
ssh -L 6080:localhost:6080 <user>@<host>
```

## 5. Drive {: #drive }

In RViz, the window you see in the browser:

1. Click **2D Pose Estimate**, then click a lane on the map and drag in its
   direction: the vehicle appears.
2. Click **2D Goal Pose** and do the same further along the road: Autoware plans
   the route.
3. Press **AUTO** in the AutowareStatePanel: the vehicle drives.

[Autoware's
guide](https://docs.autoware.org/main/simulation/planning-simulation/lane-driving/#2-set-an-initial-pose-for-the-ego-vehicle)
shows these steps in pictures.

## 6. Stop {: #stop }

```bash
openadkit stop
```

The images and the map stay on the host, so the next run starts faster.

## Next

- [Try another deployment](../deployments/index.md): scenarios, recorded data,
  CARLA, Safety Island
- [Put your own vehicle on it](../kits/create-a-kit.md)
- [Look into what runs](cli.md#look-into-a-running-deployment), or [fix what
  does not](troubleshooting.md)
