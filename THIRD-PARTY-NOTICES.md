# Third-party software

The Windows download includes these projects. Each belongs to its authors and keeps its own license.

| Project | License | Source |
| --- | --- | --- |
| Python | PSF License | https://www.python.org |
| Qt 6, PySide6 and Shiboken6 | LGPL-3.0 | https://code.qt.io |
| OpenCV and opencv-python | Apache-2.0, with bundled components listed in its LICENSE-3RD-PARTY | https://github.com/opencv/opencv-python |
| FFmpeg libraries inside OpenCV | LGPL-2.1 | https://ffmpeg.org |
| NumPy | BSD-3-Clause and others | https://numpy.org |
| cv2_enumerate_cameras | MIT | https://github.com/lukehugh/cv2_enumerate_cameras |
| comtypes | MIT | https://github.com/enthought/comtypes |
| websockets | BSD-3-Clause | https://github.com/python-websockets/websockets |
| psutil | BSD-3-Clause | https://github.com/giampaolo/psutil |
| nvidia-ml-py | BSD | https://pypi.org/project/nvidia-ml-py |
| sounddevice and PortAudio | MIT | https://github.com/spatialaudio/python-sounddevice |
| CFFI and pycparser | MIT-0 and BSD-3-Clause | https://cffi.readthedocs.io |
| PyInstaller bootloader | GPL-2.0 with an exception that allows any use of built apps | https://pyinstaller.org |

Qt is used under the LGPL. Its libraries are separate files in `_internal`, so you can replace them with your own build. `build.py` rebuilds the whole app from source.

The source version can also install `imageio-ffmpeg`, which downloads its own FFmpeg program under the GPL. The Windows download does not include it.

Works with Pureplay. Golf Sim Vision is an independent project and is not made, approved or endorsed by Pureplay, SGT, Spectrum or any launch monitor maker.
