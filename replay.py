import subprocess,threading,datetime
from capture import *
try:import imageio_ffmpeg
except ImportError:imageio_ffmpeg=None
def segment(buf,t,c):
    return [(x,b) for x,b in buf if t-c['pre']<=x<=t+c['post']]
def export(clip,c):
    if imageio_ffmpeg is None:raise IOError('Saving video needs the source version of Vision')
    folder=Path(c['folder']);folder.mkdir(exist_ok=True,parents=True)
    out=folder/datetime.datetime.now().strftime('GSV_%Y%m%d_%H%M%S_%f.mp4')
    rate=(len(clip)-1)/max(.001,clip[-1][0]-clip[0][0])
    for codec in ['h264_nvenc','libx264']:
        p=subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(),'-y','-loglevel','error','-f','mjpeg','-r',str(rate),'-i','pipe:0','-pix_fmt','yuv420p','-c:v',codec,str(out)],stdin=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=0x08000000)
        try:
            for _,b in clip:p.stdin.write(b)
        except BrokenPipeError:pass
        _,err=p.communicate()
        if not p.returncode:
            if c['retain']:
                for file in sorted(folder.glob('GSV_????????_??????_??????.mp4'))[:-c['retain']]:file.unlink()
            return str(out)
        logging.warning(err)
    raise IOError('Encoder failed')
def decode(b):return cv.imdecode(np.frombuffer(b,np.uint8),1)
