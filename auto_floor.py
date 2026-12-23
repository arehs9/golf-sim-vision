"""Floor projection registration using the floor projector and overhead camera."""
import cv2 as cv
import numpy as np
from vision import mapping, transform, detect, wrap
from steady import Steady

ANCHORS = np.float32([[320,300],[1120,300],[720,540],[320,780],[1120,780]])


def pattern():
    image = np.zeros((1080,1920,3),np.uint8)
    for y in range(60,1080,80):
        for x in range(80,1920,80):
            cv.circle(image,(x,y),14,(255,255,255),-1)
    for xy in ANCHORS:
        cv.circle(image,tuple(map(int,xy)),28,(255,255,255),-1)
    return image


def require(test, message):
    if not test:
        raise ValueError(message)


def register(c, difference):
    """Known room layout first, then any camera distance, position or quarter turn."""
    try:return register_grid(c,difference)
    except ValueError as first:
        try:return register_grid(c,difference,True)
        except ValueError:raise first

def orient(big,dots):
    """Match five anchors when the projector may be turned. The grid extends further on one side."""
    middle=big[np.argmin(np.linalg.norm(big-big.mean(0),axis=1))]
    ring=np.array([p for p in big if not np.array_equal(p,middle)])
    ring=ring[np.argsort(np.arctan2(*(ring-middle).T[::-1]))]
    best=None
    for turn in range(4):
        r=np.roll(ring,-turn,axis=0);order=np.float32([r[0],r[1],middle,r[3],r[2]])
        guess=mapping(order,ANCHORS)
        if np.max(np.linalg.norm(transform(guess,order)-ANCHORS,axis=1))>=18:continue
        q=transform(guess,dots);grid=np.round((q-[80,60])/80)*80+[80,60]
        inside=(grid[:,0]>=80)&(grid[:,1]>=60)&(grid[:,1]<=1020)&(grid[:,0]<1920)
        fit=int(np.count_nonzero(inside&(np.linalg.norm(grid-q,axis=1)<22)))
        if best is None or fit>best[0]:best=(fit,order)
    require(best is not None,'Grid anchors distorted.')
    return best[1]

def register_grid(c, difference, any_size=False):
    """Identify the five large anchors, then verify the rest of the grid locally."""
    f=cv.cvtColor(difference,cv.COLOR_BGR2GRAY)
    # This system's measured floor boundary, plus a margin for projector drift.
    corners=np.array(c['floorPoints'])
    x0,y0=np.maximum(0,np.floor(corners.min(0)-[145,130]).astype(int))
    x1,y1=np.ceil(corners.max(0)+[160,130]).astype(int)
    if any_size:x0,y0,x1,y1=0,0,f.shape[1],f.shape[0]
    crop=f[y0:y1,x0:x1]
    last='No grid on the floor. Check the floor projector.'
    for level in (14,19,11,25,32,40):
        try:
            _,_,s,x=cv.connectedComponentsWithStats(np.uint8(crop>level))
            x=x+[x0,y0]
            usual=(s[:,4]>18)&(s[:,4]<430)&(s[:,2]<24)&(s[:,3]<24)
            large=(s[:,4]>125)&(s[:,4]<430)&(s[:,2]<26)&(s[:,3]<26)
            if any_size:
                area=s[:,4];spots=(area>6)&(area<4000)&(s[:,2]<2.2*s[:,3])&(s[:,3]<2.2*s[:,2])
                require(np.count_nonzero(spots)>150,'Too few grid points. Clear the floor.')
                typical=np.median(area[spots]);usual=spots&(area>.3*typical)&(area<9*typical);large=usual&(area>2.3*typical)
            big=x[large]
            require(len(big)==5,'Clear the calibration grid and check projector brightness.')
            big=big[big[:,1].argsort()]
            if any_size:big=orient(big,x[usual])
            else:
                for idx in (0,3):
                    pair=big[idx:idx+2]
                    big[idx:idx+2]=pair[pair[:,0].argsort()]
            guess=mapping(big,ANCHORS)
            require(np.max(np.linalg.norm(transform(guess,big)-ANCHORS,axis=1))<18,'Grid anchors distorted.')
            a=x[usual]
            pred=transform(guess,a)
            b=np.round((pred-[80,60])/80)*80+[80,60]
            ok=(np.linalg.norm(b-pred,axis=1)<30)&(b[:,0]>=80)&(b[:,1]>=60)&(b[:,1]<=1020)&(b[:,0]<1920)
            a,b=a[ok],b[ok]
            require(len(a)>170,'Too few grid points. Clear the floor.')
            good=[]
            for i,pt in enumerate(a):
                idx=np.linalg.norm(a-pt,axis=1).argsort()[1:12]
                y=np.linalg.lstsq(np.c_[a[idx]-pt,np.ones(len(idx))],b[idx],rcond=None)[0][-1]
                if np.linalg.norm(y-b[i])<6:good.append(i)
            a,b=a[good],b[good]
            require(len(a)>170 and len(np.unique(b,axis=0))==len(b),'Unclear or repeated grid dots.')
            for xx in (False,True):
                for yy in (False,True):
                    require(np.count_nonzero(((b[:,0]<720)==xx)&((b[:,1]<540)==yy))>=24,
                            'Part of the grid is blocked.')
            P=mapping(transform(c['H'],a),b)
            err=np.linalg.norm(transform(P,transform(c['H'],a))-b,axis=1)
            require(np.percentile(err,90)<25,'Projector mapping is inconsistent.')
            return a,b,P
        except ValueError as e:
            last=str(e)
    raise ValueError(last)


def project(a,b,points):
    out=[]
    for point in points:
        delta=a-point
        w=np.exp(-np.sum(delta**2,axis=1)/58**2)
        require(np.count_nonzero(w>.12)>=4,'Part of the strip is outside the grid.')
        out.append(np.linalg.lstsq(np.c_[delta,np.ones(len(a))]*w[:,None],b*w[:,None],rcond=None)[0][-1])
    return np.array(out)


def strip(c, lit, grid):
    """Measure all four actual boundaries. Never use the previous fit as the next seed."""
    a,b,P=grid
    gray=cv.GaussianBlur(cv.cvtColor(lit,cv.COLOR_BGR2GRAY),(3,3),0).astype(np.float32)
    fit=c.get('stripFit')
    seed=c.get('stripSeed') or (fit['camera'][::44] if fit else c['floorPoints'])
    corners=np.array(seed,dtype=float)
    require(corners.shape==(4,2),'Missing strip reference corners.')
    lines=[]
    for p,q in zip(corners,np.roll(corners,-1,axis=0)):
        v=q-p
        normal=np.array([-v[1],v[0]])/np.linalg.norm(v)
        mids=np.linspace(p,q,45)[1:-1]
        samples=np.float32(mids[:,None,:]+np.arange(-23,24)[None,:,None]*normal)
        levels=cv.remap(gray,samples,None,cv.INTER_LINEAR)
        gradient=levels[:,:-4]-levels[:,4:]
        edges=gradient.argmax(1)-21
        valid=(gradient.max(1)>19)&(abs(edges)<21)
        require(valid.sum()>=32,'Cannot see all four strip edges. Clear the strip.')
        sm=np.array([np.median(edges[valid & (abs(np.arange(len(edges))-i)<=3)])
                     if np.any(valid & (abs(np.arange(len(edges))-i)<=3)) else np.nan
                     for i in range(len(edges))])
        require(np.isfinite(sm).all() and np.percentile(abs(sm[valid]-edges[valid]),90)<4,
                'Hitting strip edges are obstructed.')
        lines.append(mids+sm[:,None]*normal)
    points=[]
    for i,line in enumerate(lines):
        # Extrapolate from the last few samples on each side to get the corner.
        u=lines[i-1][-1];v=line[0]
        d=u-lines[i-1][-6];e=v-line[5]
        corner=u+d*np.linalg.solve(np.column_stack([d,-e]),v-u)[0]
        require(np.linalg.norm(corner-corners[i])<27,'Strip has moved too far. Check floor calibration.')
        points.extend([corner,*line])
    points=np.array(points)
    updated=project(a,b,points)
    # A first measurement has no earlier one to compare with. Use the grid's own overall map.
    old=np.array(fit['projector']) if fit else transform(P,transform(c['H'],points))
    require(updated.shape==old.shape and np.max(np.abs(updated-old))<110,
            'Large projection change. Check projector position before recalibrating.')
    require(np.all(updated>0) and np.all(updated<[1920,1080]),'Strip outside projection.')
    return dict(P=P,stripSeed=seed,stripFit=dict(camera=points.tolist(),projector=updated.tolist(),
                H=c['H'],P=P,shape=c['shape']),edgeFit=dict(camera=a.tolist(),projector=b.tolist()))

class Calibration:
    """One pass driven by fresh camera timestamps on the Vision GUI timer."""
    def __init__(self, now, map_only=False):
        # Setup maps the projector before the monitor and ball are known.
        self.map_only=map_only
        self.phase='Waiting for camera and floor projector'
        self.deadline=now+55
        self.step='wait'
        self.due=now
        self.stamp=None
        self.matches=[]
        self.steady=Steady()
        self.updates=None
        self.note=''
        self.black=np.zeros((1080,1920,3),np.uint8)
        self.attempt=0

    def show(self, w, image, step, phase, delay):
        w.show_test_frame(image)
        self.step=step
        self.phase=phase.split('  ',1)[-1] if self.map_only else phase
        self.due=w.floor_time()+delay

    def advance(self,w,t):
        require(t<self.deadline,'Calibration timed out. Check camera, projector and floor visibility.')
        if not w.cam.running or w.cam.frame is None or t-w.cam.t>1 or not w.projector.isVisible():
            require(self.step=='wait','Camera or floor projector disconnected.')
            return False
        require(list(w.cam.frame.shape[1::-1])==w.c.get('shape'),'Camera resolution changed.')
        if t<self.due or w.cam.t==self.stamp:return False
        self.stamp=w.cam.t
        if self.step=='wait':
            self.show(w,self.black,'base','1/4  Preparing floor projector',1.4)
        elif self.step=='base':
            self.base=w.live().copy()
            self.show(w,pattern(),'grid','1/4  Measuring projector grid',1.25)
        elif self.step=='grid':
            try:
                self.grid=register(w.c,cv.subtract(w.live(),self.base))
            except ValueError:
                self.attempt+=1
                if self.attempt>=4:raise
                self.show(w,self.black,'base','1/4  Waiting for a clear grid',2.5)
                return False
            self.show(w,self.black+165,'strip','2/4  Finding hitting strip',1.25)
        elif self.step=='strip':
            try:self.updates=strip(w.c,w.live(),self.grid)
            except ValueError as e:
                # Some mats have no clear edge. The grid alone still places the graphics.
                if w.c.get('stripFit'):raise
                self.updates=dict(P=self.grid[2]);self.note='Mat edges not measured: '+str(e)
            if self.map_only:return True
            self.show(w,self.black,'monitor','3/4  Finding launch monitor',1.25)
            self.limit=self.due+9
        elif self.step=='monitor':
            require(t<self.limit,'Could not confirm the launch monitor. Clear the camera view.')
            cfg,frame=w.monitor_frame() if hasattr(w,'monitor_frame') else (w.c,w.live())
            p,score=detect(cfg,frame)
            self.due=t+.18
            if p is None or score<max(.85,w.c['confidence']):
                self.matches.clear()
                return False
            if self.matches:
                anchor=self.matches[0][0]
                if np.linalg.norm(np.subtract(p[:2],anchor[:2]))>.3 or abs(wrap(p[2]-anchor[2]))>2.1:
                    self.matches.clear()
            self.matches.append((p,score))
            if len(self.matches)>=4:
                coords=np.array([i[0] for i in self.matches])
                coords[:,2]=[coords[0,2]+wrap(a-coords[0,2]) for a in coords[:,2]]
                self.updates['pose']=np.median(coords,axis=0).tolist()
                self.step='ball'
                self.phase='4/4  Finding stationary ball'
                self.limit=t+3.5
        elif self.step=='ball':
            cfg=dict(w.c,**self.updates)
            allow=not cfg.get('sgtGate') or w.sgtState=='Detected'
            self.due=t+.18
            if not cfg.get('followBall'):
                self.note='Ball follow is disabled'
            elif not self.steady.update(cfg,w.live(),t,allow):
                if t<self.limit:return False
                self.note='Waiting for SGT detection' if not allow else 'Waiting for a stationary ball'
            return True
        return False
