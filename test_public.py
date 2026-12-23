"""What a new user in a different room relies on. Everything is simulated."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import main as m,auto_floor,settings,server,welcome,simple
import test_simple
np=m.np;cv=m.cv

def room(center=(640,560),turn=0,scale=1.,shade=30,floor=95,extra=()):
    """An overhead view of a rectangular monitor beside a mat."""
    f=np.full((720,1280,3),floor,np.uint8);cv.rectangle(f,(400,230),(880,470),(60,110,60),-1)
    f=cv.add(f,np.random.default_rng(3).integers(0,7,f.shape,np.uint8))
    p=np.float32([[32,-18],[32,18],[-32,18],[-32,-18]])*scale
    q=p@m.rotation(turn)+center
    cv.fillConvexPoly(f,np.int32(np.round(q)),(shade,)*3,cv.LINE_AA)
    # Uneven details, so front and back differ.
    for a,b,r,v in [(20,8,5,85),(-18,-6,4,8),(2,3,3,70)]:cv.circle(f,tuple(int(x) for x in np.round(np.float32([a,b])*scale@m.rotation(turn)+center)),round(r*scale),(v,)*3,-1,cv.LINE_AA)
    for x,y in extra:cv.circle(f,(x,y),8,(245,)*3,-1,cv.LINE_AA)
    return f,q
def profile(**k):
    c=settings.fresh();pts=[[400,230],[880,230],[880,470],[400,470]]
    c.update(H=m.mapping(pts,m.rect(48,24)),shape=[1280,720],floorPoints=pts,target=[[24,12],[48,12]],aimSet=True,**k);return c

class Monitor(unittest.TestCase):
    def learn(self,**k):
        f,p=room(**k);c=profile();seed,q=m.learn_element(c,f,p);c.update(elementTemplate=json.loads(json.dumps(seed)),refs=[dict(element=True)]);return c,p
    def near(self,c,f,p,tol=2.5):
        found,score=m.find_element(c,f);self.assertIsNotNone(found,score);np.testing.assert_allclose(found,p,atol=tol)
    def test_learned_monitor_is_followed(self):
        for scale in (.7,1.,1.6):
            c,p=self.learn(scale=scale);self.near(c,room(scale=scale)[0],p)
            f,q=room(center=(700,575),turn=4,scale=scale,extra=[(500,520)]);self.near(c,f,q)
    def test_other_side_turned_around(self):
        c,_=self.learn();f,q=room(center=(640,130),turn=180);self.near(c,f,q)
        self.assertAlmostEqual(abs(m.wrap(m.pose(c,m.find_element(c,f)[0])[2]-m.target(c))),180,delta=3)
    def test_learned_on_the_left_works_on_the_right(self):
        f,p=room(center=(640,130),turn=180);c=profile();seed,_=m.learn_element(c,f,np.roll(p,2,axis=0));c.update(elementTemplate=seed,refs=[dict(element=True)])
        g,q=room();self.near(c,g,q)
    def test_brighter_monitor(self):
        c,p=self.learn(shade=110,floor=190);self.near(c,room(shade=110,floor=190)[0],p)
    def test_missing_monitor_is_not_invented(self):
        c,_=self.learn();f=np.full((720,1280,3),95,np.uint8);cv.rectangle(f,(400,230),(880,470),(60,110,60),-1)
        self.assertIsNone(m.find_element(c,f)[0])
    def test_poor_marks_are_refused(self):
        c=profile();blank=np.full((720,1280,3),95,np.uint8);_,p=room()
        for f,q in [(blank,p),(room(center=(640,350))[0],p-[0,210]),(room(center=(640,700))[0],p+[0,140])]:
            with self.assertRaises(ValueError):m.learn_element(c,f,q)

class Grid(unittest.TestCase):
    def view(self,scale,turn,shift=(0,0),w=1280,h=720):
        """The projected dots as an overhead camera sees them, with slight keystone."""
        a=np.radians(turn);k=scale;center=np.array([w/2,h/2])+shift
        A=np.array([[k*np.cos(a),-k*np.sin(a),0],[k*np.sin(a),k*np.cos(a),0],[1.5e-5,8e-6,1]]);T=np.array([[1,0,-960],[0,1,-540],[0,0,1]],float);U=np.array([[1,0,center[0]],[0,1,center[1]],[0,0,1]],float)
        G=U@A@T;seen=cv.warpPerspective(auto_floor.pattern(),G,(w,h),flags=cv.INTER_AREA)
        return G,np.uint8(seen*.55)
    def test_sizes_and_quarter_turns(self):
        for w,h,scale,turn in [(1280,720,.6,0),(1280,720,.62,180),(1280,720,.36,90),(1280,720,.36,270),(1280,720,.45,3),(1920,1080,.95,0),(1920,1080,.9,180)]:
            with self.subTest(size=(w,h),scale=scale,turn=turn):
                G,seen=self.view(scale,turn,w=w,h=h);c=profile();x,y=w/2,h/2;sx,sy=300*scale,150*scale
                c['floorPoints']=[[x-sx,y-sy],[x+sx,y-sy],[x+sx,y+sy],[x-sx,y+sy]];c['H']=m.mapping(c['floorPoints'],m.rect(48,24));c['shape']=[w,h]
                cam,proj,P=auto_floor.register(c,seen)[:3]
                want=m.transform(np.linalg.inv(G),c['floorPoints']);got=m.transform(P,m.rect(48,24))
                self.assertLess(np.max(np.linalg.norm(got-want,axis=1)),8)
    def test_empty_floor_is_refused(self):
        with self.assertRaises(ValueError):auto_floor.register(profile(),np.zeros((720,1280,3),np.uint8))

class Start(unittest.TestCase):
    make=test_simple.Simple.make
    def test_new_and_existing_profiles(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'profile.json';new=settings.load(p);self.assertTrue(new['welcome'] and new['tracking']);self.assertNotIn('H',new)
            for k in ('pureplay','clubAuto'):self.assertFalse(new.get(k))
            p.write_text(json.dumps(dict(source='Demo',interval=5.)));old=settings.load(p);self.assertNotIn('welcome',old);self.assertEqual(old['interval'],5.);self.assertFalse(old['tracking'])
    def ask(self,ready=True):
        w=self.make(ready);c=w.c
        with patch.object(welcome,'cameras',return_value={'Overhead':0}):q=welcome.Welcome(w)
        q.timer.stop();self.addCleanup(q.deleteLater);return w,c,q
    def test_answers_are_saved(self):
        w,c,q=self.ask();self.assertFalse(q.boxes['clubAuto'].isChecked() or q.boxes['pureplay'].isChecked())
        self.assertFalse(q.boxes['clubAuto'].isEnabled());q.boxes['pureplay'].setChecked(True);self.assertTrue(q.boxes['clubAuto'].isEnabled());q.boxes['clubAuto'].setChecked(True)
        q.boxes['numbers'].setChecked(False);q.looks['Minimal'].setChecked(True);q.floor.addItem('Projector X');q.floor.setCurrentText('Projector X')
        with patch.object(w.reader,'start',create=True),patch.object(m,'save'):q.done_with(q.DialogCode.Accepted)
        self.assertTrue(c['pureplay'] and c['clubAuto'] and c['sgtGate']);self.assertFalse(c['welcome'] or c['floorStats']);self.assertEqual(c['floorDisplay'],'Projector X')
        self.assertEqual(w.screens.match(),'Minimal')
    def test_club_switch_needs_pureplay_and_sgt(self):
        w,c,q=self.ask();q.boxes['pureplay'].setChecked(True);q.boxes['clubAuto'].setChecked(True);q.boxes['sgt'].setChecked(False)
        self.assertFalse(q.boxes['clubAuto'].isChecked() or q.boxes['clubAuto'].isEnabled())
    def test_skip_changes_nothing(self):
        w,c,q=self.ask();before={k:v for k,v in c.items() if k!='welcome'};before=json.dumps(before,default=str)
        with patch.object(m,'save'):q.done_with(q.DialogCode.Rejected)
        self.assertEqual(json.dumps({k:v for k,v in c.items() if k!='welcome'},default=str),before);self.assertFalse(c['welcome'])
    def test_pages(self):
        w,c,q=self.ask(ready=False)
        for i in range(4):q.forward();self.assertEqual(q.stack.currentIndex(),i+1)
        self.assertEqual(q.next.text(),'Start setup');q.turn('Bottom');self.assertEqual(int(c['rotate']),270)
    def test_declining_keeps_the_picture(self):
        w,c,q=self.ask()
        with patch.object(w,'confirm_clear',return_value=False):q.turn('Bottom')
        self.assertEqual(int(c['rotate']),0);self.assertIn('unchanged',q.ask.text());self.assertIn('P',c)
    def test_busy_port_moves(self):
        class W:pass
        a=server.serve(W(),0);b=server.serve(W(),a.server_port)
        try:self.assertNotEqual(a.server_port,b.server_port)
        finally:a.shutdown();b.shutdown();a.server_close();b.server_close()
if __name__=='__main__':unittest.main()
