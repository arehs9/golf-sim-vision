import unittest,time
from unittest.mock import patch,Mock
import numpy as np
import main as m,sgt
from floor_shots import FloorShot,OPTIONS,shot_paths,shot_svg
class Shots(unittest.TestCase):
    def setUp(self):
        self.c=m.defaults()
        self.c.update({k:True for k in OPTIONS})
        self.c.update(pose=[22,27,85],target=[[0,0],[20,0]],aimSet=True)
    def test_lines(self):
        for heading in (85,-95):
            self.c['pose'][2]=heading
            for hla in (-4,0,6):
                f=FloorShot();f.capture(self.c,[14.,8.],1)
                f.begin(self.c,dict(hla=hla,clubPath=-2),1.5)
                s=f.view(self.c,2)
                paths=dict(shot_paths(self.c,s))
                np.testing.assert_allclose(paths['launch'][0],[14,8])
                self.assertAlmostEqual(m.angle(np.diff(paths['launch'],axis=0)[0]),90+hla)
                self.assertAlmostEqual(m.angle(np.diff(paths['path'],axis=0)[0]),88)
                text=shot_svg(self.c,s,np.eye(3),False)
                self.assertIn('#ff2020',text);self.assertIn('shot-path',text)
                self.assertIn('shot-stats',text)
                self.assertFalse(f.view(self.c,10)['showStats'])
                self.assertIn('launch',dict(shot_paths(self.c,f.view(self.c,10))))
                self.assertEqual(shot_svg(dict(self.c,floorLaunch=False,floorPath=False),f.view(self.c,10),np.eye(3),False),'')
                f.capture(self.c,[21,8],11);self.assertIsNone(f.view(self.c,11))
    def test_late_path(self):
        feed=sgt.Feed()
        feed.event(dict(event='shot',message=dict(shotID='17',isSuccess=True,hla=3)),1)
        f=FloorShot();f.capture(self.c,[10.,5.],.5);f.begin(self.c,feed.snapshot,1)
        feed.event(dict(event='updateShotClubData',message=dict(shotID='16',clubIsSuccess=True,clubPath=2)),2)
        self.assertNotIn('clubPath',feed.snapshot)
        feed.event(dict(event='updateShotClubData',message=dict(clubIsSuccess=True,clubPath=-1)),2)
        f.update(self.c,feed.snapshot,2)
        self.assertEqual(f.shot['clubPath'],-1)
        self.assertEqual(feed.sequence,1)
    def test_missing_data(self):
        feed=sgt.Feed();feed.event(dict(event='appStatus',message='PerformingCalculations'),1)
        feed.event(dict(event='shot',message=dict(shotID='123',isSuccess=True,clubIsSuccess=False,clubPath=0,hla=2)),2)
        self.assertNotIn('clubPath',feed.snapshot)
        f=FloorShot();f.begin(self.c,feed.snapshot,3)
        self.assertEqual(list(shot_paths(self.c,f.shot)),[])
        self.assertNotIn('shot-stats',shot_svg(self.c,f.view(dict(self.c,floorStats=False),3),np.eye(3),False))
        self.assertNotIn('shot-impact',shot_svg(self.c,f.view(self.c,3),np.eye(3),False))
    def test_opposite_end(self):
        from floor_shots import panel
        for y,a in [(29,90),(-5,-90)]:
            for x in (5,23,25,32,44):
                c=dict(self.c,pose=[x,y,a],matWidth=48,width=4,length=7,
                       P=[[23,0,125],[0,23,220],[0,0,1]])
                f=FloorShot();f.begin(c,{},0)
                panels=[panel(f.shot,k) for k in (False,True)]
                for left,top,scale in panels:
                    if x>24:self.assertLess(left+460*scale,125+23*(x-3.5))
                    else:self.assertGreater(left,125+23*(x+3.5))
                self.assertGreater(abs(panels[0][0]-panels[1][0]),460*scale)
    def test_impact(self):
        for a in (90,-90):
            self.c['pose'][2]=a
            f=FloorShot();f.begin(self.c,dict(shotID='1'),0)
            def draw(t=2,**kwargs):
                c=dict(self.c,**kwargs)
                return shot_svg(c,f.view(c,t),np.eye(3),False)
            f.update(self.c,dict(shotID='2',clubImpact=1),1)
            self.assertNotIn('shot-impact',draw())
            for value,label in [(-8,'HEEL  -8.0'),(0,'CENTER  +0.0'),(6,'TOE  +6.0')]:
                f.update(self.c,dict(shotID='1',clubImpact=value),1)
                self.assertIn(label,draw())
            self.assertIn('HEEL  +6.0',draw(negativeHeel=False))
            y=744 if f.shot['side']=='Righty' else 48
            self.assertIn(f'translate(920 {y})',draw())
            self.assertIn(f'translate(1410 {y})',draw())
            self.assertNotIn('shot-impact',draw(floorImpact=False))
            self.assertNotIn('shot-impact',draw(8))
            f.update(self.c,dict(shotID='1',clubValid=False),2)
            self.assertNotIn('shot-impact',draw())
    @patch('main.save')
    @patch('main.sgt.Reader')
    def test_controls_and_shot(self,reader,save):
        app=m.QApplication.instance() or m.QApplication([])
        c=self.c;c.update(port=0,sgtGate=True,quickBall=True,followBall=True,refs=[{}],
            zoneCorners=[[-4,-3],[4,-3],[4,3],[-4,3]],H=np.eye(3).tolist(),P=np.eye(3).tolist())
        w=m.App(c)
        try:
            w.cam.running=True
            for key in OPTIONS:
                w.inputs[key].click();self.assertFalse(c[key])
                w.inputs[key].click();self.assertTrue(c[key])
            w.sgtState='Detected';w.steady.ring=[22,7]
            reader.return_value.get.return_value=dict(state='Calculating',source='Element')
            w.update_sgt(m.clock())
            data=dict(state='Find Ball',source='Element',shotID='123',shotTime=time.monotonic(),hla=4.,clubPath=0.,feet=90)
            reader.return_value.get.return_value=data
            w.update_sgt(m.clock())
            self.assertEqual(w.floorShot.shot['origin'],[22,7])
            self.assertIn('shot-launch',w.graphic);self.assertIn('shot-stats',w.graphic)
            self.assertIn('shot-path',w.graphic)
            w.inputs['floorLaunch'].click();self.assertNotIn('shot-launch',w.graphic)
            self.assertIn('shot-path',w.graphic)
            w.stop();self.assertIsNone(w.floorShot.shot)
        finally:w.close()
