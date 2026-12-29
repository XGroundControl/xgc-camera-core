cmake_minimum_required(VERSION 3.10)
project(xgc_camera_ros1)
find_package(catkin REQUIRED)
catkin_python_setup()
catkin_package()
catkin_install_python(PROGRAMS scripts/resolve_camera_context.py
  DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION})
