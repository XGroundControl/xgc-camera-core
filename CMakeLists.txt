cmake_minimum_required(VERSION 3.10)
project(xgc_camera VERSION 0.1.0 LANGUAGES CXX)

include(GNUInstallDirs)
include(CMakePackageConfigHelpers)

option(XGC_CAMERA_BUILD_TESTING "Build xgc_camera tests" ON)
option(XGC_CAMERA_BUILD_TOOLS "Build xgc_camera command-line tools" ON)

if(NOT CMAKE_SYSTEM_NAME STREQUAL "Linux")
  message(FATAL_ERROR "xgc_camera currently requires Linux V4L2")
endif()

find_package(Threads REQUIRED)

add_library(xgc_camera SHARED
  src/camera.cpp
  src/synthetic_camera.cpp
  src/v4l2_camera.cpp
)
add_library(xgc::camera ALIAS xgc_camera)
set_target_properties(xgc_camera PROPERTIES
  OUTPUT_NAME xgc_camera
  EXPORT_NAME camera
  VERSION ${PROJECT_VERSION}
  SOVERSION 1
)
target_compile_features(xgc_camera PUBLIC cxx_std_14)
target_compile_options(xgc_camera PRIVATE -Wall -Wextra -Wpedantic)
target_include_directories(xgc_camera
  PUBLIC
    $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
    $<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>
  PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/src
)
target_link_libraries(xgc_camera PRIVATE Threads::Threads)

if(XGC_CAMERA_BUILD_TOOLS)
  add_executable(xgc-camera-inspect tools/xgc-camera-inspect.cpp)
  target_compile_features(xgc-camera-inspect PRIVATE cxx_std_14)
  target_compile_options(xgc-camera-inspect PRIVATE -Wall -Wextra -Wpedantic)
  target_link_libraries(xgc-camera-inspect PRIVATE xgc::camera)
endif()

install(TARGETS xgc_camera
  EXPORT xgc_cameraTargets
  ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR}
  LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
  RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
)
if(XGC_CAMERA_BUILD_TOOLS)
  install(TARGETS xgc-camera-inspect
    RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
  )
endif()
install(DIRECTORY include/ DESTINATION ${CMAKE_INSTALL_INCLUDEDIR})

configure_package_config_file(
  cmake/xgc_cameraConfig.cmake.in
  "${CMAKE_CURRENT_BINARY_DIR}/xgc_cameraConfig.cmake"
  INSTALL_DESTINATION "${CMAKE_INSTALL_LIBDIR}/cmake/xgc_camera"
)
write_basic_package_version_file(
  "${CMAKE_CURRENT_BINARY_DIR}/xgc_cameraConfigVersion.cmake"
  VERSION ${PROJECT_VERSION}
  COMPATIBILITY SameMajorVersion
)
install(FILES
  "${CMAKE_CURRENT_BINARY_DIR}/xgc_cameraConfig.cmake"
  "${CMAKE_CURRENT_BINARY_DIR}/xgc_cameraConfigVersion.cmake"
  DESTINATION "${CMAKE_INSTALL_LIBDIR}/cmake/xgc_camera"
)
install(EXPORT xgc_cameraTargets
  NAMESPACE xgc::
  DESTINATION "${CMAKE_INSTALL_LIBDIR}/cmake/xgc_camera"
)

configure_file(pkgconfig/xgc-camera.pc.in
  "${CMAKE_CURRENT_BINARY_DIR}/xgc-camera.pc" @ONLY)
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/xgc-camera.pc"
  DESTINATION "${CMAKE_INSTALL_LIBDIR}/pkgconfig")

install(FILES README.md LICENSE
  DESTINATION "${CMAKE_INSTALL_DATADIR}/doc/libxgc-camera-dev")

if(XGC_CAMERA_BUILD_TESTING)
  include(CTest)
  if(BUILD_TESTING)
    add_executable(xgc_camera_test test/camera_test.cpp)
    target_compile_features(xgc_camera_test PRIVATE cxx_std_14)
    target_compile_options(xgc_camera_test PRIVATE -Wall -Wextra -Wpedantic)
    target_include_directories(xgc_camera_test PRIVATE src)
    target_link_libraries(xgc_camera_test PRIVATE xgc::camera)
    add_test(NAME xgc_camera_test COMMAND xgc_camera_test)
  endif()
endif()
