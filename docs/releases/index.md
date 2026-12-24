# Releases

[GitHub Releases](https://github.com/autowarefoundation/openadkit/releases) has
every version, with what changed. `openadkit upgrade` moves to the latest stable
one.

## What a Release Pins

One release is one tested combination. It pins one Autoware release, the ROS
distros and every container image by digest. `openadkit version` prints the
versions:

```text
Open AD Kit v2.2.0 · Autoware 2.0.0
```

| File | What it is |
|------|------------|
| `openadkit` | The installer |
| `openadkit-vX.Y.Z.tar.gz` | The CLI and the deployments |
| `release-metadata.json` | The image digests, the checksum of the bundle and the test results |
| `autoware-lock.repos`, `upstream-images.json` | The Autoware sources and upstream images it was built from |

The installer, the bundle and the metadata carry build provenance: [Verify a
Release](verification.md).

## Versions

Versions follow [Semantic Versioning](https://semver.org/), independent of
Autoware's. A new Autoware release comes in a minor version, and a breaking
change only in a major one. [Compatibility](compatibility.md) says what counts
as breaking.

A release can also carry a fix that is not in an Autoware release yet. The
release notes list those.

## Support

The latest stable release gets the fixes, security fixes included; older ones
are not patched.
[SUPPORT.md](https://github.com/autowarefoundation/openadkit/blob/main/.github/SUPPORT.md)
says where to ask, and
[SECURITY.md](https://github.com/autowarefoundation/openadkit/blob/main/.github/SECURITY.md)
how to report a vulnerability in private.

## Before v2.0.0

v2.0.0 is the first versioned release. It does not upgrade what had the name
before: the [2022 reference
design](https://autowarefoundation.github.io/open-ad-kit-docs/), the Docker
images of the Autoware repository from 2024, and this repository's unversioned
builds on Autoware 1.x.
