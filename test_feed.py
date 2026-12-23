import unittest,sgt,time
from steady import PositionMap
import numpy as np
class TestFeed(unittest.TestCase):
    def test_events(self):
        f=sgt.Feed();t=time.monotonic()
        web=dict(state='Detected',clubData=True,number=3)
        def publish(k,v):
            f.event(dict(event=k,message=v),t)
            return f.merge(web,t)
        self.assertEqual(publish('appStatus','FindBall')['state'],'Find Ball')
        p=dict(x=243,distance=43)
        self.assertIsNone(publish('ballPositions',[p,p])['point'])
        publish('ballPositions',[p])
        self.assertEqual(publish('appStatus','DetectingShot')['point'],(t,243,43))
        self.assertIsNone(f.merge(web,t+3)['point'])
        self.assertIsNone(publish('appStatus','PerformingCalculations')['point'])
        shot=dict(shotID='1',ballSpeed=44.43,hla=5.92,totalDistance=43.89,isSuccess=True,clubIsSuccess=False)
        d=publish('shot',shot)
        self.assertTrue(d['clubData'])
        self.assertAlmostEqual(d['feet'],131.67)
        session=sgt.Session()
        self.assertTrue(session.update(d,dict(sgtShots=True),t))
        self.assertFalse(session.update(publish('shot',shot),{},t+.1))
        f.reset()
        self.assertEqual(f.merge(web,t)['source'],'Chrome')
        self.assertFalse(session.update(dict(web,number=4),{},t+.3))
    def test_depth_adjusted(self):
        m=PositionMap()
        rows=[[333.32498,61.83679,-25.03485,0.97696],[335.5687,52.43404,-21.35647,0.74704],[321.7587,43.12883,-17.65779,1.00592],[279.33368,62.22015,-25.16842,3.23116],[282.93845,52.23243,-21.31838,2.56001],[272.24008,42.84582,-17.50219,2.40536],[216.21173,62.61876,-25.32641,5.88462],[233.40234,52.16619,-21.28733,4.25739],[247.58328,42.92979,-17.57774,3.13241]]
        c=dict(pose=[0,0,0],target=[[0,0],[0,-1]],clubData=True,elementPositions={'Righty:on':rows})
        q=m.estimate(c,(100,283,52))
        self.assertIn('Depth adjusted',m.note)
        np.testing.assert_allclose(q,[-21.25,2.56],atol=.12)
        self.assertIsNone(m.estimate(c,(101,283,80)))
        rows[0][3]+=3
        self.assertIsNone(m.estimate(c,(102,283,52)))
    def test_positions(self):
        m=PositionMap();c=dict(pose=[0,0,0],target=[[0,0],[0,-1]],clubData=True)
        for i,(x,y) in enumerate([(0,0),(0,3),(0,6),(4,0),(4,3),(4,6),(2,2)]):
            m.learn(c,(i,300+10*x,40+2*y),[x,y])
        p=(9,320,46)
        np.testing.assert_allclose(m.choose(c,p,[[3,6],[2,3]]),[2,3])
        self.assertIsNone(m.choose(c,p,[[2,3],[2,3.1]]))
        self.assertIsNone(m.estimate(c,(9,400,46)))
        self.assertIsNone(m.estimate(dict(c,clubData=False),p))
        c['pose']=[2,1,90]
        np.testing.assert_allclose(m.estimate(c,p),[-1,3],atol=.001)
