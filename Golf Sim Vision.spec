# -*- mode: python ; coding: utf-8 -*-
# Built by build.py. One folder starts faster than a single packed file.
import sys
sys.path.insert(0, SPECPATH)
from version import NAME, VERSION
from PyInstaller.utils.hooks import collect_all
from PyInstaller.utils.win32.versioninfo import (VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable,
                                                 StringStruct, VarFileInfo, VarStruct)

datas, binaries, hiddenimports = collect_all('cv2_enumerate_cameras')
datas += [('assets/icon.ico', 'assets'), ('assets/icon.png', 'assets')]
number = tuple(int(n) for n in VERSION.split('.')) + (0,)
info = VSVersionInfo(ffi=FixedFileInfo(filevers=number, prodvers=number), kids=[
    StringFileInfo([StringTable('040904B0', [
        StringStruct('FileDescription', NAME), StringStruct('FileVersion', VERSION),
        StringStruct('ProductName', NAME), StringStruct('ProductVersion', VERSION),
        StringStruct('OriginalFilename', NAME + '.exe')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])

a = Analysis(
    ['main.py'], pathex=[], binaries=binaries, datas=datas, hiddenimports=hiddenimports,
    # ffmpeg is large and has its own license. Only the source version's video export uses it.
    excludes=['imageio_ffmpeg', 'tkinter', 'unittest', 'PyInstaller', 'setuptools', 'pip'],
    noarchive=False, optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=NAME, icon='assets/icon.ico', version=info,
          debug=False, strip=False, upx=False, console=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=NAME)
