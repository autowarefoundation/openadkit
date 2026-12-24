# Evidence

A release is a CI build that passed every test below. The images you pull are
the ones that were tested: a release never rebuilds them.

## What Is Tested

| Deployment | What must happen |
|------------|------------------|
| Planning Simulation | The vehicle drives to its goal. Also with the [AutoSD](../platforms/autosd.md) units, under Podman |
| Scenario Simulation | The scenarios pass. Also as two [split-host](../deployments/split-host.md) roles on one host |
| Logging Simulation | Localization and tracking follow the recording |
| Safety Island Simulation | The vehicle drives to its goal, controlled by the Safety Island |
| A [kit](../kits/create-a-kit.md) | The vehicle drives to its goal with every extension point in use. Then a changed package is built and restarted |

Each runs on Humble and Jazzy, on amd64 and arm64: one such combination is a
**cell**. It is the same test as `openadkit run <deployment> --verify`, without
the visualizer.

Every cell also checks that no service turns unhealthy, and that one does when a
node in it is killed. A failed cell is retried once; if it fails again, there is
no release.

## What Is Not {: #ci-exemptions }

- **CARLA Simulation and the GPU modes.** The CI machines have no GPU, so these
  are checked by hand. The CLI says so when you run CARLA Simulation.
- **Real time.** The CI machines have 4 cores, too few for Autoware in real
  time. Scenarios run at half speed, and the recording at a tenth.
- **Real hardware.** No vehicle, no board, and no two machines on a network.
- **Your kit.** The tests show that the extension points work, not that your
  changes do. [Test Your Kit](../kits/kit-guide.md#test-your-kit) shows how.

The release notes have the results, and `release-metadata.json` links to the
run.
