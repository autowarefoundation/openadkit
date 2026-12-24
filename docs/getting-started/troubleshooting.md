# Troubleshooting

Start with these three. They name most problems, and the command that fixes
them:

```bash
openadkit status                         # what runs, and what is wrong
openadkit logs <service>                 # what it printed
openadkit validate <deployment> --data   # configuration and downloads
```

A start that fails leaves its containers, so you can read their logs. `openadkit
stop` removes them.

## Docker

### Permission denied

Your user is not in the `docker` group yet. Run `newgrp docker`, or log out and
back in after `openadkit setup`. Do not run `openadkit` with `sudo`.

### Docker Compose is too old

Open AD Kit needs Docker Compose 5.0 or newer, and Ubuntu's `docker-compose-v2`
package is older. Install Docker's
[`docker-compose-plugin`](https://docs.docker.com/compose/install/linux/), then
run `openadkit setup` again.

### The GPU is not found

Check that `nvidia-smi` works on the host; if not, install the NVIDIA driver.
Then run `openadkit setup --gpu`.

## Services

### A service is unhealthy

Usually one of its nodes died, and `openadkit status` names it, for example
`multi_object_tracker_node-4 died with exit code -9`. The service's other nodes
keep running, and nothing restarts the service by itself.

```bash
openadkit logs <service>
openadkit restart <service>
```

- If the name is a container such as `component_container_mt-1`, the logs name
  the node in it that crashed.
- If `api` says `not ready`, Autoware is not up yet: look for another service
  that is unhealthy or stopped.
- If the map service fails at the start, check `MAP_PATH`, `LANELET2_MAP_FILE`
  and `POINTCLOUD_MAP_FILE`.
- A component that fails to load does not make its service unhealthy: look for
  it in the logs.

### Autoware is too slow for the host

Compare the host with the
[requirements](../platforms/index.md#host-requirements). To save CPU, run with
`--no-visualizer`. Scenario Simulation can also [run slower than real
time](../deployments/scenario-simulation.md#settings).

In Logging Simulation, `--gpu` moves object detection to an NVIDIA GPU.

## Data

### Missing or incomplete

```bash
openadkit fetch <deployment>            # missing
openadkit fetch <deployment> --force    # incomplete
```

## Visualizer

### The page stays blank

Wait 30 seconds after `run` and reload. Then read `openadkit logs visualizer`.

### noVNC says "failed to connect"

Open the page with `http://`, not `https://`, unless you set a
[certificate](configuration.md#visualizer).

### Port 6080 is in use

Stop the program that uses it. The deployments use the host's network, so a
`ports:` mapping in a Compose file has no effect.

## Network

### ROS 2 nodes on another machine see nothing

ROS 2 traffic stays on the host by default. To open it, name the host's network
interface in the [settings](configuration.md#settings):

```bash
CYCLONEDDS_NETWORK_INTERFACE=eth0
```

The nodes on the other machine need the same middleware and domain:

```bash
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export ROS_DOMAIN_ID=1
```

The traffic has no authentication or encryption, so use a network you trust. A
[split-host](../deployments/split-host.md) deployment ignores this setting: its
bridge connects the hosts.

### Point clouds arrive slowly

Large messages need large UDP buffers. `openadkit setup` raises the kernel's
limits; check them, and whether packets are lost:

```bash
sysctl net.core.rmem_max     # 2147483647 after setup
nstat -az UdpRcvbufErrors    # a growing count means losses
```

## Still Stuck?

Ask on the [Autoware Discord](https://discord.gg/Q94UsPvReQ), or open a [GitHub
issue](https://github.com/autowarefoundation/openadkit/issues) with the output
of `openadkit version --json` and the logs.
