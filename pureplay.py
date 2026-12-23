"""Optional read-only shot data from the Pureplay Accessory API. Never sends game commands."""
import json,logging,math,threading,time
import settings

MPH,YARD,FOOT=2.2369363,1/.9144,1/.3048
EVENTS=['shot.initialized','shot.launched','shot.club_data','shot.completed','launch_monitor.*',
        'session.mode_changed','context.invalidated','match.started','match.ended','match.settings_changed',
        'player.joined','player.changed','player.club_changed','player.aim_changed','shot.ready_changed','turn.changed','lie.changed']
SHOT_KEYS=('shotID','sequence','shotTime','speed','hla','vla','spin','spinAxis','carry','carryEstimated','yards',
           'feet','putter','number','clubValid','clubSpeed','clubAoA','clubPath','clubFace','clubImpact','smashFactor')
SAME=4.      # Two sources reporting within this many seconds describe one swing.
PATIENCE=1.5 # Wait this long for Pureplay before using Element's copy of a shot.

def number(x):return type(x) in (int,float) and math.isfinite(x)
def section(x):return x if isinstance(x,dict) else {}

class Feed:
    """One writer. Published dictionaries are replaced, never edited in place."""
    def __init__(self):self.sequence=0;self.reset()
    def reset(self):
        self.ready=False;self.mode=None;self.monitor=False;self.players={};self.player=None
        self.info={};self.shot={};self.resync=False;self.seq=None;self.awaiting=False
        self.hole=None;self.flying=False
    def active(self):return bool(self.ready and self.mode and self.monitor)
    def why(self):
        if not self.ready:return 'Connecting'
        if not self.mode:return 'Connected, waiting for a round or practice. Using Element'
        if not self.monitor:return 'Connected, but no launch monitor in Pureplay. Using Element'
        return 'Connected, supplying shots'
    def note(self,**values):
        self.info={k:v for k,v in dict(self.info,**values).items() if v is not None}
    def ground(self,d):
        self.note(lie=d.get('surface'),up=d.get('slopeUpDownDeg'),side=d.get('slopeLeftRightDeg'),
            rise=d.get('elevationToPinM'),powerMin=d.get('powerMinPct'),powerMax=d.get('powerMaxPct'))
    def weather(self,settings):
        d=section(section(settings).get('conditions'))
        self.note(wind=d.get('windSpeedMs'),windToward=d.get('windTowardDeg'),stimp=d.get('greenSpeedStimp'))
    def wait(self,d):
        self.awaiting=bool(d.get('ready') and section(self.players.get(d.get('playerId'))).get('isLocal') is not False)
    def club(self,data):
        shot=dict(self.shot,clubValid=True)
        for source,key,scale in [('headSpeedMs','clubSpeed',MPH),('smashFactor','smashFactor',1),('attackAngleDeg','clubAoA',1),
                                 ('pathDeg','clubPath',1),('faceAngleDeg','clubFace',1)]:
            if number(data.get(source)):shot[key]=data[source]*scale
        x,y=data.get('impactPointXMm'),data.get('impactPointYMm')
        # Pureplay sends 0, 0 when the impact point was not measured.
        if number(x) and (x or number(y) and y):shot['clubImpact']=x
        self.shot=shot
    def snapshot(self,d):
        session=section(d.get('session'));self.mode=session.get('mode')
        self.monitor=bool(section(d.get('launchMonitor')).get('connected'))
        self.players={p['playerId']:p for p in d.get('players') or [] if isinstance(p,dict) and 'playerId' in p}
        self.player=section(d.get('turn')).get('activeShooterId')
        held=section(self.players.get(self.player));self.hole=section(d.get('hole')).get('number')
        self.flying=section(d.get('shot')).get('state')=='Resolving'
        self.info={};self.note(club=held.get('club'),distance=held.get('distanceToHoleM'),aim=held.get('aimBearingDeg'))
        self.ground(section(d.get('lie')));self.weather(d.get('settings'));self.wait(section(d.get('readiness')))
        self.ready=True
    def event(self,m,t):
        seq=m.get('seq');d=section(m.get('data'));kind=str(m.get('event')).lower()
        if number(seq):
            if self.seq is not None and seq>self.seq+1 and kind!='state.snapshot':self.resync=True
            self.seq=seq
        if kind=='shot.completed':self.flying=False
        who=d.get('playerId');current=self.shot.get('shotID')==f"pureplay:{d.get('shotId')}" if self.shot else False
        if kind=='state.snapshot':self.snapshot(d)
        elif kind.startswith('launch_monitor.'):self.monitor=bool(d.get('connected'))
        elif kind=='session.mode_changed':self.mode=d.get('mode')
        elif kind=='context.invalidated':
            if d.get('reason')=='ended':self.mode=None
            self.info={};self.resync=True;self.awaiting=False
        elif kind in ('match.started','match.ended'):self.resync=True
        elif kind=='match.settings_changed':
            self.weather(d.get('settings'))
        elif kind=='shot.ready_changed':self.wait(d)
        elif kind=='player.aim_changed':
            if self.player in (None,who):self.note(aim=d.get('aimBearingDeg'))
        elif kind in ('player.joined','player.changed'):
            p=section(d.get('current')) or d
            if 'playerId' in p:
                self.players=self.players|{p['playerId']:p}
                if p['playerId']==self.player and 'aimBearingDeg' in p:self.note(aim=p['aimBearingDeg'])
        elif kind=='turn.changed':self.player=d.get('currentPlayerId')
        elif kind=='player.club_changed':
            if self.player in (None,who):self.note(club=d.get('current'))
        elif kind=='lie.changed':self.ground(d)
        elif kind=='shot.initialized':
            self.player=who;self.flying=False;self.hole=d.get('holeNumber',self.hole);self.note(club=d.get('club'),distance=d.get('distanceToHoleM'))
        elif kind=='shot.launched':
            self.flying=True
            measured=section(d.get('measured'))
            # Another PC's player, or a swing made without the launch monitor.
            if not d.get('shotId') or current or section(self.players.get(who)).get('isLocal') is False:return
            if not number(measured.get('ballSpeedMs')):
                logging.info('Pureplay shot had no launch monitor reading');return
            self.sequence+=1;self.awaiting=False
            shot=dict(shotID=f"pureplay:{d['shotId']}",shotSource='Pureplay',sequence=self.sequence,shotTime=t,
                      putter=self.info.get('club')=='Putter')
            for source,key,scale in [('ballSpeedMs','speed',MPH),('launchAngleDeg','vla',1),('directionDeg','hla',1),
                                     ('totalSpinRpm','spin',1),('spinAxisDeg','spinAxis',1)]:
                if number(measured.get(source)):shot[key]=measured[source]*scale
            carry=section(d.get('projected')).get('carryM')
            if number(carry):shot.update(carry=carry*YARD,carryEstimated=True)
            apex=section(d.get('projected')).get('apexM')
            if number(apex):shot['height']=apex*FOOT
            self.shot=shot
            if section(d.get('club')):self.club(d['club'])
        elif kind=='shot.club_data' and current:self.club(section(d.get('club')))
        elif kind=='shot.completed' and current:
            shot=dict(self.shot,result=True,putt=bool(d.get('isPutt')),outcome=str(d.get('outcome') or ''),penalty=d.get('penaltyStrokes') or 0)
            for source,key in [('apexM','height'),('offlineM','offline'),('endDistToHoleM','left')]:
                if number(d.get(source)):shot[key]=d[source]*FOOT
            if number(d.get('totalM')):shot.update(yards=d['totalM']*YARD,feet=d['totalM']*YARD*3)
            if number(d.get('carryM')) and not d.get('isPutt'):shot.update(carry=d['carryM']*YARD,carryEstimated=False)
            self.shot=shot
            if section(d.get('club')):self.club(d['club'])

class Halt(Exception):
    """Needs the player. Never ask Pureplay again until they choose to."""

class Client:
    def __init__(self,c,store=None,start=True):
        self.c=c;self.feed=Feed();self.store=store or settings.root/'pureplay-access.json'
        self.status='Off';self.halted='';self.kept=None;self.wake=threading.Event()
        if start:threading.Thread(target=self.run,daemon=True).start()
    def on(self):return bool(self.c.get('pureplay'))
    def retry(self):self.halted='';self.wake.set()
    def token(self):
        try:
            value=json.loads(self.store.read_text(encoding='utf8')).get('token')
            return value if isinstance(value,str) else None
        except (OSError,ValueError,AttributeError):return None
    def listen(self):
        from websockets.exceptions import ConnectionClosed
        from websockets.sync.client import connect
        wait=0;asked=False
        # Pureplay offers only the "binary" subprotocol, on IPv4.
        with connect(f"ws://127.0.0.1:{int(self.c.get('pureplayPort',9770))}/",subprotocols=['binary'],proxy=None,compression=None,
                     open_timeout=4,close_timeout=1,ping_interval=None,max_size=8388608) as link:
            def send(kind,**data):link.send(json.dumps(dict(type=kind,**data)))
            try:
                while self.on():
                    try:raw=link.recv(timeout=.5)
                    except TimeoutError:continue
                    try:m=json.loads(raw)
                    except ValueError:continue
                    if not isinstance(m,dict):continue
                    kind=m.get('type');d=section(m.get('data'))
                    if kind=='hello' and not asked:
                        if d.get('protocol')!='ppaccessory' or d.get('version')!=1 or not number(d.get('minorVersion')) or d['minorVersion']<1:
                            raise Halt('This Pureplay version is not supported. Update Pureplay, then press Connect')
                        asked=True;send('pair',data=dict(client='Golf Sim Vision',version='1.0',token=self.token()))
                    elif kind=='pairing.pending':self.status='Approve Golf Sim Vision in Pureplay (read-only is enough)'
                    elif kind=='paired':
                        try:settings.save(dict(token=d.get('token')),self.store)
                        except OSError:logging.exception('Pureplay approval not saved')
                        send('subscribe',id='events',data=dict(events=EVENTS,snapshot=True))
                    elif kind=='response' and m.get('ok') is False:
                        error=section(m.get('error'));ms=error.get('retryAfterMs')
                        if number(ms):wait=ms/1000
                        logging.info('Pureplay refused: %s',error.get('code'))
                    elif kind=='event':
                        try:self.feed.event(m,time.monotonic())
                        except (TypeError,ValueError,AttributeError,KeyError):logging.exception('Pureplay event ignored')
                        self.status=self.feed.why()
                        if self.feed.resync:self.feed.resync=False;send('state.get',id='state')
            except ConnectionClosed as exc:
                code=exc.rcvd.code if exc.rcvd else 1006
                if code==4401:
                    self.store.unlink(missing_ok=True)
                    raise Halt('Vision was removed in Pureplay. Press Connect to ask again')
                if code==4403:raise Halt('Pureplay declined Vision. Check Settings > Accessories, then press Connect')
                if code==4408:raise Halt('Approval timed out. Press Connect to ask again')
        return wait
    def run(self):
        delay=1
        while True:
            self.wake.clear()
            if not self.on():
                self.status='Off';self.halted='';delay=1;self.wake.wait(.5);continue
            if self.halted:self.status=self.halted;self.wake.wait(.5);continue
            wait=0;opened=False
            try:
                self.status='Connecting' if delay==1 else self.status
                wait=self.listen();opened=self.feed.ready
            except Halt as exc:self.halted=str(exc)
            except Exception as exc:
                if delay==1:logging.info('Pureplay unavailable: %s',exc)
            self.feed.reset()
            if self.halted or not self.on():continue
            self.status='Not available. Open Pureplay and set Settings > Accessories > Allow apps from to This PC. Using Element'
            if opened:delay=1
            self.wake.wait(max(delay,wait));delay=min(15,delay*2)
    def merge(self,data,now):
        """Choose one source per swing. Element keeps the ball state, position and Club Data setting."""
        if not self.on():return data
        feed=self.feed;mine=feed.shot;out=dict(data,pureplay=self.status)
        if not feed.active():return out
        out.update(course=feed.info,awaiting=feed.awaiting)
        theirs=data.get('shotTime') if data.get('source')=='Element' else None
        if theirs is not None:
            new=not mine or theirs>mine['shotTime']+SAME
            if data['shotID']==self.kept and (not mine or mine['shotTime']<theirs+SAME):return out
            if new and now-theirs>=PATIENCE:
                # Pureplay never reported this swing, for example on a PC that joined another host.
                self.kept=data['shotID'];return out
        for key in SHOT_KEYS:out.pop(key,None)
        return dict(out,**mine)
