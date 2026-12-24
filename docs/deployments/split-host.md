# Split-host Simulation

!!! warning "Experimental"
    Split-host roles may change in a minor release.

Run Autoware on one machine and the simulator on another. Two deployments have
the **roles** for it:

| Deployment | First host | Second host |
|------------|------------|-------------|
| Scenario Simulation | `--role autoware` | `--role scenario` |
| CARLA Simulation | `--role autoware`, with an NVIDIA GPU | `--role carla`, with an NVIDIA GPU |

A [Zenoh](https://zenoh.io/) bridge on each host carries the ROS 2 topics
between them. The visualizer runs on the second host.

## 1. Prepare Both Hosts

- Do the [setup](../getting-started/index.md#set-up-the-host) on both, with the
  same Open AD Kit release.
- Connect them over one LAN. The simulation is sensitive to latency, so VPN and
  WAN links are not supported.
- Open port `7447/tcp` between the two hosts only. The bridge has no
  authentication.

## 2. Name the Addresses

In the deployment's [host settings
file](../getting-started/configuration.md#settings) on each host, use the hosts'
own LAN addresses, not `0.0.0.0`:

```bash
# First host
ZENOH_LISTEN=tcp/<first-host-ip>:7447
```

```bash
# Second host
ZENOH_LISTEN=tcp/<second-host-ip>:7447
ZENOH_PEER=tcp/<first-host-ip>:7447
```

## 3. Run

Start Autoware first, then the simulator, with the same `--ros-distro` if you
choose one:

```bash
openadkit run scenario-simulation --role autoware    # first host
openadkit run scenario-simulation --role scenario    # second host
```

For CARLA, run `carla-simulation` with `--role autoware` and `--role carla`.

The scenario results are on the second host. `openadkit status`, `logs`,
`restart` and `stop` act on the role that runs on their host. `record` works on
the first host only, since it needs the `api` service.

## Both Roles on One Machine

To try the roles without a second host, give each a port of its own on the
command line. Remove `ZENOH_LISTEN` and `ZENOH_PEER` from the host settings
file, since that wins.

```bash
ZENOH_LISTEN=tcp/127.0.0.1:7447 \
  openadkit run scenario-simulation --role autoware
ZENOH_LISTEN=tcp/127.0.0.1:7448 ZENOH_PEER=tcp/127.0.0.1:7447 \
  openadkit run scenario-simulation --role scenario
```

`status` and `stop` then act on both roles; the other commands need `--role`.
Each release tests Scenario Simulation this way. Two real hosts and CARLA are
checked by hand.

## What Crosses the Bridge

Only the topics in the deployment's `config/zenoh.json5` cross: simulation time,
transforms, vehicle status and commands, the AD API, the enabled sensors and
what the visualizer shows. The entries are regular expressions on full topic
names.

The point cloud map and camera images do not cross. CARLA's processed point
clouds cross at 2 Hz. To send another topic, such as a camera's, add it to the
file on both hosts.

All other ROS 2 traffic stays on the loopback of its host, in a ROS domain of
its role.

## If **AUTO** Is Unavailable

Restarting only the bridge or the CARLA interface can leave a topic that no
longer crosses. The first host's logs then show a timeout, such as
`/vehicle/status/steering_status topic is timeout`. Run `openadkit stop` on both
hosts and start both roles again.
