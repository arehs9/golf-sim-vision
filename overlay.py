from vision import *
def styles():
    return {k:dict(visible=k not in ['Grid','Stance','Markers','Distance'],color='#'+col,stroke=3,opacity=.95,width=w,length=h,x=0.,y=0.) for k,col,w,h in [
    ('Monitor','eeeeee',0,0),('Ideal','71eeae',0,0),('Zone','24ff78',12,16),('Ball','ffffff',2,2),('Putting','ffffff',0,48),('Target','419eff',0,70),('Heading','ffe148',0,36),('Advice','ff4646',42,4),('Distance','ffffff',25,3),('Stance','ffffff',22,4),('Grid','aaaaaa',60,60),('Markers','ffffff',4,48)]}
def monitor_trim(c):
    """Interpolate the housing offset separately from ball and target geometry."""
    side=monitor_side(c)
    trim=c.get('edgeTrim',{}).get(side,{})
    model=c.get('monitorFit',{}).get(side)
    if not model or not all(model.get(k)==c.get(k) for k in ('H','shape','source','height','ceiling')):
        return trim
    rows=model['samples']
    x=[r['position'] for r in rows]
    adjusted=trim.copy()
    for key in ('along','away','widthChange','lengthChange','degrees'):
        adjusted[key]=trim.get(key,0)+float(np.interp(c['pose'][0],x,[r[key] for r in rows]))
    return adjusted

def geometry(c):
    if c.get('outline',False):
        yield 'Mat',np.vstack([rect(c['matWidth'],c['matLength']),[0,0]])
    x,y,a=c['pose'];r=rotation(a);t=target(c);o=np.array([x,y])
    offset,corners=zone_shape(c);z=o+offset@r
    for k,s in c['styles'].items():
        if not s['visible']:continue
        if k=='Straight':
            if c.get('pairedStraight') and c.get('aimSet'):
                # Fixed target-parallel rails. Only the gap follows the monitor.
                axis=-rotation(t)[1]
                normal=rotation(t)[0]
                mid=np.array([c['matWidth'],c['matLength']])/2
                offset=mid[np.argmax(abs(normal))]+4.
                gap=max(5.,c['length']/2+1.5)
                # Straight length is the total lit length per side, excluding the gap.
                reach=max(0.,float(s['length']))/2
                if not reach:continue
                for side in (-1,1):
                    base=mid+side*offset*normal
                    pivot=base+(axis@(o-base))*axis
                    for end in (-1,1):
                        yield k,pivot+end*np.array([[gap],[gap+reach]])*axis
                continue
            if not c.get('aimSet') or abs(wrap(t-screen_angle(c)))<=c['tolerance']:continue
            heading=c['styles']['Heading']
            pivot=o+[heading['x'],heading['y']]@rotation(screen_angle(c))
            for start in np.arange(0,s['length'],2.5):
                yield k,pivot+np.array([[0,-start],[0,-min(start+1.5,s['length'])]])@rotation(t)
            continue
        w,h=s['width'],s['length'];center=z;ang=a
        if k in ('Putting','Ball','Backstroke') and c.get('activeBall') is not None:
            center=np.array(c['activeBall'])
            if k=='Ball':w=h=2.6
        if k=='Ball' and 'ring' in c:
            if c['ring'] is None:continue
            center=np.array(c['ring'])
        if k in ['Monitor','Ideal']:
            w=w or c['width'];h=h or c['length'];center=o
            if k=='Ideal':center=ideal_center(c);ang=t+(180 if abs(wrap(a-t))>90 else 0)
        if k=='Target':
            mid=np.array([c['matWidth'],c['matLength']])/2
            axis=-rotation(t)[1]
            i=np.argmax(abs(axis))
            reach=mid[i]/abs(axis[i])
            tick=min(2.,reach/2)
            for start in (-reach,reach-tick):
                yield k,mid+np.array([[start],[start+tick]])*axis
            continue
        if k=='Heading':center=o;ang=screen_angle(c)
        if k=='Putting':ang=screen_angle(c)
        if k=='Stance':
            ang=t
            side=-1 if monitor_side(c)=='Righty' else 1
            center=np.array([c['matWidth']/2,c['matLength']/2])
            normal=rotation(t)[0]
            edge=np.abs(normal)@center
            center=center+side*(edge+w)*normal
        if k=='Backstroke':ang=screen_angle(c) if c['putt']=='Monitor' else t
        if k=='Advice':center=o+[-2,c['length']/2+8]@r
        if k=='Distance':center=z+[0,20]@r
        putt_target=t
        if k in ('Putting','Backstroke') and c.get('heldPutt') is not None:
            point,heading,putt_target=c['heldPutt']
            center=np.array(point)
            ang=putt_target if k=='Backstroke' and c['putt']!='Monitor' else heading
        angles=([putt_target,ang] if c['putt']=='Both' else [putt_target] if c['putt']=='Target' else [ang]) if k=='Putting' else [ang]
        for ang in angles:
            R=rotation(ang);p=center+[s['x'],s['y']]@R
            if k in ['Monitor','Ideal']:
                # Local -X faces the mat, -Y points toward the screen.
                front=-w/2
                if k=='Monitor':
                    trim=monitor_trim(c)
                    w=max(.5,w+trim.get('widthChange',0))
                    front=-w/2
                    h=max(.5,h+trim.get('lengthChange',0))
                    sign=1 if monitor_side(c)=='Righty' else -1
                    p=p+np.array([trim.get('away',0),-sign*trim.get('along',0)])@R
                    pivot=np.array([front,0.])
                    adjusted=rotation(ang+trim.get('degrees',0))
                    p=p+pivot@(R-adjusted)
                    R=adjusted
                paths=[[[front,h/2],[front,-h/2],[front+min(w,2),-h/2]]]
                if k=='Monitor' and trim.get('fullOutline'):
                    paths=[[[front,h/2],[front,-h/2],[-front,-h/2],[-front,h/2],[front,h/2]]]
                if s.get('extension',8)>0:
                    paths.append([[front,-h/2],[front-s.get('extension',8),-h/2]])
            elif k=='Stance':paths=[[[0,-h/2],[0,h/2]]]
            elif k=='Backstroke':
                paths=[[[0,i],[0,min(i+1.35,h)]] for i in np.arange(1.5,h,2.4)]
            elif k=='Zone' and c.get('zoneCorners'):
                paths=[np.vstack([corners,corners[0]])];p=z
            elif k=='Ball':
                u=np.linspace(0,2*np.pi,50);paths=[np.c_[np.cos(u)*w,np.sin(u)*h]/2]
            elif k in ['Heading','Putting']:paths=[[[0,0],[w,-h]]]
            elif k in ['Grid','Markers']:
                paths=[[[-w/2,-i],[w/2,-i]] for i in np.arange(0,h+1,12)]
                if k=='Grid':paths+=[[[i,0],[i,-h]] for i in np.arange(-w/2,w/2+1,12)]
            else:paths=[np.vstack([rect(w,h),[0,0]])-[w/2,h/2]]
            for path in paths:yield k,np.array(path)@R+p
def hole_distance(c,pixel):
    ball=floor(dict(c,height=.84),[pixel],True)[0]
    line=next((p for k,p in geometry(c) if k=='Putting'),None)
    if line is None or np.linalg.norm(line[1]-line[0])<.01:
        raise ValueError('Turn on the putting line and set its length first.')
    d=line[1]-line[0]
    distance=float((ball-line[0])@d/np.linalg.norm(d))
    if distance<2.2:raise ValueError('Select a ball ahead of the starting spot.')
    return round(distance,2)

def putt_distances(c):
    if c.get('sgtCal') and c.get('sgtScale'):
        return {n:n*c['sgtScale'] for n in range(3,7)}
    six=c['sixDistance'];three=c.get('threeDistance',six/2)
    return {n:three+(n-3)*(six-three)/3 for n in range(3,7)}

def hole_svg(c,line,M,W,H):
    d=line[1]-line[0]
    if np.linalg.norm(d)<.01:return ''
    d=d/np.linalg.norm(d)
    return ''.join(putt_mark(line[0]+distance*d,d,n,M,W,H)
                   for n,distance in putt_distances(c).items())

def putt_mark(center,d,n,M,W,H):
    x,y=transform(M,[center])[0]
    size=W/52
    if n in (3,4,5):
        normal=np.array([-d[1],d[0]])
        ends=transform(M,[center-normal*1.4,center+normal*1.4])
        if np.any(ends<3) or np.any(ends>[W-3,H-3]):return ''
        (a,b),(e,f)=ends
        return (f'<line x1="{a}" y1="{b}" x2="{e}" y2="{f}" stroke="#ffda62" stroke-width="{W/350}"/>'
                f'<text x="{x}" y="{y+size*1.9}" font-size="{size*.82}" text-anchor="middle" fill="#ffda62">{n}ft</text>')
    u=np.linspace(0,2*np.pi,80)
    ring=transform(M,center+2.125*np.c_[np.cos(u),np.sin(u)])
    if np.any(ring<4) or np.any(ring>[W-4,H-4]):return ''
    points=' '.join(f'{x:.2f},{y:.2f}' for x,y in ring)
    tx=np.clip(x,size*1.5,W-size*1.5)
    below=y+size*3.5<H
    ty=y+size*2.35 if below else y-size*1.65
    note=ty+size*.78 if below else ty-size
    return (f'<polyline points="{points}" fill="none" stroke="#ffda62" stroke-width="{W/350}"/>'
            f'<circle cx="{x}" cy="{y}" r="{W/240}" fill="#ffda62"/>'
            f'<text x="{tx}" y="{ty}" text-anchor="middle" font-size="{size}" font-family="Segoe UI" font-weight="bold" fill="#ffda62">{n}ft</text>'
            f'<text x="{tx}" y="{note}" text-anchor="middle" font-size="{size*.55}" font-family="Segoe UI" fill="#bcbdaf">10 stimp</text>')

def anchor_tick(pts,edge):
    # Shift along the guide until its outer end meets the fitted strip.
    poly=np.asarray(edge,float)
    v=pts[1]-pts[0]
    normal=np.array([-v[1],v[0]])
    height=(poly-pts[0])@normal
    idx=np.flatnonzero((height>0)!=(np.roll(height,-1)>0))
    if not len(idx):return pts
    nxt=(idx+1)%len(poly)
    frac=height[idx]/(height[idx]-height[nxt])
    hits=poly[idx]+frac[:,None]*(poly[nxt]-poly[idx])
    hit=hits[np.linalg.norm(hits-pts.mean(axis=0),axis=1).argmin()]
    outer=0 if (poly.mean(axis=0)-hit)@v>0 else 1
    return pts+(hit-pts[outer])

def edge_projection(c,path):
    # Use nearby measured floor points instead of extrapolating from the mat center.
    fit=c['edgeFit']
    cam=np.asarray(fit['camera']);proj=np.asarray(fit['projector'])
    def local(pt):
        delta=cam-pt
        weights=np.exp(-np.sum(delta**2,axis=1)/80**2)
        A=np.c_[delta,np.ones(len(cam))]
        return np.linalg.lstsq(A*weights[:,None],proj*weights[:,None],rcond=None)[0][2]
    return np.array([local(pt) for pt in transform(np.linalg.inv(c['H']),path)])

def putting_map(c):
    # Use the local dot fit at the confirmed ball for the entire putting guide.
    # A shared translation keeps the long line straight and the holes on it.
    M=c['P']
    ball=c.get('activeBall')
    if ball is None and c.get('heldPutt'):ball=c['heldPutt'][0]
    fit=c.get('stripFit')
    if ball is None or not fit or not c.get('edgeFit') or any(fit.get(k)!=c.get(k) for k in ('H','P','shape')):
        return M
    from auto_floor import project
    edge=c['edgeFit']
    point=transform(np.linalg.inv(c['H']),[ball])
    try:local=project(np.asarray(edge['camera']),np.asarray(edge['projector']),point)[0]
    except (ValueError,np.linalg.LinAlgError):return M
    delta=local-transform(M,[ball])[0]
    if not np.isfinite(delta).all() or np.linalg.norm(delta)>30:return M
    shift=np.eye(3);shift[:2,2]=delta
    return shift@M

def svg(c,mode='',camera=False):
    W,H=c.get('shape',[1280,720]) if camera else (1920,1080)
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">']
    if mode=='Pattern':
        out+=['<rect width="100%" height="100%" fill="white"/>']
        out+=[f'<rect x="{400+i*140}" y="{120+j*140}" width="140" height="140"/>' for i in range(8) for j in range(6) if (i+j)%2==0]
    elif 'H' in c and (camera or 'P' in c):
        M=np.linalg.inv(c['H']) if camera else c['P']
        puttM=M if camera or mode else putting_map(c)
        hole=''
        for k,path in ([('Zone',[[0,0],[12,0],[12,12],[0,12],[0,0]])] if mode=='Verify' else geometry(c)):
            if k=='Putting' and not hole and c.get('sixHole') and c.get('sixDistance'):
                hole=hole_svg(c,path,puttM,W,H)
            if camera and k=='Monitor' and c['ceiling']>c['height']:
                origin=np.array([c['footX'],c['footY']])
                path=origin+(path-origin)/(1-c['height']/c['ceiling'])
            s=dict(color='#52F6FF',stroke=5,opacity=1) if k=='Mat' else c['styles'][k]
            pts=transform(puttM if k in ('Ball','Putting','Backstroke') else M,path);color=s['color']
            fit=c.get('stripFit')
            if k in ('Monitor','Ideal','Straight','Heading','Target') and not camera and c.get('edgeFit') and fit and all(fit[key]==c.get(key) for key in ('H','P','shape')):
                pts=edge_projection(c,path)
            if k=='Target' and fit and all(fit[key]==c.get(key) for key in ('H','P','shape')):
                pts=anchor_tick(pts,fit['camera' if camera else 'projector'])
            if k=='Mat' and fit and all(fit[key]==c.get(key) for key in ('H','P','shape')):
                edge=fit['camera' if camera else 'projector']
                pts=np.float32(edge+edge[:1])
                s['stroke']=3 if camera else 8
            if k in ['Advice','Distance']:
                msg=advice(c) if k=='Advice' else f"{c['zoneX']:g} × {c['zoneY']:g} in"
                if msg=='ALIGNED':
                    if c['hide']:continue
                    color='#32ff88'
                x,y=pts.mean(0);font=np.linalg.norm(pts[2]-pts[1])*.8
                if k=='Advice':
                    x,y=transform(M,[path[:4].mean(0)])[0]
                    font=min(font,W/43)
                    x=np.clip(x,W*.09,W*.91);y=np.clip(y,font*1.2,H-12)
                out.append(f'<text x="{x}" y="{y}" font-size="{font}" text-anchor="middle" fill="{color}" opacity="{s["opacity"]}">{msg}</text>')
            else:
                points=' '.join(f'{x:.2f},{y:.2f}' for x,y in pts)
                out.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="{s["stroke"]}" opacity="{s["opacity"]}"/>')
        out.append(hole)
        if not mode and c.get('redZone') and c.get('zoneCorners'):
            from steady import zone
            points=' '.join(f'{x:.2f},{y:.2f}' for x,y in transform(M,zone(c)))
            opacity='.55' if camera else '1'
            out.insert(1,f'<polygon points="{points}" fill="#ff0000" fill-opacity="{opacity}" stroke="#ff0000" stroke-width="4"/>')
        if not mode and c.get('floorShot'):
            from floor_shots import shot_svg
            shot=c['floorShot']
            shot_map=M if camera else putting_map(dict(c,activeBall=shot.get('origin')))
            out.append(shot_svg(c,shot,shot_map,camera))
        if not mode and not camera and c.get('before'):
            from floor_shots import before_svg
            out.append(before_svg(c))
        if not mode and c.get('shotLabel'):
            out.append(f'<text x="{W/2}" y="{H*.12}" text-anchor="middle" font-size="{W/40}" fill="#ffda62">{c["shotLabel"]}</text>')
    return ''.join(out)+'</svg>'
