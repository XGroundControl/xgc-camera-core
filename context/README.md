# Camera data contract and ROS1 adapter

The portable package `python3-xgc-camera-contract` installs under the system Python directory and depends only on Python 3, NumPy and PyYAML. It validates immutable poses, coordinates, explicit files and numeric transformations. It never loads a ROS workspace. No solver, camera driver or renderer is included.

The optional `ros-noetic-xgc-camera-context` package in `adapters/ros1` owns CameraInfo serialization, ROS publication records and the command used in ROS1 camera workflows. Its Python namespace is `xgc_camera_ros1`. Gazebo owns placement and model-specific offsets. See [data rules](docs/camera-context.md).

The Noetic CLI takes explicit immutable inputs and needs no interactive shell setup.

```sh
/opt/ros/noetic/lib/xgc_camera_ros1/resolve_camera_context.py \
  --camera usb_cam --asset-json null \
  --target-offset-json '{"x":0,"y":0,"z":0}' \
  --frame-roles-json '{"parentFrame":"world","opticalFrames":{"sim":"sim_optical","phy":"phy_optical"}}'
```
