"""Read-only Element subscription with a Chrome accessibility fallback."""
import json,math
import club_data,pureplay
import ctypes,threading,time,logging
from ctypes import wintypes

def dashboard():
    import comtypes.client as client
    api=client.GetModule('UIAutomationCore.dll')
    ui=client.CreateObject(api.CUIAutomation,interface=api.IUIAutomation)
    cache=ui.CreateCacheRequest()
    for prop in [30005,30003,30013]:cache.AddProperty(prop)
    doc_type=ui.CreatePropertyCondition(30003,50030)
    user=ctypes.windll.user32
    def read():
        handles=[]
        @ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
        def visit(hwnd,arg):
            title=ctypes.create_unicode_buffer(256)
            user.GetWindowTextW(wintypes.HWND(hwnd),title,256)
            if title.value=='SGT' or title.value.startswith('SGT - '):handles.append(hwnd)
            return True
        user.EnumWindows(visit,0)
        for hwnd in handles:
            doc=ui.ElementFromHandle(hwnd).FindFirst(4,doc_type)
            if not doc or doc.CurrentName!='SGT':continue
            url=doc.GetCurrentPropertyValue(30045)
            if str(url).rstrip('/')!='http://sgt.local':continue
            nodes=doc.FindAllBuildCache(4,ui.CreateTrueCondition(),cache)
            rows=[]
            for i in range(nodes.Length):
                n=nodes.GetElement(i)
                if i and n.CachedName=='Club Data':
                    try:
                        prop=nodes.GetElement(i-1).GetCurrentPropertyValue
                        if prop(30101)=='switch' and prop(30041):
                            value=prop(30086)
                            if value in (0,1):rows.append((-1,'Club switch',str(value)))
                    except Exception:pass
                if n.CachedName:rows.append((n.CachedControlType,n.CachedName,n.CachedHelpText))
            return rows
        return []
    return read

OPTIONS={'sgtRed':'Red area on Find Ball','sgtGate':'Require SGT for ball moves',
         'sgtShots':'Detect and count new shots','sgtFeedback':'Project shot results',
         'sgtCal':'Auto-calibrate putts from SGT'}

def parse(rows):
    names=[name.strip() for _,name,_ in rows]
    state='Unavailable'
    if 'Find Ball' in names or 'No Ball Detected' in names:state='Find Ball'
    elif 'Detecting' in names and any(n.startswith('Ball detected in hitting area') for n in names):state='Detected'
    if any(n.lower() in ('disconnected','offline device','connection lost') for n in names):state='Unavailable'
    out=dict(state=state)
    for kind,name,value in rows:
        if kind==-1 and name=='Club switch':out['clubData']=value=='1'
    cells=[name for kind,name,_ in rows if kind==50029]
    try:
        last=int(cells[-6]) if len(cells)>=6 and cells[-6].isdigit() else 0
        def value(name,unit):
            i=names.index(name)
            if names[i+2]!=unit:return None
            v=float(names[i+1])
            return v if abs(v)<10000 else None
        out.update(number=last,speed=value('Ball Speed','MPH'),hla=value('HLA','DEG'),
                   feet=round(3*value('Total Dist.','YDS'),2),putter=names[names.index('Club')-1].startswith('PT'))
    except (IndexError,ValueError,TypeError):pass
    return out

def number(x):
    return type(x) in (float,int) and math.isfinite(x)

class Feed:
    """One writer publishes complete snapshots. A stationary ball can stay silent."""
    def __init__(self):
        self.last_id=None
        self.sequence=0
        self.reset()
    def reset(self):
        self.state=None
        self.point=None
        self.shot={}
        self.impactID=None
        self.snapshot={}
    def event(self,event,t):
        kind=event.get('event')
        m=event.get('message')
        if kind=='appStatus':
            before=self.state
            self.state={'FindBall':'Find Ball','DetectingShot':'Detected',
                        'PerformingCalculations':'Calculating'}.get(m)
            if self.state!='Detected' or before not in ('Find Ball','Detected'):
                self.point=None
            elif self.point and t-self.point[0]>.75:self.point=None
        elif kind=='ballPositions':
            self.point=None
            if self.state in ('Find Ball','Detected') and isinstance(m,list) and len(m)==1 and isinstance(m[0],dict):
                x,d=m[0].get('x'),m[0].get('distance')
                if number(x) and number(d) and d>0:self.point=(t,x,d)
        elif kind=='updateShotClubData' and isinstance(m,dict):
            # SGT applies unnumbered club updates to the current shot.
            if not self.shot or t-self.shot['shotTime']>8:return
            if m.get('shotID') and str(m['shotID'])!=str(self.last_id):return
            if m.get('clubIsSuccess') is False:
                self.shot.pop('clubPath',None)
            elif m.get('clubIsSuccess') is True or self.shot.get('clubValid'):
                for k in ('clubSpeed','clubAoA','clubPath','clubImpact','smashFactor'):
                    if number(m.get(k)):self.shot[k]=m[k]
            if 'clubIsSuccess' in m:self.shot['clubValid']=bool(m['clubIsSuccess'])
        elif kind=='impactVideoReady' and isinstance(m,dict):
            self.impactID=m.get('id')
        elif kind=='shot' and isinstance(m,dict):
            self.point=None
            sid=m.get('shotID')
            if not sid or sid==self.last_id or m.get('isSuccess') is not True or m.get('clubDataOnly'):return
            self.last_id=sid
            self.sequence+=1
            self.shot=dict(shotID=sid,sequence=self.sequence,shotTime=t)
            for source,key in [('ballSpeed','speed'),('hla','hla'),('vla','vla'),('spinRate','spin'),
                               ('spinAxis','spinAxis'),('carryDistance','carry'),('totalDistance','yards')]:
                if number(m.get(source)):self.shot[key]=m[source]
            if 'yards' in self.shot:self.shot['feet']=3*self.shot['yards']
            if m.get('clubName'):self.shot['putter']=str(m['clubName']).lower().startswith(('pt','putt'))
            self.shot['clubValid']=bool(m.get('clubIsSuccess'))
            if m.get('clubIsSuccess'):
                for k in ('clubSpeed','clubAoA','clubPath','clubImpact','smashFactor'):
                    if number(m.get(k)):self.shot[k]=m[k]
        else:return
        self.snapshot=dict(self.shot,state=self.state,point=self.point,impactID=self.impactID)
    def merge(self,chrome,t):
        direct=self.snapshot
        if not direct.get('state'):return dict(chrome,source='Chrome' if chrome.get('state')!='Unavailable' else 'Waiting')
        data=dict(direct,source='Element')
        for k in ('clubData','putter','number'):
            if k in chrome:data.setdefault(k,chrome[k])
        if data.get('point') and t-data['point'][0]>2:data['point']=None
        return data

class Reader:
    def __init__(self,c):
        self.c=c;self.latest=(0,{})
        self.feed=Feed();self.pureplay=pureplay.Client(c)
        self.club=club_data.Switch(c,self.feed,self.pureplay.feed)
        threading.Thread(target=self.club.run,daemon=True).start()
        threading.Thread(target=self.subscribe,daemon=True).start()
        threading.Thread(target=self.run,daemon=True).start()
    def subscribe(self):
        delay=1
        while True:
            try:
                from websockets.sync.client import connect
                with connect('ws://sgt.local/ws/subscribe',proxy=None,open_timeout=4,
                             close_timeout=1,ping_interval=3,ping_timeout=3,max_size=8388608) as stream:
                    for raw in stream:
                        delay=1
                        try:self.feed.event(json.loads(raw),time.monotonic())
                        except (ValueError,TypeError,AttributeError,OverflowError):continue
            except Exception as exc:
                if delay==1:logging.info('Element subscription unavailable: %s',exc)
            finally:self.feed.reset()
            time.sleep(delay);delay=min(8,delay*2)
    def run(self):
        import comtypes
        comtypes.CoInitialize()
        read=None
        while True:
            try:
                if read is None:read=dashboard()
                rows=read()
                if rows:self.latest=(time.monotonic(),parse(rows))
            except Exception:
                read=None;time.sleep(.25)
            time.sleep(.45 if self.feed.snapshot.get("state") else .14 if self.c.get('quickBall') and self.c.get('sgtGate') else .32)
    def get(self):
        t,data=self.latest
        now=time.monotonic()
        data=self.feed.merge(data if now-t<2 else dict(state='Unavailable'),now);club=self.club
        # The page can be out of date. The Element itself cannot.
        if club.value is not None:data['clubData']=club.value
        return self.pureplay.merge(dict(data,clubNote=club.status,clubAuto=club.mine),now)
    def close(self):self.club.close()
    def retry(self):self.pureplay.retry()

class Session:
    def __init__(self):
        self.seen=[];self.lastShot=-100;self.number=None;self.count=0;self.feedback='';self.until=0;self.shown=(None,-100)
    def update(self,data,c,t):
        n=data.get('number');old=self.number;self.number=n
        if t>=self.until:self.feedback=''
        source=data.get('shotSource') or data.get('source')
        if source in ('Element','Pureplay'):
            sid=data.get('shotID')
            if not sid or sid in self.seen:return False
            self.seen=(self.seen+[sid])[-64:]
            if time.monotonic()-data['shotTime']>4:return False
            # Changing sources must not show the same swing twice.
            if source!=self.shown[0] and abs(data['shotTime']-self.shown[1])<4:return False
            self.shown=source,data['shotTime']
        elif old is None or n is None or n!=old+1 or t-self.lastShot<1:return False
        self.lastShot=t
        if c.get('sgtShots'):self.count+=1
        if c.get('sgtFeedback') and source=='Pureplay' and all(data.get(k) is not None for k in ('speed','hla')):
            self.feedback=f"PUREPLAY  {data['speed']:.1f} mph   {data['hla']:+.1f}°"+(f"   {data['carry']:.0f} yd carry est." if 'carry' in data else '')
            self.until=t+6
        elif c.get('sgtFeedback') and all(data.get(k) is not None for k in ('speed','hla','feet')):
            self.feedback=f"SGT  {data['speed']:.1f} mph   {data['hla']:+.1f}°   {data['feet']:.1f} ft"
            self.until=t+6
        return True

class PuttCalibration:
    """Only learn when a single new resting ball is visible down the line."""
    def __init__(self):
        self.armed=None;self.pending=None;self.samples=[];self.ratios=[];self.note=''
    def shot(self,data,t):
        if self.armed and t-self.armed[0]<6 and data.get('putter') and 1<=data.get('feet',0)<=20:
            self.pending=(*self.armed[1:],data['feet'],t);self.samples=[]
        self.armed=None
    def watch(self,c,f,t,origin,ready):
        import numpy as np
        from steady import white_ball
        from vision import target,rotation
        if self.pending:
            start,axis,previous,feet,when=self.pending
            if t-when>7:self.pending=None;self.note='No clear resting ball';return
            if t-when<1:return
        elif ready and origin is not None:
            start=np.array(origin);axis=np.array([0.,-1.])@rotation(target(c))
        else:return
        side=np.array([-axis[1],axis[0]])*5
        area=np.float32([start+axis*3-side,start+axis*70-side,start+axis*70+side,start+axis*3+side])
        points=white_ball(c,f,area,True) or []
        if not self.pending:
            self.armed=(t,start,axis,points);return
        new=[p for p in points if all(np.linalg.norm(p-q)>1 for q in previous)]
        if len(new)!=1:self.samples=[];return
        if self.samples and np.linalg.norm(new[0]-self.samples[0])>.25:self.samples=[]
        self.samples.append(new[0])
        if len(self.samples)<6:return
        inches=float((np.median(self.samples,axis=0)-start)@axis)
        self.pending=None
        if not 2<inches/feet<20:return
        self.ratios=(self.ratios+[inches/feet])[-5:]
        self.note=f'{inches:.1f} in rolled / {feet:.1f} SGT ft'
        if len(self.ratios)>=3:
            median=float(np.median(self.ratios))
            if sum(abs(v-median)<.15*median for v in self.ratios)>=3:
                c['sgtScale']=median;return True

if __name__=='__main__':print(parse(dashboard()()))
