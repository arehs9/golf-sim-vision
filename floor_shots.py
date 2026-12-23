"""Post-shot visuals for the direct floor projector."""
import math
import numpy as np
from html import escape
from vision import rotation,transform,target,monitor_side

OPTIONS={'floorLaunch':'Red launch line (HLA from straight)',
         'floorPath':'Blue club path (when measured)',
         'floorStats':'Shot statistics dashboard',
         'floorImpact':'Impact location (heel / toe)',
         'negativeHeel':'Negative impact means heel'}

# Values that can arrive after impact.
LATE=('clubPath','clubImpact','clubFace','clubAoA','clubSpeed','carry','carryEstimated','yards',
      'height','offline','left','putt','outcome','penalty','result')
READ=4. # Seconds the launch numbers stay before the result replaces them.
CLUB=LATE[:5]

class FloorShot:
    def __init__(self):
        self.reset()
    def reset(self):
        self.origin=None;self.seen_at=-100.;self.shot=None
        self.until=self.begun=0
        self.token=object()
    def capture(self,c,ball,t):
        if ball is None:return
        if self.shot:self.reset()
        self.origin=list(ball);self.seen_at=t
    def begin(self,c,data,t):
        origin=self.origin if t-self.seen_at<5 else None
        self.reset()
        self.shot=dict(data,origin=origin,straight=target(c),side=monitor_side(c),
                       pose=list(c['pose']),layout=panel_layout(c))
        self.until=t+8;self.begun=t
    def update(self,c,data,t):
        shot=self.shot
        if not shot:return
        if shot.get('shotID') and data.get('shotID')==shot['shotID']:
            if "clubValid" in data:shot["clubValid"]=data["clubValid"]
            if data.get('result') and not shot.get('result'):
                # Known only once the ball stops. Bring the panel back for it.
                self.until=max(self.begun+READ,t)+8
            for key in LATE:
                if key in CLUB and data.get('clubValid') is False:shot.pop(key,None)
                elif key in data:shot[key]=data[key]
        old=shot['pose']
        if (monitor_side(c)!=shot['side'] or np.linalg.norm(np.subtract(old[:2],c['pose'][:2]))>.6
                or abs((old[2]-c['pose'][2]+180)%360-180)>.4):
            self.reset();return
    def finished(self,t):
        return bool(self.shot and self.shot.get('result') and t>=self.begun+READ)
    def view(self,c,t):
        if not self.shot:return None
        return dict(self.shot,showResult=self.finished(t),showImpact=bool(c.get("floorImpact") and t<self.until),showStats=bool(c.get('floorStats') and t<self.until))
def shot_paths(c,shot):
    if shot.get('origin') is None:return
    origin=np.asarray(shot['origin'],float)
    for name,flag,key,length in [('path','floorPath','clubPath',24.),('launch','floorLaunch','hla',48.)]:
        value=shot.get(key)
        if c.get(flag) and isinstance(value,(float,int)) and math.isfinite(value) and abs(value)<=90:
            axis=np.array([0.,-1.])@rotation(shot['straight']+value)
            start=origin if name=='launch' else origin-axis*9
            yield name,np.array([start,origin+axis*length])

def panel_layout(c):
    # Freeze placement at impact, using the same local calibration as the housing.
    x,y,a=c['pose']
    back=x>c['matWidth']/2
    if c.get('P') is not None:
        corners=np.array([[i*(c['width']/2+2),j*(c['length']/2+2)]
                          for i in (-1,1) for j in (-1,1)])@rotation(a)+[x,y]
        fit=c.get('stripFit')
        if fit and c.get('edgeFit') and all(fit.get(k)==c.get(k) for k in ('H','P','shape')):
            from overlay import edge_projection
            pts=edge_projection(c,corners)
        else:
            pts=transform(c['P'],corners)
        room=pts[:,0].min()-50 if back else 1870-pts[:,0].max()
        return back,float(np.clip(room/950,.1,1))
    return back,1.

def panel(shot,impact=False):
    back,scale=shot.get('layout',(False,1.))
    offset=(490 if impact else 0)*scale
    x=50+offset if back else 1870-offset-460*scale
    y=1032-288*scale if shot['side']=='Righty' else 48
    return round(x),round(y),scale

def impact_svg(c,shot):
    value=shot.get('clubImpact')
    if (shot.get('clubValid') is False or type(value) not in (int,float)
            or not math.isfinite(value)):return ''
    x,y,scale=panel(shot,True)
    rot=180 if shot['side']=='Righty' else 0
    # Pureplay documents positive as toe. The setting is for Element only.
    offset=-value if shot.get('shotSource')=='Pureplay' or c.get('negativeHeel',True) else value
    pos=230+max(-35,min(35,offset))*4.6
    name='TOE' if offset<0 else 'HEEL' if offset>0 else 'CENTER'
    color='#58efd4' if abs(offset)<=3 else '#ffd061'
    parts=[f'<g id="shot-impact" transform="translate({x} {y}) scale({scale}) rotate({rot} 230 144)" font-family="Segoe UI" font-weight="bold" text-anchor="middle">',
           '<rect width="460" height="288" rx="14" fill="black" stroke="#58efd4" stroke-width="3"/>',
           '<text x="230" y="42" font-size="26" fill="#ffffff">IMPACT LOCATION</text>',
           '<rect x="35" y="65" width="390" height="112" rx="48" stroke="#cbdbe8" stroke-width="4" fill="#131f2b"/>']
    for row in range(85,161,18):
        parts.append(f'<line x1="69" x2="391" y1="{row}" y2="{row}" stroke="#627587" stroke-width="2"/>')
    parts.extend(['<line x1="230" x2="230" y1="63" y2="179" stroke="#58efd4" stroke-width="4"/>',
        f'<circle cx="{pos}" cy="121" r="18" stroke="black" stroke-width="5" fill="{color}"/>',
        '<text x="80" y="210" font-size="24" fill="white">TOE</text>',
        '<text x="380" y="210" font-size="24" fill="white">HEEL</text>',
        f'<text x="230" y="264" font-size="42" fill="{color}">{name}  {value:+.1f} mm</text></g>'])
    return ''.join(parts)

def near(feet):
    return ('YD',feet/3) if feet>=90 else ('FT',feet)

def launch_cells(c,shot):
    cells=[('BALL MPH',shot.get('speed'),'.1f','#ffffff'),
           ('CARRY EST. YD' if shot.get('carryEstimated') else 'CARRY YD',shot.get('carry'),'.1f','#ffffff'),
           ('TOTAL YD',shot.get('yards'),'.1f','#ffffff'),('SPIN RPM',shot.get('spin'),',.0f','#ffffff'),
           ('HLA DEG',shot.get('hla'),'+.1f','#ff4b42'),('PATH DEG',shot.get('clubPath'),'+.1f','#46afff')]
    if shot.get('shotSource')=='Pureplay':cells[2]=('HEIGHT EST. FT',shot.get('height'),'.0f','#ffffff')
    if c.get('floorClubStats') or shot.get('shotSource')=='Pureplay' and shot.get('putter'):
        cells[1:4]=[('CLUB MPH',shot.get('clubSpeed'),'.1f','#ffffff'),('FACE DEG',shot.get('clubFace'),'+.1f','#ffffff'),
                    ('ATTACK DEG',shot.get('clubAoA'),'+.1f','#ffffff')]
    return cells

def result_cells(shot):
    white='#ffffff';off=shot.get('offline');left=shot.get('left');putt=shot.get('putt')
    unit,rest=near(left) if left is not None else ('YD',None)
    side='' if off is None else ' RIGHT' if off>0 else ' LEFT'
    names=dict(InPlay='IN PLAY',OB='OUT',PenaltyOnly='PENALTY',AutoPutt='AUTO PUTT')
    good=shot.get('outcome') in ('Holed','Green','Gimme','AutoPutt')
    result=names.get(shot.get('outcome'),shot.get('outcome','').upper()) or None
    if result and shot.get('penalty'):result+=f" +{shot['penalty']}"
    total=shot.get('yards')
    first=[('ROLLED FT',None if total is None else total*3,'.1f',white),('BALL MPH',shot.get('speed'),'.1f',white)] if putt else [
           ('CARRY YD',shot.get('carry'),'.1f',white),('TOTAL YD',total,'.1f',white)]
    miss=('OFFLINE IN',12) if putt else ('OFFLINE YD',1/3)
    return first+[(miss[0]+side,None if off is None else abs(off)*miss[1],'.1f',white),
        ('HLA DEG',shot.get('hla'),'+.1f','#ff4b42') if putt else ('HEIGHT FT',shot.get('height'),'.0f',white),
        ('TO PIN '+unit,rest,'.1f' if unit=='FT' else '.0f',white),
        ('RESULT',result,'','#32ff88' if good else '#ffd061' if shot.get('penalty') or result=='OUT' else white)]

def before_shot(data):
    """Rounded, so small live changes do not redraw the floor."""
    if not data.get('awaiting'):return None
    steps=dict(distance=1,rise=2,up=1,side=1,wind=1,windToward=-1,aim=-1,stimp=1)
    number=lambda v:type(v) in (int,float) and math.isfinite(v)
    return {k:round(v,steps[k]) if k in steps else v for k,v in data.get('course',{}).items()
            if number(v) or k in ('club','lie') and isinstance(v,str)}

def before_cells(c,b):
    white='#ffffff';green=b.get('lie')=='Green'
    unit,far=near(b['distance']/.3048) if 'distance' in b else ('YD',None)
    rise=b.get('rise');up=b.get('up');side=b.get('side');low=b.get('powerMin');high=b.get('powerMax')
    cells=[('TO PIN '+unit,far,'.1f' if unit=='FT' else '.0f','#ffda62'),
           ('PIN' if rise is None else ('PIN UP ' if rise>=0 else 'PIN DOWN ')+('IN' if green else 'FT'),
            None if rise is None else abs(rise)/(.0254 if green else .3048),'.1f' if green else '.0f',white),
           ('SLOPE' if up is None else 'UPHILL DEG' if up>=0 else 'DOWNHILL DEG',None if up is None else abs(up),'.1f',white)]
    # Pureplay: positive means higher on the right, so the ground falls left.
    fall=None if not side else -90 if side>0 else 90
    cells.append(('SIDE SLOPE DEG' if fall is None else 'FALLS LEFT DEG' if fall<0 else 'FALLS RIGHT DEG',None if side is None else abs(side),'.1f',white,fall))
    if green:cells.append(('GREEN STIMP',b.get('stimp'),'.1f',white))
    else:
        wind=b.get('wind');mph=None if wind is None else wind*2.23694
        toward=b['windToward']-b['aim'] if mph and mph>=.5 and 'windToward' in b and 'aim' in b else None
        cells.append(('WIND MPH',mph,'.0f','#46afff',toward))
    lie=str(b.get('lie') or '').upper() or None
    if lie and high is not None and low is not None and low<100:
        cells.append((lie+' POWER',f'{low:.0f}%' if round(low)==round(high) else f'{low:.0f}-{high:.0f}%','','#ffd061'))
    else:cells.append(('LIE',lie,'',white))
    return cells

def arrow(cx,cy,degrees):
    return (f'<g class="arrow" transform="translate({cx} {cy}) rotate({degrees:.1f}) scale(.75)"><path d="M0 24 L0 -8" stroke="#ffda62" stroke-width="8"/>'
            '<path d="M-16 -4 L0 -26 L16 -4 Z" fill="#ffda62"/></g>')

def cells_svg(c,shot,cells,name):
    x,y,scale=panel(shot);rot=180 if shot['side']=='Righty' else 0
    out=[f'<g id="{name}" transform="translate({x} {y}) scale({scale}) rotate({rot} 230 144)" font-family="Segoe UI" font-weight="bold">',
         '<rect width="460" height="288" rx="14" fill="black" stroke="#58efd4" stroke-width="3"/>']
    for i,(label,value,fmt,color,*way) in enumerate(cells):
        text='—' if value is None else value if isinstance(value,str) else format(value,fmt)
        left=22+222*(i%2);top=30+92*(i//2)
        out.append(f'<text x="{left}" y="{top}" font-size="{min(21,330/len(label)):.0f}" fill="{color}">{escape(label)}</text>')
        out.append(f'<text x="{left}" y="{top+47}" font-size="{min(44,295/len(text)):.0f}" fill="{color}">{escape(text)}</text>')
        # The arrow points the real way across the floor, whichever side reads the panel.
        if way and way[0] is not None and value is not None:out.append(arrow(left+160,top+34,target(c)+way[0]-rot))
    return ''.join(out)+'</g>'

def before_svg(c):
    b=c['before'];return cells_svg(c,b,before_cells(c,b['course']),'shot-before')

def shot_svg(c,shot,M,camera):
    out=[]
    for name,points in shot_paths(c,shot):
        a,b=transform(M,points)
        attrs=f'x1="{a[0]:.2f}" y1="{a[1]:.2f}" x2="{b[0]:.2f}" y2="{b[1]:.2f}"'
        color='#ff2020' if name=='launch' else '#299bff'
        out.append(f'<line {attrs} stroke="black" stroke-width="10"/>')
        out.append(f'<line id="shot-{name}" {attrs} stroke="{color}" stroke-width="6"/>')
    if not camera and shot.get('showImpact'):out.append(impact_svg(c,shot))
    if not camera and shot.get('showStats'):
        cells=result_cells(shot) if shot.get('showResult') else launch_cells(c,shot)
        out.append(cells_svg(c,shot,cells,'shot-stats'))
    return ''.join(out)
