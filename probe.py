import subprocess,re
# The packaged app leaves ffmpeg out. Offer the usual camera modes instead.
try:import imageio_ffmpeg as ff
except ImportError:ff=None
COMMON=['1280x720 fps=60','1280x720 fps=30','1920x1080 fps=30','640x480 fps=30']
def run(*args):
    if ff is None:return ''
    return subprocess.run([ff.get_ffmpeg_exe(),'-hide_banner',*args],capture_output=True,creationflags=0x08000000).stderr.decode(errors='replace')
def devices():
    return re.findall(r'"(.+?)" \(video\)',run('-list_devices','true','-f','dshow','-i','dummy'))
def modes(name):
    if ff is None:return COMMON
    return list(dict.fromkeys(re.findall(r'vcodec=mjpeg.*?max s=(\d+x\d+ fps=[\d.]+)',run('-list_options','true','-f','dshow','-i','video='+name))))
if __name__=='__main__':
    print(devices())
    for d in devices():print(d,modes(d))
    print(run('-f','lavfi','-i','color=size=320x240','-frames:v','1','-c:v','h264_nvenc','-f','null','-')[-400:])
