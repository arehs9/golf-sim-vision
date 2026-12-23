"""Automatic Club Data against a pretend Element. The real one is never contacted."""
import json,threading,unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
import main as m,test_simple
from club_data import Device,Switch,FIELD
from pureplay import Feed

class Element:
    """The settings request SGT's own page uses."""
    def __init__(self,on=True,keep=True):
        self.data={FIELD:on,'computer_address':'192.0.2.4','user_calibration_hla':1.5,'id':1};self.posts=[];outer=self
        class H(BaseHTTPRequestHandler):
            def log_message(self,*a):pass
            def reply(self):
                body=json.dumps(outer.data).encode();self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
            def do_GET(self):self.reply()
            def do_POST(self):
                got=json.loads(self.rfile.read(int(self.headers['Content-Length'])));outer.posts.append(got)
                if keep:outer.data=got
                self.reply()
        self.server=ThreadingHTTPServer(('127.0.0.1',0),H);threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.device=Device(f'http://127.0.0.1:{self.server.server_port}/')

class Memory:
    def __init__(self,on):self.on=on;self.writes=[];self.fail=False
    def get(self):
        if self.fail:raise OSError
        return self.on
    def set(self,v):
        if self.fail:raise OSError
        self.on=v;self.writes.append(v)

class ClubData(unittest.TestCase):
    def setup(self,on=True,**snap):
        self.c=dict(clubAuto=True,pureplay=True);self.feed=Feed();self.el=NS(state='Find Ball',shot={});self.dev=Memory(on);self.t=100.
        self.sw=Switch(self.c,self.el,self.feed,self.dev);self.push('state.snapshot',**dict(dict(session=dict(mode='Round'),launchMonitor=dict(connected=True),
            players=[dict(playerId=1,isLocal=True,club='Driver'),dict(playerId=2,isLocal=False)],turn=dict(activeShooterId=1),hole=dict(number=1),lie=dict(surface='Tee')),**snap))
    def push(self,kind,**d):self.feed.event(dict(event=kind,data=d),self.t)
    def go(self,seconds=2.):
        for _ in range(int(seconds/.25)):self.t+=.25;self.sw.step(self.t)
    def next(self,lie,club,player=1,hole=1):
        self.push('shot.initialized',playerId=player,club=club,holeNumber=hole);self.push('lie.changed',surface=lie);self.go()
    def test_device_changes_one_field(self):
        e=Element();self.addCleanup(e.server.shutdown);before=dict(e.data);self.assertIs(e.device.get(),True);e.device.set(True);self.assertEqual(e.posts,[])
        e.device.set(False);self.assertEqual(e.posts,[dict(before,**{FIELD:False})]);self.assertIs(e.device.get(),False)
        e.data={'other':1}
        with self.assertRaises(ValueError):e.device.set(True)
        self.assertEqual(len(e.posts),1)
        e=Element(keep=False);self.addCleanup(e.server.shutdown)
        with self.assertRaises(ValueError):e.device.set(False)
    def test_round(self):
        self.setup();self.go();self.assertEqual(self.dev.writes,[]);self.next('Green','Putter');self.assertEqual(self.dev.writes,[False]);self.assertEqual(self.sw.status,'Off for putting')
        self.next('Green','Putter');self.next('Tee','Driver',hole=2);self.assertEqual(self.dev.writes,[False,True])
        self.next('Fringe','Putter',hole=2);self.assertEqual(self.dev.writes[-1],False);self.next('Fringe','SandWedge',hole=2);self.assertEqual(self.dev.writes[-1],True)
    def test_never_during_a_shot(self):
        self.setup();self.go();self.push('shot.launched',shotId='a',playerId=1,measured=dict(ballSpeedMs=60.));self.el.shot=dict(shotTime=self.t);self.el.state='Calculating'
        self.push('lie.changed',surface='Green');self.go(4);self.assertEqual(self.dev.writes,[])
        self.push('shot.completed',shotId='a');self.go(1);self.assertEqual(self.dev.writes,[])
        self.el.state='Find Ball';self.go(1);self.assertEqual(self.dev.writes,[False])
        self.el.shot=dict(shotTime=self.t);self.push('lie.changed',surface='Rough');self.go(2);self.assertEqual(self.dev.writes,[False]);self.go(2);self.assertEqual(self.dev.writes,[False,True])
    def test_waiting_ball_is_left_alone(self):
        self.setup();self.sw.paused=True;self.el.state='Detected';self.next('Green','Putter');self.go(12);self.assertEqual(self.dev.writes,[])
        self.sw.paused=False;self.go();self.assertEqual(self.dev.writes,[]);self.assertIn('Lift',self.sw.status);self.el.state='Find Ball';self.go();self.assertEqual(self.dev.writes,[False])
    def test_ball_already_down_when_the_turn_starts(self):
        self.setup();self.el.state='Detected';self.next('Green','Putter');self.assertEqual(self.dev.writes,[False])
    def test_player_choice_wins_until_next_hole(self):
        self.setup();self.next('Green','Putter');self.dev.on=True;self.go(3);self.next('Green','Putter');self.assertEqual(self.dev.writes,[False]);self.assertIn('You changed it',self.sw.status);self.assertIsNone(self.sw.mine)
        self.next('Tee','Driver',hole=2);self.next('Green','Putter',hole=2);self.assertEqual(self.dev.writes,[False,False])
    def test_setting_comes_back(self):
        for how in ('ended','option','close'):
            with self.subTest(how):
                self.setup(on=False);self.go();self.assertEqual(self.dev.writes,[True])
                if how=='ended':self.push('context.invalidated',reason='ended');self.go(5);self.assertEqual(self.dev.writes,[True]);self.go(5)
                elif how=='option':self.c['clubAuto']=False;self.go(1)
                else:self.sw.close()
                self.assertEqual(self.dev.writes,[True,False]);self.assertIsNone(self.sw.original)
        self.setup(on=False);self.go();self.dev.on=False;self.go();self.dev.on=True;self.go();self.sw.close();self.assertEqual(self.dev.writes,[True])
    def test_short_drop_is_not_the_end(self):
        self.setup(on=False);self.go();ready=self.feed.mode;self.feed.mode=None;self.go(4);self.feed.mode=ready;self.go(4);self.assertEqual(self.dev.writes,[True])
    def test_other_pc_and_off_and_unreachable(self):
        self.setup();self.next('Green','Putter',player=2);self.assertEqual(self.dev.writes,[])
        self.setup();self.c['clubAuto']=False;self.next('Green','Putter');self.assertEqual(self.dev.writes,[]);self.assertIs(self.sw.value,True)
        self.setup();self.go();self.dev.fail=True;self.next('Green','Putter');self.assertEqual(self.dev.writes,[]);self.assertIn('Could not',self.sw.status)
        self.go(6);self.assertIsNone(self.sw.value);self.dev.fail=False;self.go(6);self.assertEqual(self.dev.writes,[False])
    def test_lost_answer_is_not_the_player(self):
        self.setup();self.go();real=self.dev.set
        def lost(v):real(v);raise OSError
        self.dev.set=lost;self.next('Green','Putter');self.go();self.assertFalse(self.sw.manual);self.assertIs(self.sw.mine,False);self.assertEqual(self.dev.writes,[False])
    def test_reader_prefers_the_element(self):
        import importlib.util,sys,time
        spec=importlib.util.spec_from_file_location('real_sgt',sys.modules['sgt'].__file__);real=importlib.util.module_from_spec(spec);spec.loader.exec_module(real)
        with patch.object(threading.Thread,'start'):r=real.Reader(dict())
        r.latest=(time.monotonic(),dict(state='Detected',clubData=True));self.assertIs(r.get()['clubData'],True)
        r.club.value=False;self.assertIs(r.get()['clubData'],False);r.club.device=Mock();r.close();r.club.device.set.assert_not_called()
class Screen(unittest.TestCase):
    make=test_simple.Simple.make;play=test_simple.Simple.play
    def test_option(self):
        w=self.make();self.s.go('data');self.assertTrue(self.s.auto.isHidden());self.assertFalse(self.c['clubAuto']);self.s.sources['pureplay'].click()
        self.assertFalse(self.s.auto.isHidden());self.s.auto.click();self.assertTrue(self.c['clubAuto']);w.feedData=dict(clubNote='Off for putting');self.s.refresh();self.assertIn('Off for putting',self.s.auto_note.text())
    def test_own_switch_keeps_result(self):
        w=self.make();self.c['clubData']=True
        with patch.object(w.floorShot,'reset') as reset:
            w.sync_club(dict(clubData=False,clubAuto=False));reset.assert_not_called();self.assertIs(self.c['clubData'],False)
            w.sync_club(dict(clubData=True,clubAuto=None));reset.assert_called_once()
        w.learning=True;w.update_all();self.assertTrue(w.reader.club.paused);w.learning=False;w.update_all();self.assertFalse(w.reader.club.paused)
if __name__=='__main__':unittest.main()
