from vision import *

def zone(c):
    center,corners=zone_shape(c)
    return np.float32((corners+center)@rotation(c['pose'][2])+c['pose'][:2])

def ball_pixels(c,roi):
    mode=c.get('ballMode','Automatic')
    white=roi.min(axis=2)>=95
    if mode=='White only':return white
    h,s,v=cv.split(cv.cvtColor(roi,cv.COLOR_BGR2HSV))
    if mode=='Learned' and c.get('ballSignature'):
        sig=c['ballSignature']
        # Hue is circular in OpenCV. Allow a change in brightness after placement.
        color=np.zeros_like(white)
        for hue in sig['hues']:
            distance=np.abs(h.astype(np.int16)-hue)
            color|=(distance<=13)|(distance>=167)
        return (white if sig['white'] else (white & (s<45) & (v>=155))) | (color & (s>=45) & (v>=sig['minimum']))
    return white | ((s>=65) & (v>=85) & (roi.max(axis=2)-roi.min(axis=2)>=40))

def learn_ball(c,f,point):
    center=floor(dict(c,height=.84),[point],True)[0]
    if cv.pointPolygonTest(zone(c),tuple(map(float,center)),False)<0:
        raise ValueError('Click a ball inside the hitting area.')
    pts=transform(np.linalg.inv(c['H']),center+np.array([[0,0],[.84,0],[0,.84]]))
    radius=np.linalg.norm(pts[1:]-pts[0],axis=1).mean()
    x,y=np.rint(point).astype(int);r=max(2,round(.78*radius))
    if x<r or y<r or x+r>=f.shape[1] or y+r>=f.shape[0]:raise ValueError('Ball is outside the camera view.')
    patch=f[y-r:y+r+1,x-r:x+r+1]
    yy,xx=np.ogrid[-r:r+1,-r:r+1]
    samples=cv.cvtColor(patch,cv.COLOR_BGR2HSV)[xx*xx+yy*yy<=r*r]
    h,s,v=samples.T
    colored=(s>=50)&(v>=50)
    hues=[]
    for hue in np.argsort(np.bincount(h[colored]//10,minlength=18))[::-1]:
        if np.sum((h//10==hue)&colored)<len(v)*.07:break
        hues.append(int(hue)*10+5)
        if len(hues)==4:break
    sig=dict(white=bool(((s<65)&(v>=95)).mean()>.12),
             hues=hues,minimum=max(45,int(np.percentile(v,35)*.55)))
    cfg=dict(c,ballMode='Learned',ballSignature=sig)
    candidates=white_ball(cfg,f,all_points=True) or []
    if not any(np.linalg.norm(p-center)<.65 for p in candidates):
        raise ValueError('No round ball found there. Center the ball in the area and try again.')
    return sig

def white_ball(c,f,poly=None,all_points=False):
    if poly is None:poly=zone(c)
    uv=transform(np.linalg.inv(c['H']),poly)
    x,y,w,h=cv.boundingRect(uv)
    left=max(x-18,0);top=max(y-18,0)
    roi=f[top:max(0,y+h+18),left:max(0,x+w+18)]
    if not roi.size:return None
    # Reject thin projected strokes and hollow rings. Look for a filled white disk.
    raw=ball_pixels(c,roi).astype(np.uint8)*255
    kernel=cv.getStructuringElement(cv.MORPH_ELLIPSE,(5,5))
    # Bridge small dark markings before removing narrow projected lines.
    mask=cv.morphologyEx(raw,cv.MORPH_CLOSE,kernel)
    mask=cv.morphologyEx(mask,cv.MORPH_OPEN,kernel)
    found=[]
    for q in cv.findContours(mask,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
        area=cv.contourArea(q)
        if area<22 or 4*math.pi*area<.67*cv.arcLength(q,True)**2:continue
        (u,v),r=cv.minEnclosingCircle(q)
        if area<.65*math.pi*r*r:continue
        i,j=round(u),round(v);half=max(1,int(r*.45))
        if i<half or j<half or mask[j-half:j+half,i-half:i+half].mean()<215:continue
        if raw[j-half:j+half,i-half:i+half].mean()<110:continue
        X,Y=u+left,v+top
        a,b,d,e,center=floor(dict(c,height=.84),[[X-r,Y],[X+r,Y],[X,Y-r],[X,Y+r],[X,Y]],True)
        if not all(1.2<diam<2.05 for diam in (np.linalg.norm(a-b),np.linalg.norm(d-e))):continue
        if cv.pointPolygonTest(poly,tuple(map(float,center)),False)>=0:found.append(center)
    if all_points:return found
    return found[0] if len(found)==1 else None

class PositionMap:
    """Map raw Element coordinates into the monitor frame, never projector pixels."""
    def __init__(self):
        self.last=None
        self.note='Camera only'
    def key(self,c):
        return zone_key(monitor_side(c),c.get('clubData'))
    def learn(self,c,point,ball):
        if not point or point[0]==self.last or c.get('clubData') is None:return False
        self.last=point[0]
        local=(np.asarray(ball)-c['pose'][:2])@rotation(-c['pose'][2])
        rows=c.setdefault('elementPositions',{}).setdefault(self.key(c),[])
        if any(np.linalg.norm(local-r[2:])<.55 for r in rows):return False
        rows.append([*point[1:],*local.tolist()])
        del rows[:-40]
        return True
    def estimate(self,c,point):
        if not point or c.get('clubData') is None:return None
        rows=np.asarray(c.get('elementPositions',{}).get(self.key(c),[]),float)
        self.note=f'{len(rows)} paired positions'
        if len(rows)<6:return None
        # Element x is an image coordinate. Compare depth-scaled x with the
        # original affine model using predictions of omitted camera observations.
        y=rows[:,2:]
        best=None
        for perspective in (False,True):
            raw=rows[:,:2].copy()
            query=np.asarray(point[1:],float).copy()
            if perspective:
                raw[:,0]=(raw[:,0]-320)*raw[:,1]
                query[0]=(query[0]-320)*query[1]
            spread=np.ptp(raw,axis=0)
            if min(spread)<.001:continue
            X=np.column_stack(((raw-raw.mean(0))/spread,np.ones(len(rows))))
            if np.linalg.cond(X)>12:continue
            fit=np.linalg.pinv(X)
            leverage=1-np.diag(X@fit)
            if min(leverage)<1e-5:continue
            worst=max(np.linalg.norm(X@fit@y-y,axis=1)/leverage)
            if worst>.65 or (best is not None and worst>=best[0]):continue
            best=worst,perspective,X,(query-raw.mean(0))/spread,fit@y
        if best is None:return None
        worst,perspective,X,q,model=best
        self.note=('Depth adjusted' if perspective else 'Linear')+f' / max check {worst:.2f} in'
        if cv.pointPolygonTest(cv.convexHull(np.float32(X[:,:2])),tuple(map(float,q)),False)<0:return None
        return (np.r_[q,1.]@model)@rotation(c['pose'][2])+c['pose'][:2]
    def choose(self,c,point,found):
        expected=self.estimate(c,point)
        if expected is None:return None
        dist=np.linalg.norm(np.asarray(found)-expected,axis=1)
        if np.min(dist)>.6 or np.sum(dist<1.2)!=1:return None
        self.note='Element + camera'
        return found[np.argmin(dist)]

class Steady:
    def __init__(self):
        self.previous=None;self.until=0;self.samples=[];self.ball=None
        self.ring=None
        self.last_putt=None
        self.next=0;self.stamp=0
    def monitor_changed(self,c):
        self.samples=[]
        if self.ball is not None and cv.pointPolygonTest(zone(c),tuple(self.ball),False)<0:
            self.ball=None;self.ring=None
    def occupied(self,c,f):
        origin=np.array([c['footX'],c['footY']])
        top=origin+(np.array(self.ball)-origin)/(1-.84/c['ceiling'])
        x,y=np.rint(transform(np.linalg.inv(c['H']),[top])[0]).astype(int)
        # Test the core only, excluding the projected ring and thin guide lines.
        patch=f[max(0,y-3):y+4,max(0,x-3):x+4]
        return patch.size>0 and ball_pixels(c,patch).mean()>.55
    def update(self,c,f,t,allow=True,positions=None,point=None):
        quick=c.get('quickBall',False)
        # Watch only the playing area and monitor, ignoring activity elsewhere.
        region=np.vstack([zone(c),np.array(c['pose'][:2])+[[-6,-6],[6,6]]])
        x,y,w,h=cv.boundingRect(transform(np.linalg.inv(c['H']),region))
        roi=f[max(0,y-20):max(0,y+h+20),max(0,x-20):max(0,x+w+20)]
        if not roi.size:return False
        small=cv.resize(cv.cvtColor(roi,cv.COLOR_BGR2GRAY),(100,80),interpolation=cv.INTER_AREA)
        if self.previous is not None and (cv.absdiff(small,self.previous)>18).mean()>.035:
            self.until=t+.8
        self.previous=small
        # Keep the broad motion hold for monitor tracking. For the ball,
        # check stability locally while waiting for launch monitor approval.
        if not c.get('followBall') or (not quick and (t<self.until or not allow)):
            self.samples=[];return False
        if quick:
            if t-getattr(self,'last_sample',t)>.35:self.samples=[]
            self.last_sample=t
        self.single=False
        if positions and point and allow:
            found=white_ball(c,f,all_points=True) or []
            self.single=len(found)==1
            p=found[0] if self.single else positions.choose(c,point,found) if found else None
        else:p=white_ball(c,f)
        if p is None:self.samples=[];return False
        near=self.ball is not None and np.linalg.norm(p-self.ball)<c.get('ballShift',1.)
        if self.ball is not None and ((near and self.ring is not None) or (not near and self.occupied(c,f))):
            self.samples=[];return False
        if quick:
            if self.samples and np.linalg.norm(p-self.samples[0])>.13:self.samples=[]
            if not self.samples:self.sample_start=t
            self.samples=(self.samples+[p])[-3:]
            if not allow or len(self.samples)<3 or t-self.sample_start<.15:return False
            if np.linalg.norm(np.ptp(self.samples,axis=0))>.16:return False
            self.ball=self.ring=np.median(self.samples,axis=0).tolist()
            self.samples=[]
            return True
        if self.samples and np.linalg.norm(p-self.samples[0])>.2:self.samples=[]
        required=6 if self.ball is None or near else 10
        self.samples.append(p);self.samples=self.samples[-required:]
        if len(self.samples)<required:return False
        center=np.median(self.samples,axis=0)
        if max(np.linalg.norm(p-center) for p in self.samples)>.2:return False
        self.samples=[]
        self.ring=center.tolist()
        if not near:self.ball=self.ring
        return True
