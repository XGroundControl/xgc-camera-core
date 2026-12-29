# Ubuntu 20.04 catkin uses Debian's --install-layout flag. Some Noetic
# build images put setuptools' unpatched distutils ahead of the system copy.
try:
    import _distutils_hack
except ImportError:
    pass
else:
    _distutils_hack.remove_shim()

from distutils.core import setup

from catkin_pkg.python_setup import generate_distutils_setup

setup(**generate_distutils_setup(packages=['xgc_camera_ros1'], package_dir={'': 'src'}))
