# AutoSD

!!! warning "Experimental"
    Open AD Kit on AutoSD may change in a minor release. It covers Planning
    Simulation.

AutoSD is the public preview of **Red Hat In-Vehicle OS**: CentOS Stream with a
real-time kernel, atomic updates, and containers run by Podman and systemd
instead of Docker. You turn a deployment into systemd units, and build them into
a disk image.

## 1. Generate the Units {: #generate-a-deployment }

`platforms/autosd/quadlet.py` translates the Compose model that `openadkit
config` prints. It is in the repository, not in the release, so clone the tag of
your release:

```bash
git clone --branch vX.Y.Z https://github.com/autowarefoundation/openadkit.git
cd openadkit
openadkit fetch planning-simulation
openadkit config planning-simulation \
  | python3 platforms/autosd/quadlet.py --output out --without visualizer \
      --root-password-hash "$(openssl passwd -6 <your-password>)"
```

| Output | What it is |
|--------|------------|
| `out/rootfs/etc/containers/systemd/` | A [Quadlet](https://docs.podman.io/en/latest/markdown/podman-systemd.unit.5.html) unit for each service |
| `out/rootfs/usr/share/openadkit/` | The files and data the services mount |
| `out/image.aib.yml` | The manifest of the disk image, with the root password you chose |

The script stops at anything it cannot translate, such as a writable mount. The
visualizer is one of them, so it stays out. The units run as root on the host's
network, and do not use AutoSD's isolated QM partition.

A kit's deployment works too: `openadkit config ./my-kit/deployments/<name>`.

## 2. Build the Image {: #building-an-autosd-image }

You need Podman and QEMU. Download the runner of [Automotive Image
Builder](https://gitlab.com/CentOS/automotive/src/automotive-image-builder), and
build its container:

```bash
curl -fL -o auto-image-builder.sh \
  "https://gitlab.com/CentOS/automotive/src/automotive-image-builder/-/raw/main/auto-image-builder.sh?ref_type=heads"
chmod +x auto-image-builder.sh
sudo bash ./auto-image-builder.sh build-builder --distro autosd10-sig
```

Then build the disk image, in the directory where you ran `quadlet.py`:

```bash
sudo mkdir -p /var/tmp/aib-work
sudo AIB_PODMAN_OPTIONS="-v /var/tmp/aib-work:/var/tmp" bash ./auto-image-builder.sh build \
  --distro autosd10-sig \
  --target qemu \
  --define-file platforms/autosd/vars.yml \
  out/image.aib.yml \
  localhost/openadkit:latest \
  disk.qcow2
sudo chown "$(logname)" disk.qcow2
```

`/var/tmp/aib-work` gives the builder space on disk; its own is in memory and
too small.

## 3. Run It {: #run-the-image }

```bash
air disk.qcow2
```

`air` is Automotive Image Builder's runner for virtual machines. Give the
machine at least 16 GB of memory, and log in as `root` with your password.

## What Is Tested

Each release runs the units under Podman on Ubuntu 24.04 and drives to the goal.
The disk image is not part of that: one was booted and driven by hand in QEMU,
with SELinux on and no network.
