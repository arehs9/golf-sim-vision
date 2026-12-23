import cv2 as cv,numpy as np,time,threading,logging
from collections import deque
from cv2_enumerate_cameras import enumerate_cameras
from pathlib import Path
clock=time.monotonic
def cameras():
    return {d.name:d.index for d in enumerate_cameras(cv.CAP_DSHOW)}
def synthetic(x=420,a=0):
    f=np.full((720,1280,3),(49,86,44),np.uint8)
    cv.rectangle(f,(360,240),(480,480),(23,23,23),-1)
    cv.putText(f,'GSV',(368,300),0,1,(245,245,245),2)
    for p in np.random.default_rng(7).integers([370,320],[470,470],(80,2)):
        cv.circle(f,p,3,(160,160,160),-1)
    m=cv.getRotationMatrix2D((420,360),-a,1);m[0,2]+=x-420
    return cv.warpAffine(f,m,(1280,720),borderMode=cv.BORDER_REPLICATE)
def jpeg(f):
    return cv.imencode('.jpg',f,[1,85])[1].tobytes()
def hd_enabled(c):
    return (c.get('elementHD') and c['source']=='HD USB Camera' and c['mode']=='1280x720 fps=60'
            and not c.get('rotate') and c.get('flip')=='None' and not c.get('lens'))

# Measured on this camera. Resize samples pixel centers at (x+.5)/scale-.5.
HD_TO_GRID=np.array([[2/3,0,.81-1/6],[0,2/3,.20-1/6],[0,0,1]],float)

def hd_grid(frame):
    return cv.warpAffine(frame,HD_TO_GRID[:2],(1280,720),borderMode=cv.BORDER_REPLICATE)

class Camera:
    def __init__(self,c):
        self.hd_pair=None
        self.c=c;self.running=False;self.frame=None;self.status='Stopped'
        self.buffer=deque();self.fps=self.loss=self.size=0;self.prop=False
        self.t=0;self.worker=None
    def start(self):
        if self.worker and self.worker.is_alive():return
        self.running=True
        self.worker=threading.Thread(target=self.loop,daemon=True);self.worker.start()
    def stop(self):
        self.running=False;self.status='Stopped'
    def push(self,t,b):
        self.buffer.append((t,b));self.size+=len(b)
        while t-self.buffer[0][0]>max(8,self.c['pre']+self.c['post']+1) or self.size>512*1024**2:
            self.size-=len(self.buffer.popleft()[1])
    def loop(self):
        c=self.c
        failed_hd=False
        while self.running:
            cap=None;hd=False;self.hd_pair=None;recent=deque(maxlen=5)
            try:
                self.status='Opening';self.buffer.clear();self.size=0;self.frame=None
                src=c['source'];w,h,hz=map(int,c['mode'].replace(' fps=','x').split('x'))
                still=None;live=src not in ('Demo','File')
                if src=='Demo':still=synthetic(c['demoX'],c['demoAngle'])
                elif live:
                    cap=cv.VideoCapture(cameras()[src],cv.CAP_DSHOW)
                    hd=hd_enabled(c) and not failed_hd
                    if hd:
                        # DirectShow resets format on size changes. Select MJPEG last.
                        for k,v in [(3,1920),(4,1080),(5,30),(6,cv.VideoWriter_fourcc(*'MJPG'))]:cap.set(k,v)
                        if int(cap.get(6))!=cv.VideoWriter_fourcc(*'MJPG'):raise IOError('MJPEG unavailable')
                    else:
                        for k,v in [(6,cv.VideoWriter_fourcc(*'MJPG')),(3,w),(4,h),(5,hz)]:cap.set(k,v)
                    hz=cap.get(5) or hz
                else:
                    still=cv.imread(c['file'])
                    if still is None:
                        cap=cv.VideoCapture(c['file']);hz=cap.get(5) or 30
                fmt='simulation' if not live else int(cap.get(6)).to_bytes(4,'little').decode(errors='replace')
                begin=due=clock();n=0;self.fps=0
                while self.running:
                    if live and self.prop: self.prop=False;cap.set(cv.CAP_PROP_SETTINGS,1)
                    if not live:
                        time.sleep(max(0,due-clock()));due=max(due+1/hz,clock())
                    f=still
                    if cap is not None:
                        ok,f=cap.read()
                        if not ok and not live:cap.set(1,0);ok,f=cap.read()
                        if not ok:raise IOError('No frames')
                    t=clock()
                    native=f
                    if hd:
                        if f.shape[:2]!=(1080,1920):raise IOError('HD size unavailable')
                        f=hd_grid(native)
                        if recent and t-recent[-1][0]>.09:recent.clear()
                        recent.append((t,native))
                        self.hd_pair=(f,tuple(image for _,image in recent))
                    if c['rotate']:f=cv.rotate(f,{90:0,180:1,270:2}[c['rotate']])
                    if c['flip']!='None':f=cv.flip(f,{'Horizontal':1,'Vertical':0,'Both':-1}[c['flip']])
                    if getattr(self,'record',True):self.push(t,jpeg(f))
                    self.frame=f;self.t=t;n+=1
                    self.status=f'{src} • {native.shape[1]}×{native.shape[0]} {fmt} @ {hz:.1f}'
                    if t-begin>=2:
                        self.fps=round(n/(t-begin),1);self.loss+=max(0,round(hz*(t-begin))-n)
                        begin=t;n=0
            except Exception as e:
                if hd:failed_hd=True
                self.status=f'Retrying • {e}';logging.exception('Capture');time.sleep(2)
            finally:
                if cap is not None:cap.release()
        self.hd_pair=None;self.status='Stopped';self.frame=None;self.buffer.clear();self.size=0;self.fps=0
