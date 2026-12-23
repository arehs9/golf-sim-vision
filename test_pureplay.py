"""Pureplay shot data against a fake Accessory server. Nothing here contacts the real game."""
import json,tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
from websockets.sync.server import serve
from websockets.exceptions import ConnectionClosed
import floor_shots,pureplay,sgt
from pureplay import Client,Feed

def snap(mode='Round',monitor=True):
    return dict(session=dict(mode=mode),launchMonitor=dict(connected=monitor),turn=dict(activeShooterId=1),
        players=[dict(playerId=1,isLocal=True,club='Iron7',distanceToHoleM=100),dict(playerId=2,isLocal=False)],
        lie=dict(surface='Fairway'),settings=dict(conditions=dict(windSpeedMs=4.)))
CLUB=dict(headSpeedMs=40.,smashFactor=1.4,attackAngleDeg=-3.,pathDeg=1.2,faceAngleDeg=-.4,impactPointXMm=6.5,impactPointYMm=-3.)
def launch(sid='a',player=1,**extra):
    return dict(dict(shotId=sid,playerId=player,ballSpeedMs=50.,directionDeg=-1.5,club=None,projected=dict(carryM=150.),
        measured=dict(ballSpeedMs=60.,launchAngleDeg=18.,directionDeg=-1.5,totalSpinRpm=6100,spinAxisDeg=-2.)),**extra)

class Fake:
    """hello, pairing, subscribe, then whatever the test pushes."""
    def __init__(self,minor=2,refuse=None):
        self.minor=minor;self.refuse=refuse;self.got=[];self.link=None;self.seq=0;self.state=snap();self.connections=0
        self.server=serve(self.handle,'127.0.0.1',0,subprotocols=['binary'],compression=None)
        self.port=self.server.socket.getsockname()[1]
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
    def send(self,**m):self.link.send(json.dumps(m).encode())
    def push(self,kind,**data):
        self.seq+=1;self.send(type='event',event=kind,seq=self.seq,data=data)
    def handle(self,link):
        self.link=link;self.seq=0;self.connections+=1
        try:
            self.send(type='hello',data=dict(protocol='ppaccessory',version=1,minorVersion=self.minor))
            for raw in link:
                m=json.loads(raw);self.got.append(m)
                if m['type']=='pair':
                    if self.refuse:
                        self.send(type='response',id=None,ok=False,error=dict(code='unauthorised'));link.close(self.refuse);return
                    if not m['data']['token']:self.send(type='pairing.pending',data=dict(expiresInSec=60))
                    self.send(type='paired',data=dict(token='PPA-TEST',scopes=['read','control']))
                elif m['type']=='subscribe':
                    self.send(type='response',id=m['id'],ok=True,data={});self.push('state.snapshot',**self.state)
                elif m['type']=='state.get':self.push('state.snapshot',**self.state)
        except ConnectionClosed:pass

class Link(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.store=Path(tmp.name)/'access.json'
    def begin(self,on=True,**k):
        self.fake=Fake(**k);self.addCleanup(self.fake.server.shutdown)
        self.c=dict(pureplay=on,pureplayPort=self.fake.port);self.addCleanup(self.c.update,pureplay=False)
        self.client=Client(self.c,self.store);return self.fake
    def until(self,test,seconds=5):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            if test():return
            time.sleep(.02)
        self.fail('Timed out: '+self.client.status)
    def test_shot(self):
        fake=self.begin();feed=self.client.feed;self.until(feed.active)
        self.assertIsNone(fake.got[0]['data']['token'])
        self.assertEqual(json.loads(self.store.read_text())['token'],'PPA-TEST')
        fake.push('shot.launched',**launch());self.until(lambda:feed.shot)
        s=feed.shot
        self.assertAlmostEqual(s['speed'],134.2,1);self.assertAlmostEqual(s['carry'],164.0,1)
        self.assertEqual((s['hla'],s['spin'],s['carryEstimated'],s['putter']),(-1.5,6100,True,False));self.assertNotIn('yards',s)
        fake.push('shot.club_data',shotId='a',playerId=1,club=CLUB);self.until(lambda:'clubPath' in feed.shot)
        s=feed.shot;self.assertEqual((s['clubPath'],s['clubFace'],s['clubImpact'],s['clubValid']),(1.2,-.4,6.5,True))
        fake.push('shot.completed',shotId='a',playerId=1,isPutt=False,carryM=140.,totalM=150.,club=None)
        self.until(lambda:'yards' in feed.shot)
        self.assertAlmostEqual(feed.shot['yards'],164.0,1);self.assertFalse(feed.shot['carryEstimated']);self.assertEqual(feed.shot['clubPath'],1.2)
        self.assertEqual({m['type'] for m in fake.got},{'pair','subscribe'})
        self.assertEqual(self.client.status,'Connected, supplying shots')
    def test_off_never_connects(self):
        fake=self.begin(on=False);time.sleep(.8)
        self.assertEqual((fake.connections,self.client.status),(0,'Off'))
        data=dict(state='Detected',shotID=1);self.assertIs(self.client.merge(data,0),data)
        self.c['pureplay']=True;self.until(self.client.feed.active)
        self.c['pureplay']=False;self.until(lambda:self.client.status=='Off');self.assertFalse(self.client.feed.active())
    def test_reconnects_with_token(self):
        fake=self.begin();self.until(self.client.feed.active);fake.link.close()
        self.until(lambda:fake.connections==2 and self.client.feed.active())
        self.assertEqual([m['data']['token'] for m in fake.got if m['type']=='pair'],[None,'PPA-TEST'])
    def test_refusals_wait_for_player(self):
        for code,word in ((4403,'declined'),(4408,'timed out'),(4401,'removed')):
            with self.subTest(code):
                self.store.write_text('{"token":"old"}');fake=self.begin(refuse=code)
                self.until(lambda:word in self.client.status);time.sleep(1.2)
                self.assertEqual(fake.connections,1);self.assertEqual(self.store.exists(),code!=4401)
                fake.refuse=None;self.client.retry();self.until(self.client.feed.active)
    def test_old_version(self):
        fake=self.begin(minor=0);self.until(lambda:'not supported' in self.client.status);self.assertFalse(fake.got)
    def test_missed_event_resyncs(self):
        fake=self.begin();self.until(self.client.feed.active);fake.seq+=3;fake.push('lie.changed',surface='Rough')
        self.until(lambda:any(m['type']=='state.get' for m in fake.got))

class Rules(unittest.TestCase):
    def setUp(self):
        self.feed=Feed();self.feed.event(dict(event='state.snapshot',data=snap()),0)
    def push(self,kind,t=0,**d):self.feed.event(dict(event=kind,data=d),t)
    def test_ignored_shots(self):
        self.push('shot.launched',**launch(player=2));self.push('shot.launched',**launch(measured=None));self.assertFalse(self.feed.shot)
        self.push('shot.launched',**launch());self.push('shot.club_data',shotId='other',club=CLUB);self.assertNotIn('clubPath',self.feed.shot)
        old=self.feed.shot;self.push('shot.launched',9,**launch());self.assertIs(self.feed.shot,old)
    def test_unmeasured_impact_and_putt(self):
        self.push('shot.initialized',playerId=1,club='Putter',distanceToHoleM=5)
        self.push('shot.launched',**launch(projected=None));self.assertTrue(self.feed.shot['putter']);self.assertNotIn('carry',self.feed.shot)
        self.push('shot.club_data',shotId='a',club=dict(CLUB,impactPointXMm=0,impactPointYMm=0));self.assertNotIn('clubImpact',self.feed.shot)
        self.push('shot.completed',shotId='a',isPutt=True,carryM=0,totalM=4.572);self.assertNotIn('carry',self.feed.shot);self.assertAlmostEqual(self.feed.shot['feet'],15)
    def test_when_it_supplies(self):
        self.assertTrue(self.feed.active())
        self.push('launch_monitor.disconnected',connected=False);self.assertFalse(self.feed.active())
        self.push('launch_monitor.connected',connected=True);self.assertTrue(self.feed.active())
        self.push('context.invalidated',reason='ended');self.assertFalse(self.feed.active());self.assertTrue(self.feed.resync)
        self.push('session.mode_changed',mode='DrivingRange');self.assertTrue(self.feed.active())

class Choice(unittest.TestCase):
    """Every swing appears once, whichever source reports it first."""
    def setUp(self):
        self.client=Client(dict(pureplay=True),Path('unused'),start=False);self.feed=self.client.feed
        self.feed.event(dict(event='state.snapshot',data=snap()),0);self.session=sgt.Session();self.now=1000.
        p=patch('sgt.time.monotonic',lambda:self.now);p.start();self.addCleanup(p.stop);self.fresh=[]
    def element(self,sid,t):return dict(source='Element',state='Detected',point=(1,2,3),clubData=True,shotID=sid,shotTime=t,speed=1.,hla=9.,yards=5.,feet=15.)
    def mine(self,sid,t):self.feed.event(dict(event='shot.launched',data=launch(sid)),t)
    def run_to(self,element,end):
        while self.now<end:
            data=self.client.merge(element,self.now)
            if self.session.update(data,dict(sgtShots=True),self.now):self.fresh.append(data.get('shotSource') or data['source'])
            self.now+=.1
        return data
    def test_element_first(self):
        e=self.element('e1',1000.);self.run_to(e,1000.8);self.assertFalse(self.fresh)
        self.mine('a',1000.8);data=self.run_to(e,1010.)
        self.assertEqual(self.fresh,['Pureplay']);self.assertEqual((data['hla'],data['point'],data['clubData'],data['state']),(-1.5,(1,2,3),True,'Detected'))
        self.assertNotIn('yards',data)
    def test_pureplay_first(self):
        self.mine('a',1000.);self.run_to(dict(source='Element',state='Find Ball'),1000.5)
        self.run_to(self.element('e1',1000.5),1010.);self.assertEqual(self.fresh,['Pureplay'])
    def test_pureplay_silent_or_late(self):
        e=self.element('e1',1000.);self.run_to(e,1002.);self.assertEqual(self.fresh,['Element'])
        self.mine('a',1002.);data=self.run_to(e,1010.);self.assertEqual((self.fresh,data['hla']),(['Element'],9.))
        self.mine('b',1010.);self.run_to(self.element('e2',1010.2),1020.);self.assertEqual(self.fresh,['Element','Pureplay'])
    def test_disconnect_after_shot(self):
        e=self.element('e1',1000.);self.mine('a',1000.2);self.run_to(e,1001.);self.feed.reset()
        self.run_to(e,1006.);self.assertEqual(self.fresh,['Pureplay'])
        self.run_to(self.element('e2',1006.),1010.);self.assertEqual(self.fresh,['Pureplay','Element'])
    def test_chrome_backup(self):
        self.mine('a',1000.);self.run_to(dict(source='Chrome',state='Detected',number=4,speed=1.,hla=2.,feet=3.),1003.)
        self.assertEqual(self.fresh,['Pureplay'])

class Wiring(unittest.TestCase):
    def test_reader_uses_pureplay(self):
        import importlib.util
        spec=importlib.util.find_spec('sgt');real=importlib.util.module_from_spec(spec);spec.loader.exec_module(real)
        with patch.object(threading.Thread,'start'):r=real.Reader(dict(pureplay=True))
        r.feed.snapshot=dict(state='Detected',point=None)
        r.pureplay.feed.event(dict(event='state.snapshot',data=snap()),0);r.pureplay.feed.event(dict(event='shot.launched',data=launch()),time.monotonic())
        self.assertEqual((r.get()['shotSource'],r.get()['state']),('Pureplay','Detected'))
        r.c['pureplay']=False;self.assertNotIn('shotID',r.get())
        r.pureplay.halted='x';r.retry();self.assertFalse(r.pureplay.halted)

LIE=dict(surface='Rough',slopeUpDownDeg=1.2,slopeLeftRightDeg=-.4,elevationToPinM=-3.048,powerMinPct=85,powerMaxPct=95)
class Floor(unittest.TestCase):
    def setUp(self):
        for p in (patch.object(floor_shots,'target',return_value=90.),patch.object(floor_shots,'monitor_side',return_value='Righty'),
                  patch.object(floor_shots,'panel_layout',return_value=(False,1.))):p.start();self.addCleanup(p.stop)
        self.c=dict(floorStats=True,floorImpact=True,pose=[1.,1.,90.]);self.feed=Feed();self.shot=floor_shots.FloorShot()
        state=snap();state['players'][0]['aimBearingDeg']=10.;state['settings']['conditions'].update(windTowardDeg=100.,greenSpeedStimp=10.5)
        self.push('state.snapshot',0,**dict(state,lie=LIE,readiness=dict(ready=True,playerId=1)))
    def push(self,kind,t=0,**d):self.feed.event(dict(event=kind,data=d),t)
    def draw(self,t,**extra):return floor_shots.shot_svg(dict(self.c,**extra),self.shot.view(self.c,t),None,False)
    def before(self):
        course=floor_shots.before_shot(dict(course=self.feed.info,awaiting=self.feed.awaiting))
        return course and floor_shots.before_svg(dict(self.c,before=dict(course=course,side='Righty',layout=(False,1.))))
    def test_launch_then_result(self):
        self.push('shot.launched',**launch(projected=dict(carryM=150.,apexM=30.)));self.shot.begin(self.c,self.feed.shot,0)
        text=self.draw(1)
        for part in ('CARRY EST. YD','HEIGHT EST. FT','>98<','SPIN RPM'):self.assertIn(part,text)
        self.assertFalse(self.shot.view(self.c,9)['showStats'])
        self.push('shot.club_data',shotId='a',club=CLUB)
        self.push('shot.completed',shotId='a',isPutt=False,carryM=140.,totalM=150.,apexM=27.,offlineM=-9.144,endDistToHoleM=9.144,outcome='Water',penaltyStrokes=1)
        self.shot.update(self.c,self.feed.shot,12);text=self.draw(12.1,negativeHeel=False)
        for part in ('>164.0<','OFFLINE YD LEFT','>10.0<','HEIGHT FT','>89<','TO PIN FT','>30.0<','WATER +1','TOE  +6.5 mm'):self.assertIn(part,text)
        self.assertNotIn('EST.',text)
        self.shot.update(self.c,self.feed.shot,19);self.assertTrue(self.shot.view(self.c,19.9)['showStats']);self.assertFalse(self.shot.view(self.c,20.1)['showStats'])
    def test_quick_putt_keeps_launch_numbers_first(self):
        self.push('shot.initialized',playerId=1,club='Putter',distanceToHoleM=3)
        self.push('shot.launched',**launch(projected=None));self.shot.begin(self.c,self.feed.shot,0)
        self.push('shot.completed',shotId='a',isPutt=True,totalM=3.048,offlineM=.0508,endDistToHoleM=0,outcome='Holed');self.shot.update(self.c,self.feed.shot,1)
        self.assertIn('FACE DEG',self.draw(2));text=self.draw(4.1)
        for part in ('ROLLED FT','>10.0<','OFFLINE IN RIGHT','>2.0<','HOLED'):self.assertIn(part,text)
        self.assertTrue(self.shot.view(self.c,11)['showStats'])
    def test_before_shot(self):
        text=self.before()
        for part in ('TO PIN YD','>109<','PIN DOWN FT','>10<','UPHILL DEG','>1.2<','FALLS RIGHT DEG','>0.4<','WIND MPH','>9<','ROUGH POWER','85-95%'):self.assertIn(part,text)
        # Target is +x (90 degrees), right of it is 180, and a Righty panel is drawn turned by 180.
        self.assertEqual(text.count('rotate(0.0) scale(.75)"><path'),2)
        self.push('lie.changed',**dict(LIE,surface='Green',slopeUpDownDeg=-2.,slopeLeftRightDeg=1.,elevationToPinM=.254,powerMinPct=100,powerMaxPct=100))
        self.push('shot.initialized',playerId=1,club='Putter',distanceToHoleM=3.048);text=self.before()
        for part in ('TO PIN FT','PIN UP IN','DOWNHILL DEG','FALLS LEFT DEG','GREEN STIMP','>10.5<','>GREEN<'):self.assertIn(part,text)
        self.assertNotIn('WIND',text)
    def test_before_shot_only_while_waiting(self):
        self.push('shot.ready_changed',ready=True,playerId=2);self.assertIsNone(self.before())
        self.push('shot.ready_changed',ready=True,playerId=1);self.assertTrue(self.before())
        self.push('shot.launched',**launch());self.assertIsNone(self.before())
    def test_missing_values(self):
        self.push('state.snapshot',**dict(snap('DrivingRange'),lie=None,settings=None,players=[],readiness=dict(ready=True,playerId=1)))
        self.assertFalse(self.before());self.feed.note(lie='A<b',wind='x');self.assertIn('A&lt;B',self.before())
        self.push('shot.launched',**launch());self.push('shot.completed',shotId='a');self.shot.begin(self.c,self.feed.shot,0);self.assertIn('RESULT',self.draw(5))
    def test_element_panel_unchanged(self):
        self.shot.begin(self.c,dict(shotID=1,speed=100.,yards=200.,carry=190.),0);text=self.draw(1)
        self.assertIn('TOTAL YD',text);self.assertIn('CARRY YD',text);self.assertNotIn('HEIGHT',text)

class Window(unittest.TestCase):
    def test_setting_and_status(self):
        import main as m
        app=m.QApplication.instance() or m.QApplication([])
        with patch('main.sgt.Reader') as reader,patch('main.save'):
            c=m.defaults();c['port']=0;w=m.App(c);self.addCleanup(w.close)
            self.assertFalse(c['pureplay']);self.assertFalse(c['floorClubStats'])
            w.inputs['pureplay'].setChecked(True);self.assertTrue(c['pureplay'])
            next(b for b in w.findChildren(m.QPushButton) if b.text()=='Connect to Pureplay').click();reader.return_value.retry.assert_called_once()
            c['sgtCal']=True
            reader.return_value.get.return_value=dict(state='Detected',source='Element',pureplay='Connected, supplying shots',
                course=dict(club='Iron7',lie='Fairway',distance=100,wind=4.),shotSource='Pureplay',shotID='x',shotTime=time.monotonic(),speed=134.,hla=-1.5)
            with patch.object(w.puttCal,'shot') as learn:w.update_sgt(m.clock());learn.assert_not_called()
            self.assertIsNone(w.before(m.clock()));reader.return_value.get.return_value['awaiting']=True;w.update_sgt(m.clock())
            self.assertEqual(w.before(m.clock())['course']['distance'],100)
            w.floorShot.shot=dict(shotID='x');w.floorShot.until=m.clock()+5;self.assertIsNone(w.before(m.clock()))
            w.floorShot.reset();c['floorBefore']=False;self.assertIsNone(w.before(m.clock()))
            for text in ('supplying shots','Iron7  /  Fairway','109 yd to hole','wind 9 mph'):self.assertIn(text,w.sgtInfo.text())
if __name__=='__main__':unittest.main()
