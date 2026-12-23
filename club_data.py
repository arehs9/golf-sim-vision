"""Club Data on the Element: read it directly, and optionally turn it off for putts.

Club Data off gives a larger hitting area. The Element has no documented API for this setting, so
every write starts from a fresh copy, changes that one field and is read back.
"""
import json,logging,threading,time
from urllib.request import ProxyHandler,Request,build_opener

FIELD='is_club_data_enabled'
STABLE=.4   # Pureplay sends the aim, club and lie one after another.
SETTLE=3.   # Club numbers can arrive a second or two after the ball numbers.
PLACED=10.  # A ball that has been waiting longer than this may be about to be hit.
AWAY=8.     # A short drop in the Pureplay connection does not end the round.

class Device:
    def __init__(self,url='http://sgt.local/api/settings'):
        self.url=url;self.open=build_opener(ProxyHandler({})).open
    def settings(self):
        with self.open(self.url,timeout=2) as r:s=json.loads(r.read(65536))
        if not isinstance(s,dict) or type(s.get(FIELD)) is not bool:raise ValueError('Unexpected SGT settings')
        return s
    def get(self):return self.settings()[FIELD]
    def set(self,value):
        s=self.settings()
        if s[FIELD] is value:return
        body=json.dumps(dict(s,**{FIELD:value})).encode()
        with self.open(Request(self.url,body,{'Content-Type':'application/json'},method='POST'),timeout=2):pass
        if self.get() is not value:raise ValueError('SGT did not keep the change')

class Switch:
    """Off for putts, on for full shots, and back to the player's own setting afterwards."""
    def __init__(self,c,element,pureplay,device=None):
        self.c=c;self.element=element;self.pureplay=pureplay;self.device=device or Device()
        self.value=None;self.seen=-100.;self.due=0.;self.retry=0.;self.paused=False
        self.mine=None;self.original=None;self.manual=False;self.place=None
        self.wanted=None;self.since=0.;self.active=-100.;self.status='Off';self.closed=False
        self.lock=threading.Lock();self.unsure=False
    def run(self):
        while not self.closed:
            try:
                with self.lock:
                    if not self.closed:self.step(time.monotonic())
            except Exception:logging.exception('Club Data')
            time.sleep(.25)
    def read(self,now):
        if now<self.due:return
        try:value=self.device.get()
        except (OSError,ValueError):
            self.due=now+2
            if now-self.seen>4:self.value=None
            return
        self.due=now+1;self.seen=now
        if self.value is not None and value is not self.value:
            # Somebody used SGT's own switch.
            # Unless it was our own change whose answer got lost.
            self.mine=value if self.unsure else None;self.manual=self.original is not None and not self.unsure
        self.value=value;self.unsure=False
    def write(self,value,now):
        if now<self.retry:return False
        try:self.device.set(value)
        except (OSError,ValueError) as e:
            self.retry=now+5;self.unsure=True;self.status='Could not change Club Data. Trying again';logging.info('Club Data not changed: %s',e);return False
        logging.info('Club Data %s',('off','on')[value])
        self.value=self.mine=value;self.seen=now;self.due=now+1;return True
    def quiet(self,now):
        shot=self.element.shot.get('shotTime')
        return self.element.state!='Calculating' and not self.pureplay.flying and (shot is None or now-shot>SETTLE)
    def want(self):
        feed=self.pureplay;player=feed.players.get(feed.player)
        if feed.flying or isinstance(player,dict) and player.get('isLocal') is False:return None
        lie,club=feed.info.get('lie'),feed.info.get('club')
        if str(club).lower()=='putter' or str(lie).lower()=='green':return False
        return True if lie else None
    def step(self,now):
        self.read(now);on=bool(self.c.get('clubAuto') and self.c.get('pureplay'));feed=self.pureplay
        if on and feed.active():self.active=now
        else:
            self.status='Waiting for a round or practice in Pureplay' if on else 'Off';self.wanted=None
            if self.original is not None and (not on or now-self.active>AWAY):self.restore(now)
            return
        if self.value is None:self.status='Cannot read Club Data from SGT';return
        if self.original is None:self.original=self.value;self.manual=False
        place=feed.mode,feed.hole
        if place!=self.place:self.place=place;self.manual=False
        want=self.want()
        if want is not None and want is not self.wanted:self.wanted=want;self.since=now
        want=self.wanted;name=('off','on')[self.value]
        if self.manual:self.status=f'{name.capitalize()}. You changed it, so Vision leaves it until the next hole';return
        if want is None or want is self.value:self.status=name.capitalize()+('' if want is None else ' for full shots' if want else ' for putting');return
        if self.paused:self.status=name.capitalize()+'. Waiting for setup to finish';return
        if now>=self.retry:self.status=f'{name.capitalize()}, changing before the next shot'
        if not self.quiet(now) or now-self.since<STABLE:return
        if self.element.state=='Detected' and now-self.since>PLACED:
            self.status=f'{name.capitalize()}. Lift the ball so Vision can change it';return
        if self.write(want,now):self.status=('Off for putting','On for full shots')[want]
    def restore(self,now):
        if not self.manual and self.value is not self.original:
            if self.value is None or not self.quiet(now) or not self.write(self.original,now):return
        self.original=None;self.manual=False;self.mine=None
    def close(self):
        """Leave the Element the way the player had it."""
        with self.lock:
            self.closed=True
            if self.original is not None and not self.manual and self.value is not self.original:
                try:self.device.set(self.original);logging.info('Club Data restored')
                except (OSError,ValueError):logging.info('Club Data could not be restored')
            self.original=None
