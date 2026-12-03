# Overlay packages

Your ROS packages, which every Autoware service sources on top of Autoware.
Build them with `openadkit build` from the kit root.

The four `kit_*` packages are the kit's vehicle and sensor kit. They
start as the sample vehicle: its dimensions, sensor poses and lidar crop boxes
in `config/`, and its body, sensors and sensor launch files by reference. The
kit runs them once its `settings.env` selects them.

Add packages of your own next to them, for example with `ros2 pkg create`.
