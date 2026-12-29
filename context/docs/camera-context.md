# Camera context v1

This module reads an explicit snapshot. Core owns asset storage and selection. A calibration service estimates and writes results. A consumer reads the selected values and never follows a mutable selection file. No driver, simulator or solver process is required by the reader.

## Inputs and ownership

| Input | Owner | Meaning |
| --- | --- | --- |
| `--camera` | Core | Stable source ID shared by all supplied assets. |
| `--asset-json`, `--asset-pin-json` | Core | Selected extrinsic specification and its resource ID and commit ID. An explicit null asset has no measurement. |
| `--intrinsic-asset-json` | Core | Independent intrinsic specification or null. Dimensions, row-major matrices and distortion parameters come from the selected asset. |
| `--frame-roles-json` | Camera workflow | The parent and physical or simulated optical frame names. The actual calibration mode determines the child role. |
| `--target-offset-json` | Experiment | Current world origin offset in metres. |

The Core asset schema, the frozen context schema, and the Debian package revision are independent. The portable reader consumes the numeric fields of a selected asset. It does not implement Core permissions or certify a commit ID. Core must resolve the exact revision and check ownership before handing it to the reader.

## Coordinate and error rules

The stored transform maps camera optical coordinates to the parent frame. Translation is in metres. Orientation is fixed-axis roll, pitch and yaw in radians. The frozen output uses quaternion order x, y, z, w. The reader applies one world translation correction equal to the target offset minus the saved offset. Consumers use the resolved pose directly. A model-specific optical-to-link displacement and ROS launch arguments belong to the simulator.

A successful camera-context command writes one JSON object containing `resolvedExtrinsicJson` and `intrinsicJson`. No selected intrinsic produces an empty string. No selected extrinsic produces an explicit uncalibrated result. Missing or invalid identity, malformed values, mismatched roles and invalid pins fail with nonzero exit and no data on stdout. A disconnected camera does not change which asset was selected.

## Delivery

The base owns optical geometry, explicit document validation and frozen poses. It has no ROS imports or catkin build step. The optional Noetic adapter owns the command, CameraInfo rendering and ROS publication timestamps. Only the adapter may depend on the base. Each delivery unit owns its own product metadata and is built separately.

## Verification

The synthetic fixtures under `tests/contract/input` were emitted by Core's production session freezer using the in-memory calibration reader from its tests. They contain no operator data. On an isolated Noetic installation with the portable data package and its ROS1 adapter, run the following command against the candidate station workflow.

```sh
python3 -B tests/contract/check_reader.py /path/to/core-xgc/workflows/system/xgc.system.camera.json tests/contract/input
```

Both the world and physical camera readers must accept the three valid snapshots, reject the five malformed variants, preserve the immutable pin and match a single world-offset conversion. Keep the public CLI free of solver, storage and hardware dependencies. Changes to field direction, units, coordinate correction or required fields require a versioned migration and a cross-consumer test.
