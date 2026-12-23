import cv2 as cv,numpy as np,math
def transform(H,p):
    return cv.perspectiveTransform(np.float32(p).reshape(1,-1,2),np.array(H,float))[0]
def mapping(a,b):
    H,_=cv.findHomography(np.float32(a),np.float32(b))
    if H is None or abs(np.linalg.det(H))<1e-10:raise ValueError('Invalid corners')
    return H.tolist()
def rect(w,h):return np.float32([[0,0],[w,0],[w,h],[0,h]])
def rotation(a):
    a=math.radians(a);return np.array([[math.cos(a),math.sin(a)],[-math.sin(a),math.cos(a)]])
def angle(v):return math.degrees(math.atan2(v[0],-v[1]))
def wrap(a):return (a+180)%360-180
def moved(a,b,c):
    return np.linalg.norm(np.subtract(a[:2],b[:2]))>=c['shift'] or abs(wrap(a[2]-b[2]))>=c['turn']
def filtered_pose(old,new,c):
    pos=new[:2] if np.linalg.norm(np.subtract(old[:2],new[:2]))>=c['shift'] else old[:2]
    return [*pos,new[2] if abs(wrap(new[2]-old[2]))>=c['turn'] else old[2]]
def floor(c,p,top=False):
    q=transform(c['H'],p)
    if top:
        origin=np.array([c['footX'],c['footY']])
        q=origin+(q-origin)*(1-c['height']/c['ceiling'])
    return q
def pose(c,p):
    q=floor(c,p,True);center=q.mean(0)
    return [*map(float,center),angle(q[:2].mean(0)-center)]
def correct(c,f):
    if c.get('lens'):return cv.undistort(f,*map(np.array,c['lens']))
    return f
def board(f):
    ok,p=cv.findChessboardCornersSB(f,(7,5))
    if not ok:raise ValueError('7 × 5 inner corners not found')
    return p.reshape(-1,2)
grid=np.float32([[x,y] for y in range(5) for x in range(7)])
pattern=grid*140+[540,260]
def reference(f,p):
    mask=np.zeros(f.shape[:2],np.uint8);cv.fillConvexPoly(mask,np.int32(p),255)
    kp,d=cv.SIFT_create(contrastThreshold=.02).detectAndCompute(f,mask)
    if len(kp)<14:raise ValueError('Too few details. Improve focus or lighting.')
    return dict(points=[k.pt for k in kp],desc=d.tolist(),corners=p)
def element_axis(c,p):
    # The screen-facing end is a short edge. Only the sign is ambiguous.
    candidates=[np.roll(p,i,axis=0) for i in range(4)]
    ends=[q for q in candidates if np.linalg.norm(q[1]-q[0])<np.linalg.norm(q[2]-q[1])]
    if c.get('screenEnd') and not c.get('aimSet'):
        return max(ends,key=lambda q:q[:2,0].mean()*(1 if c['screenEnd']=='right' else -1))
    return min(ends,key=lambda q:abs(wrap(pose(c,q)[2]-target(c))))

def side_at(y,height,split=.5):
    if y>height*(split+.04):return 'Righty'
    if y<height*(split-.04):return 'Lefty'
    return None

def learn_element(c,f,p):
    """Remember how the marked monitor looks. Returns the template and its corners, front left first."""
    p=np.float32(p);H,W=f.shape[:2];center=p.mean(0)
    # The mat's own middle separates the two sides, wherever it sits in the picture.
    split=float(np.mean(c['floorPoints'],axis=0)[1]/H) if c.get('floorPoints') else .5
    side=side_at(center[1],H,split)
    if side is None:raise ValueError('Put the monitor beside the mat, clearly above or below its middle in the picture.')
    # For Lefty the monitor is turned around, so its front points away from the screen.
    if side=='Lefty':p=np.roll(p,2,axis=0)
    w,h=(2*np.ceil(np.ptp(p,axis=0)*.62+3)).astype(int);x,y=np.rint(center-[w/2,h/2]).astype(int)
    if min(w,h)<24:raise ValueError('The monitor looks too small. Move the camera closer or use a higher resolution.')
    if x<0 or y<0 or x+w>W or y+h>H:raise ValueError('The monitor is too close to the edge of the picture.')
    gray=cv.cvtColor(f,cv.COLOR_BGR2GRAY)[y:y+h,x:x+w]
    mask=np.zeros((h,w),np.uint8);cv.fillConvexPoly(mask,np.int32(np.round(p-[x,y])),1)
    inside,around=np.median(gray[mask>0]),np.median(gray[mask==0])
    offsets=p-[x+w/2,y+h/2]
    if side=='Lefty':gray,offsets=cv.flip(gray,-1),-offsets
    seed=dict(learned=True,gray=gray.tolist(),size=[W,H],center=[int(x+w/2),int(y+h/2)],corners=offsets.tolist(),
              split=split,clip=float(max(50,(inside+around)/2+15)),edge=0)
    found,score=element_match(dict(c,elementTemplate=seed),f,side=='Lefty')
    if found is None or score<.85 or np.max(np.linalg.norm(found-p,axis=1))>5:
        raise ValueError('The monitor does not stand out clearly. Improve the lighting, or put it on a plain surface.')
    return seed,p

def monitor_side(c):
    return 'Lefty' if abs(wrap(c['pose'][2]-target(c)))>90 else 'Righty'

def find_element(c,f):
    pts,score=match_sides(c,f)
    if pts is not None and score>=max(.85,c['confidence']):return pts,score
    seed=c.get('elementTemplate')
    if not seed or list(f.shape[1::-1])!=seed['size']:return pts,score
    # A bright projected guide can cross the dark housing. Suppress narrow
    # bright strokes only on a retry, keeping ambiguity and side checks.
    clean=cv.morphologyEx(f,cv.MORPH_OPEN,cv.getStructuringElement(cv.MORPH_ELLIPSE,(11,11)))
    other,quality=match_sides(c,clean)
    if other is not None and (pts is None or quality>score):return other,quality
    return pts,score

def match_sides(c,f):
    normal=element_match(c,f,False)
    if not c.get('aimSet') or not c.get('refs'):return normal
    flipped=element_match(c,f,True)
    # Discard impossible headings before comparing sides. A bad candidate
    # must not prevent the cleaned-frame retry from finding the other side.
    def checked(match):
        pts,s=match
        if pts is None:return match,False
        base=pose(c,pts)
        heading=sticker_angle(c,f,base) if c.get('markerMode') in ('Auto','Four required') else None
        if heading is None and c.get('markerMode')=='Four required':return (None,s),False
        a=base[2] if heading is None else heading
        if abs((a-target(c)+90)%180-90)>15:return (None,s),False
        return match,heading is not None
    normal,n=checked(normal)
    flipped,l=checked(flipped)
    if n!=l and (normal if n else flipped)[1]>=max(.85,c['confidence']):
        return normal if n else flipped
    if normal[0] is not None and flipped[0] is not None and abs(normal[1]-flipped[1])<.08:return None,0.
    return max((normal,flipped),key=lambda v:v[1] if v[0] is not None else -1)

def refine_peak(values):
    # Fit a parabola locally, never extrapolating beyond the adjacent samples.
    if len(values)<3:return 0.
    x=np.arange(len(values),dtype=float)-len(values)//2
    y=np.asarray(values,float)
    linear=x@y/(x@x)
    q=x*x-np.mean(x*x)
    quadratic=q@y/(q@q)
    return float(np.clip(-linear/(2*quadratic),-1,1)) if quadratic < -1e-6 else 0.

def element_match(c,f,reverse,center=None,clean_roi=False):
    seed=c.get('elementTemplate')
    if not seed or list(f.shape[1::-1])!=seed['size']:return None,0.
    left_view=reverse and 'leftGray' in seed
    tmpl=np.uint8(seed['leftGray'] if left_view else seed['gray'])
    h,w=tmpl.shape
    x,y=seed['center']
    middle=seed.get('split',.5);split=round(f.shape[0]*middle)
    left=max(0,x-415);top=0 if reverse else split-h//2
    bottom=split+h//2 if reverse else f.shape[0]
    right=x+295
    if seed.get('learned'):left,right=0,f.shape[1]
    clip=seed.get('clip',50);near_y,near_x=round(h*3/7),round(w*5/11)
    if center is not None:
        cx,cy=map(round,center)
        left=max(left,cx-w//2-36);right=min(right,cx+w//2+36)
        top=max(top,cy-h//2-36);bottom=min(bottom,cy+h//2+36)
        if right-left<w+8 or bottom-top<h+8:return None,0.
    roi=f[top:bottom,left:right]
    if not roi.size:return None,0.
    if clean_roi:roi=cv.morphologyEx(roi,cv.MORPH_OPEN,cv.getStructuringElement(cv.MORPH_ELLIPSE,(11,11)))
    region=cv.cvtColor(roi,cv.COLOR_BGR2GRAY)
    if min(region.shape)<max(w,h):return None,0.
    if reverse and not left_view:tmpl=cv.flip(tmpl,-1)
    # Limit highlights so balls and bright projected guides do not dominate.
    region=cv.GaussianBlur(np.minimum(region,clip).astype(np.uint8),(3,3),0)
    tmpl=cv.GaussianBlur(np.minimum(tmpl,clip).astype(np.uint8),(3,3),0)
    def match(a):
        mat=cv.getRotationMatrix2D((w/2,h/2),-a,1)
        rotated=cv.warpAffine(tmpl,mat,(w,h),borderMode=cv.BORDER_REPLICATE)
        res=cv.matchTemplate(region,rotated,cv.TM_CCOEFF_NORMED)
        _,score,_,xy=cv.minMaxLoc(res)
        return score,a,xy,res
    best=max((match(a) for a in range(-30,31,5)),key=lambda r:r[0])
    fine=[match(best[1]+i) for i in range(-3,4)]
    score,a,(u,v),res=max(fine,key=lambda r:r[0])
    if center is not None and min(u,v,res.shape[1]-1-u,res.shape[0]-1-v)<3:return None,score
    radius=min(2,3-abs(a-best[1]))
    a+=refine_peak([response[v,u] for _,deg,_,response in fine if abs(deg-a)<=radius])
    dx=refine_peak(res[v,u-1:u+2])
    dy=refine_peak(res[v-1:v+2,u])
    res[max(0,v-near_y):v+near_y+1,max(0,u-near_x):u+near_x+1]=0
    if score<max(.78,c['confidence']):return None,score
    if side_at(top+v+h/2,f.shape[0],middle)!=('Lefty' if reverse else 'Righty'):return None,0.
    dims=rect(51,31)-[25.5,15.5] if left_view else rect(62,36)-[31,18]
    turn=a+(12 if left_view else 7)+180*reverse
    if seed.get('learned'):dims,turn=np.asarray(seed['corners']),a+180*reverse
    pts=dims@rotation(turn)+[left+u+dx+w/2,top+v+dy+h/2]
    pts=np.roll(pts,-seed.get('edge',0),axis=0)
    if score-res.max()<.08:
        # A close housing match elsewhere is only disambiguated by the measured
        # sticker layout and the ball-side dot, never by lowering the score gate.
        if not (score>=max(.85,c['confidence']) and c.get('useSideDot') and c.get('dotReference')
                and c.get('markerMode') in ('Auto','Four required')):return None,score
        def confirmed(candidate):
            base=pose(c,candidate)
            side=[]
            found=sticker_points(dict(c,useSideDot=False),f,base,side)
            if not found or side!=[1]:return False
            heading,error=dot_fit(np.asarray(c['dotReference']),found[0])
            return error<=.12 and abs(wrap(heading-found[1]))<=1.5 and abs((heading-target(c)+90)%180-90)<=15
        if not confirmed(pts):return None,score
        for _ in range(6):
            _,runner,_,(i,j)=cv.minMaxLoc(res)
            if score-runner>=.08:break
            if confirmed(pts+[i-u,j-v]):return None,score
            res[max(0,j-near_y):j+near_y+1,max(0,i-near_x):i+near_x+1]=0
        else:return None,score
    return pts,score

def locate_five(c,candidates,base):
    # Use the middle sticker as origin. The housing only supplies an approximate
    # search area. Measure both long edges from the actual sticker positions.
    if not 5<=len(candidates)<=24:return None
    ref=np.asarray(c['dotReference'],float)
    if ref.shape!=(4,2):return None
    q=np.array([v[0] for v in candidates]);areas=np.array([v[1] for v in candidates])
    matches=[]
    for i,mid in enumerate(q):
        for sign in (1,-1):
            anchor=ref[:2].mean(0) if sign==1 else ref[2:].mean(0)
            expected=ref-anchor
            # Try several angles around the saved mat axis, never snap to it.
            for delta in (0,-10,10):
                heading=target(c)+(180 if abs(wrap(base[2]-target(c)))>90 else 0)+delta
                distance=np.linalg.norm((expected@rotation(heading)+mid)[:,None]-q,axis=2)
                indexes=distance.argmin(1)
                if len(set([i,*indexes]))!=5 or distance.min(1).max()>1:continue
                sizes=areas[[i,*indexes]]
                if min(sizes)<.55*max(sizes):continue
                p=q[indexes]
                if np.linalg.norm(p.mean(0)-base[:2])>1.6:continue
                a,b,d,e=p
                axis=angle(a-b+d-e)
                fit,err=dot_fit(ref,p)
                if err>.16 or abs(wrap(fit-axis))>1.5 or abs((fit-target(c)+90)%180-90)>15:continue
                if np.linalg.norm(mid-(p[:2] if sign==1 else p[2:]).mean(0))>.38:continue
                matches.append((p,axis,sign))
                break
    return matches[0] if len(matches)==1 else None

def sticker_points(c,f,base,side_check=None):
    """Refine only heading, preserving the anchor used to learn the ball zone."""
    if '_nativeDots' in c:
        f,H=c['_nativeDots']
        c=dict(c,H=H,_band=150)
    origin=np.array([c['footX'],c['footY']])
    scale=1-c['height']/c['ceiling']
    if scale<=0:return None
    size=np.array([c['width'],c['length']])
    R=rotation(base[2])
    corners=(rect(*size)-size/2)@R+base[:2]
    uv=transform(np.linalg.inv(c['H']),origin+(corners-origin)/scale)
    x,y,w,h=cv.boundingRect(uv)
    five=c.get('useSideDot') and c.get('dotReference') and c.get('aimSet')
    pad=round(max(w,h)*.27) if five else 4
    x0,y0=max(0,x-pad),max(0,y-pad)
    roi=f[y0:y+h+pad,x0:x+w+pad]
    if not roi.size:return None
    gray=cv.cvtColor(roi,cv.COLOR_BGR2GRAY)
    background,bright=np.percentile(gray,[40,97])
    cutoff=min(110,max(38,background+18,background+.57*(bright-background)))
    _,labels,stats,centers=cv.connectedComponentsWithStats(np.uint8(gray>cutoff))
    dots={};middle=[];candidates=[]
    for idx,((xx,yy,ww,hh,area),pt) in enumerate(zip(stats[1:],centers[1:]),1):
        if min(ww,hh)<3 or min(ww,hh)<.65*max(ww,hh) or area<.55*ww*hh:continue
        band=c.get('_band',0)
        if band and xx and yy and xx+ww<gray.shape[1] and yy+hh<gray.shape[0]:
            box=np.s_[yy-1:yy+hh+1,xx-1:xx+ww+1]
            valid=cv.dilate(np.uint8(labels[box]==idx),np.ones((3,3),np.uint8))
            weights=np.clip((gray[box].astype(np.float32)-cutoff)/band+.5,0,1)*valid
            moments=cv.moments(weights)
            if moments['m00']>0:
                refined=np.array([xx-1+moments['m10']/moments['m00'],yy-1+moments['m01']/moments['m00']])
                if np.linalg.norm(refined-pt)<.5:pt=refined
        q=floor(c,[pt+[x0,y0]],True)[0]
        candidates.append((q,area))
    if five:
        found=locate_five(c,candidates,base)
        if found is not None:
            if side_check is not None:side_check.append(found[2])
            return found[:2]
    for q,area in candidates:
        local=(q-base[:2])@R.T/size
        if side_check is not None and abs(local[1])<.16 and .16<=abs(local[0])<=.54:
            middle.append((q,area))
        if np.any(abs(local)<.16) or np.any(abs(local)>.54):continue
        key=tuple(local>0)
        if key in dots:return None
        dots[key]=(q,area)
    if len(dots)!=4:return None
    areas=[v[1] for v in dots.values()]
    if min(areas)<.55*max(areas):return None
    a,b,d,e=[dots[k][0] for k in [(0,0),(0,1),(1,0),(1,1)]]
    u,v=a-b,d-e
    if np.linalg.norm(u-v)>.10*size[1]:return None
    if abs((a-d)@u)>.22*np.linalg.norm(a-d)*np.linalg.norm(u):return None
    heading=angle(u+v)
    if abs(wrap(heading-base[2]))>8:return None
    if side_check is not None and middle:
        # Local negative X points toward the ball on both handedness settings.
        area0=np.median(areas)
        near,far=(a+b)/2,(d+e)/2
        matches=[sign for q,area in middle if .6*area0<=area<=1.5*area0
                 for sign,mid in [(1,near),(-1,far)] if np.linalg.norm(q-mid)<.38]
        if len(matches)==1:side_check.append(matches[0])
    return np.asarray([a,b,d,e]),heading

def sticker_angle(c,f,base):
    match=sticker_points(c,f,base)
    return match[1] if match is not None else None

def dot_fit(reference,points):
    # Best rigid rotation of the centered measured quadrilateral.
    p=points-points.mean(0)
    M=reference.T@p
    heading=math.degrees(math.atan2(M[0,1]-M[1,0],np.trace(M)))
    error=np.linalg.norm(reference@rotation(heading)-p,axis=1)
    return heading,float(max(error))

def dot_reference(observations):
    # Retain measured asymmetry. Define zero by the original average long axis.
    if len(observations)<5 or any(item is None for item in observations):
        raise ValueError('Keep all four stickers visible for five frames.')
    points=np.stack([p for p,h in observations])
    if np.max(np.linalg.norm(points-points[-1],axis=2))>.08:
        raise ValueError('Keep the Element stationary and try again.')
    ref=np.median([(p-p.mean(0))@rotation(-h) for p,h in observations],axis=0)
    ref-=ref.mean(0)
    return ref@rotation(-angle(ref[0]-ref[1]+ref[2]-ref[3]))

def measured_heading(c,f,base):
    if not c.get('useSideDot') and '_nativeDots' not in c and 'dotReference' not in c:return sticker_angle(c,f,base)
    if c.get('useSideDot'):
        side=[]
        current=sticker_points(c,f,base,side)
        c['_sideDot']=side[0] if side else 0
    else:current=sticker_points(c,f,base)
    if current is None:return None
    points,original=current
    ref=np.asarray(c.get('dotReference',[]),float)
    def measure(p,h):
        if ref.shape!=(4,2):return h
        fit,error=dot_fit(ref,p)
        if error>(.16 if c.get("_sideDot")==1 else .12) or abs(wrap(fit-h))>1.5:return None
        return fit
    heading=measure(points,original)
    if heading is None:
        if '_usedDots' in c:c['_dotMismatch']=True
        return original
    if '_usedDots' in c and c.get('_sideDot')==1:c['_dotCenter']=points.mean(0).tolist()
    offsets=[0.]
    if '_nativeDots' in c:
        _,H=c['_nativeDots']
        for frame in reversed(c.get('_previousDots',())):
            sample=sticker_points(dict(c,_nativeDots=(frame,H)),f,base)
            if sample is None:break
            p,h=sample
            if np.max(np.linalg.norm(p-points,axis=1))>.08:break
            h=measure(p,h)
            if h is None or abs(wrap(h-heading))>.22:break
            offsets.append(wrap(h-heading))
    if '_usedDots' in c:
        c['_precision']=(len(offsets),float(np.std(offsets)),ref.shape==(4,2))
    return wrap(heading+np.mean(offsets))

def weak_rotation(c,p,score,marker):
    # With the side sticker configured, require corner evidence before a
    # low-score housing match can rotate an otherwise stationary overlay.
    return (c.get('useSideDot') and c.get('markerMode')=='Auto' and not marker
            and score<.90 and np.linalg.norm(np.subtract(p[:2],c['pose'][:2]))<c['shift']
            and abs(wrap(p[2]-c['pose'][2]))<90)

def track_element(c,f):
    # Keep the full search for setup, recovery, uncertain matches and hand switches.
    if c.get('_nearby') and c.get('useSideDot') and c.get('markerMode') in ('Auto','Four required'):
        origin=np.array([c['footX'],c['footY']])
        scale=1-c['height']/c['ceiling']
        if scale>0:
            mid=origin+(np.asarray(c['pose'][:2])-origin)/scale
            center=transform(np.linalg.inv(c['H']),[mid])[0]
            reverse=monitor_side(c)=='Lefty'
            pts,score=element_match(c,f,reverse,center)
            # If all five dots are still centered on the saved housing, a
            # different local peak must not move the zone by itself.
            if pts is not None and np.linalg.norm(np.subtract(pose(c,pts)[:2],c['pose'][:2]))>=c.get('shift',.7):
                check=dict(c,_usedDots=False,_sideDot=0)
                angle_now=measured_heading(check,f,c['pose'])
                dot_center=check.get('_dotCenter')
                if (angle_now is not None and dot_center is not None and
                        np.linalg.norm(np.subtract(dot_center,c['pose'][:2]))<
                        np.linalg.norm(np.subtract(dot_center,pose(c,pts)[:2])) and
                        np.linalg.norm(np.subtract(pose(c,pts)[:2],c['pose'][:2]))<1.5):
                    if (score>=max(.85,c['confidence']) and abs((angle_now-target(c)+90)%180-90)<=15
                            and np.linalg.norm(np.subtract(dot_center,c['pose'][:2]))<1.0):
                        c.update(_usedDots=True,_sideDot=1,_precision=check.get('_precision'),
                                 _localHit=True,_dotCenter=dot_center)
                        return [*c['pose'][:2],angle_now],score
                    pts=None
            if pts is None or score<max(.85,c['confidence']):
                # Same guide suppression as find_element. Use original frame for dots.
                pts,score=element_match(c,f,reverse,center,clean_roi=True)
            if pts is not None and score>=max(.85,c['confidence']):
                p=pose(c,pts)
                local=dict(c,_usedDots=False,_sideDot=0)
                a=measured_heading(local,f,p)
                if (a is None or local['_sideDot']==0) and abs(wrap(p[2]-c['pose'][2]))<12:
                    # The housing angle can skew the sticker search rectangle.
                    # Recheck at the last orientation, still measuring fresh pixels.
                    local=dict(c,_usedDots=False,_sideDot=0)
                    a=measured_heading(local,f,[*p[:2],c['pose'][2]])
                if (a is not None and local['_sideDot']==1 and not local.get('_dotMismatch')
                        and abs(wrap(a-c['pose'][2]))<8 and abs((a-target(c)+90)%180-90)<=15):
                    c.update(_usedDots=True,_sideDot=1,_precision=local.get('_precision'),_localHit=True)
                    if '_dotCenter' in local:c['_dotCenter']=local['_dotCenter']
                    return [*p[:2],a],score
    return detect(c,f)

def detect(c,f):
    if any(ref.get('element') for ref in c['refs']):
        pts,s=find_element(c,f)
        if pts is None:return None,s
        p=pose(c,pts)
        if c.get('markerMode') in ('Auto','Four required'):
            measurement=c if '_usedDots' in c else dict(c)
            heading=measured_heading(measurement,f,p)
            if measurement.get('_sideDot')==-1:return None,s
            if c['markerMode']=='Four required':
                if heading is None:return None,s
            if heading is not None:
                p[2]=heading
                if '_usedDots' in c:c['_usedDots']=True
        # Apply the same target-axis guard even when Auto falls back to the housing.
        if c.get('aimSet') and abs((p[2]-target(c)+90)%180-90)>15:
            return None,s
        return p,s
    kp,d=cv.SIFT_create(contrastThreshold=.02).detectAndCompute(f,None)
    if len(kp)<10:return None,0
    best=None;score=0
    for ref in c['refs']:
        matches=cv.BFMatcher().knnMatch(np.float32(ref['desc']),d,k=2)
        good=[a for a,b in matches if a.distance<.72*b.distance]
        if len(good)<10:continue
        a=np.float32([ref['points'][m.queryIdx] for m in good])
        b=np.float32([kp[m.trainIdx].pt for m in good])
        M,inliers=cv.estimateAffinePartial2D(a,b,ransacReprojThreshold=2)
        if M is None or inliers.sum()<10 or inliers.mean()<.75:continue
        corners=np.float32(ref['corners'])
        if cv.contourArea(cv.convexHull(a[inliers.ravel()==1]))<.09*cv.contourArea(corners):continue
        p=cv.transform(corners[None],M)[0]
        q=floor(c,p,True);dims=np.linalg.norm(np.diff(q,axis=0),axis=1)
        if max(abs(dims/[c['width'],c['length'],c['width']]-1))>.18:continue
        s=float(inliers.mean()*min(1,inliers.sum()/20))
        if s>=c['confidence'] and s>score:best=pose(c,p);score=s
    return best,score
def target(c):
    a,b=np.array(c['target']);return angle(b-a)

def ball_pixel(c,f):
    mask=cv.inRange(f,(150,150,150),(255,255,255))
    candidates=[]
    for contour in cv.findContours(mask,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
        area=cv.contourArea(contour)
        if area<12 or 4*math.pi*area<.67*cv.arcLength(contour,True)**2:continue
        (x,y),r=cv.minEnclosingCircle(contour)
        q=floor(c,[[x-r,y],[x+r,y],[x,y-r],[x,y+r]])
        if all(1.05<d<2.3 for d in [np.linalg.norm(q[0]-q[1]),np.linalg.norm(q[2]-q[3])]):
            candidates.append([x,y])
    return candidates[0] if len(candidates)==1 else None

def zone_key(side,mode):
    return side+(':on' if mode else ':off')

def zone_source(c):
    side=monitor_side(c)
    other='Lefty' if side=='Righty' else 'Righty'
    mode=c.get('clubData')
    zones=c.get('hittingZones',{})
    for m in ([mode,not mode] if mode is not None else [True,False]):
        for hand in (side,other):
            key=zone_key(hand,m)
            if key in zones:
                desc='saved' if hand==side else 'mirrored'
                if m!=mode:desc+=' fallback '+('on' if m else 'off')
                return zones[key],1 if hand==side else -1,desc
    if side=='Lefty' and c.get('leftZone') and c.get('leftLayout')=='Separate':
        return c['leftZone'],1,'legacy'
    return c,-1 if side=='Lefty' and c.get('leftLayout') in ('Mirror','Separate') else 1,'base'

def zone_shape(c):
    """Shared local coordinates for the visible outline and ball search."""
    src,factor,_=zone_source(c)
    center=np.array([src['zoneX'],factor*src['zoneY']])
    corners=np.array(src.get('zoneCorners') or [[0.,0.]])*[1,factor]
    return center,corners

def learn_zone(c,points,anchor,slot=None):
    save_zone(c,floor(dict(c,height=.84),points,True),anchor,slot)

def save_zone(c,q,anchor,slot=None):
    """Store four floor positions in inches relative to the monitor."""
    q=np.asarray(q)
    if not cv.isContourConvex(np.float32(q)) or cv.contourArea(np.float32(q))<1:
        raise ValueError('Use four different corners in perimeter order. Try again.')
    local=(q-anchor[:2])@rotation(-anchor[2])
    if slot:
        side=monitor_side(dict(c,pose=anchor))
        if slot!=zone_key(side,c.get('clubData')) or c.get('clubData') is None:
            raise ValueError('Side or Club Data changed. Teach the area again.')
        c.setdefault('hittingZones',{})[slot]=dict(zoneX=float(local.mean(0)[0]),zoneY=float(local.mean(0)[1]),
                                                  zoneCorners=(local-local.mean(0)).tolist())
        if c.get('zoneCorners'):return
        c['leftLayout']='Mirror'
    if c.get('leftLayout')=='Separate' and monitor_side(dict(c,pose=anchor))=='Lefty' and c.get('zoneCorners'):
        c['leftZone']=dict(zoneX=float(local.mean(0)[0]),zoneY=float(local.mean(0)[1]),
                           zoneCorners=(local-local.mean(0)).tolist())
        return
    if c.get('leftLayout')=='Mirror' and monitor_side(dict(c,pose=anchor))=='Lefty':
        local[:,1]*=-1
    c['zoneX'],c['zoneY']=local.mean(0).tolist()
    c['zoneCorners']=(local-local.mean(0)).tolist()
def screen_angle(c):
    a=c['pose'][2]
    return wrap(a+180) if abs(wrap(a-target(c)))>90 else a

def ideal_center(c):
    i=np.array(c['ideal'])
    if abs(wrap(c['pose'][2]-target(c)))>90:
        i=i+2*np.array([c['zoneX'],c['zoneY']])@rotation(target(c))
    return i

def advice(c):
    d=wrap(target(c)-screen_angle(c))
    if abs(d)>c['tolerance']:return ('↻ CW ' if d>0 else '↺ CCW ')+f'~{abs(d):.1f}°'
    if not c['styles']['Ideal']['visible']:return 'ALIGNED'
    i,j=ideal_center(c);x,y,_=c['pose']
    dx,dy=np.array([i-x,j-y])@rotation(-target(c))
    if abs(dx)>c['shift']:return ('RIGHT' if dx>0 else 'LEFT')+f' ~{abs(dx):.1f} in'
    if abs(dy)>c['shift']:return ('BACK' if dy>0 else 'FORWARD')+f' ~{abs(dy):.1f} in'
    return 'ALIGNED'
