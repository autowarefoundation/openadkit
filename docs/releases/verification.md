# Verify a Release

The installer checks the bundle against the checksum in the release. To also
check that the files were built by this project's release workflow, verify them
before you run them. You need the [GitHub CLI](https://cli.github.com/) and
`jq`.

```bash
set -euo pipefail
VERSION=vX.Y.Z    # the release you want
BRANCH=main       # or the release/X.Y branch that released it
REPO=autowarefoundation/openadkit

gh release download "$VERSION" --repo "$REPO" \
  --pattern openadkit --pattern "openadkit-$VERSION.tar.gz" \
  --pattern release-metadata.json

# Built by the release workflow?
for asset in openadkit "openadkit-$VERSION.tar.gz" release-metadata.json; do
  gh attestation verify "$asset" --repo "$REPO" \
    --signer-workflow "$REPO/.github/workflows/release.yaml" \
    --source-ref "refs/heads/$BRANCH" --deny-self-hosted-runners
done

# The bundle that the metadata names?
jq -r --arg name "openadkit-$VERSION.tar.gz" \
  '.bundles[] | select(.name == $name) | .sha256 + "  " + .name' release-metadata.json \
  | sha256sum --check
```

Then install that version with the file you checked:

```bash
bash openadkit install --version vX.Y.Z
```

It downloads the bundle again and checks it. A published release cannot change,
so it is the same one.

`release-metadata.json` also holds the image digests (`.bom`) and the [test
results](evidence.md) (`.evidence`). Provenance says who built the files, not
that they are safe for a vehicle.
