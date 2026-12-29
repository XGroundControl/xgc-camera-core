# Camera Core

Capture video on Linux with the C++14 V4L2 library. The runtime package
is **libxgc-camera0**. The **libxgc-camera-dev** package adds the headers,
CMake target, pkg-config file and inspection tool.

## Test without a camera

```sh
mkdir -p build
(cd build && cmake -DCMAKE_BUILD_TYPE=RelWithDebInfo ..)
cmake --build build
(cd build && ctest --output-on-failure)
```

After installing the development package, try synthetic capture.

```sh
xgc2-camera-inspect --synthetic --format nv12 --mode multi --width 16 --height 8 --fps 100 --capture 2
```

## Link a CMake application

```cmake
find_package(xgc2_camera REQUIRED CONFIG)
target_link_libraries(my_capture PRIVATE xgc2::camera)
```

Keep each frame alive while reading its buffers. Run start, read and stop
on one thread per camera. The capture library does not import ROS.

The [portable Python module and ROS1 adapter](context/README.md) are
separate packages for calibration documents and optical transforms.

See [LICENSE](LICENSE) for the BSD 3-Clause terms.
