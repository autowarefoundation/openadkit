# Example kit fixture

What CI puts on top of `openadkit new example-kit` (validation_matrix.py
`make_example_kits`) to exercise every kit extension point against a build:
settings in `settings.env`, a parameter override in `config/autoware/`, a C++
package and a changed dimension of the vehicle that `new` made in `overlay_ws/`
(the settings select that vehicle and its sensor kit), a
pinned external image (`external-images.json`, merged into the kit's
`openadkit.json`), and services with a healthcheck in the Compose file of its
first deployment, `deployments/example-kit-planning-simulation/compose.yaml`.
The kit runs Planning Simulation's verify step, then `checks/dev_loop.sh`: it
changes the C++ package, builds it, restarts and sees the change (evidence
level L3).

The kit's other deployments, one on each deployment of the release, share its
files. They have no Compose file, so they run their base's services. The cells
validate them; they do not run them.
