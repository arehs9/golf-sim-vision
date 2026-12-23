import unittest
from unittest.mock import patch
import main as m
from steady import zone
from urllib.request import urlopen
import json

class TestTee(unittest.TestCase):
    def test_fractional_peak(self):
        x=m.np.arange(-2,3)
        self.assertAlmostEqual(m.refine_peak(.95-.01*(x-.32)**2),.32)
        self.assertEqual(m.refine_peak([1,1,1]),0)

    @patch("main.save")
    @patch("main.sgt.Reader")
    def test_play_alignment(self,reader,save):
        app=m.QApplication.instance() or m.QApplication([])
        c=m.defaults()
        c.update(port=0,pose=[23.,25.,87.4],refs=[{}],aimSet=True,
                 target=[[0,0],[10,0]],sgtGate=True,followBall=True,putt='Monitor',
                 zoneX=-20,zoneY=3,zoneCorners=[[-3,-4],[3,-4],[3,4],[-3,4]])
        w=m.App(c)
        try:
            w.steady.ball=[19.,5.]
            w.steady.ring=[19.4,5.]
            w.sgtState='Detected'
            for x in (6.82,24.61,42.90):
                c['pose'][0]=x
                cfg=w.floor_config()
                paths=dict(m.geometry(cfg))
                m.np.testing.assert_allclose(paths['Putting'][0],w.steady.ring)
                self.assertAlmostEqual(m.angle(paths['Putting'][1]-paths['Putting'][0]),87.4)
                m.np.testing.assert_allclose(paths['Zone'][:4],zone(cfg),atol=1e-5)
            w.sgtState='Find Ball'
            self.assertIsNone(w.floor_config()['activeBall'])
            w.steady.ball=w.steady.ring=None
            c['pose']=[24.,-4.,-89.]
            held=dict(m.geometry(w.floor_config()))
            self.assertEqual(m.monitor_side(c),'Lefty')
            self.assertNotIn('Ball',held)
            for key in ('Putting','Backstroke'):
                m.np.testing.assert_allclose(held[key],paths[key])
            w.sgtState='Detected'
            m.np.testing.assert_allclose(dict(m.geometry(w.floor_config()))['Putting'],paths['Putting'])
            w.steady.ball=w.steady.ring=[27.,16.]
            moved=dict(m.geometry(w.floor_config()))
            m.np.testing.assert_allclose(moved['Putting'][0],[27.,16.])
            self.assertAlmostEqual(m.angle(moved['Putting'][1]-moved['Putting'][0]),91.)
        finally:w.close()

    @patch("main.save")
    @patch("main.sgt.Reader")
    def test_reset_keeps_mapping(self,reader,save):
        app=m.QApplication.instance() or m.QApplication([])
        c=m.defaults()
        c.update(port=0,pose=[22.,10.,0.],refs=[{}],zoneCorners=[[-1,-1],[1,-1],[1,1],[-1,1]],
                 H=m.mapping(m.rect(1280,720),m.rect(64,36)),aimSet=True,lock=True,tracking=False)
        w=m.App(c)
        try:
            w.cam.running=True;w.cam.frame=m.synthetic();w.cam.t=m.clock()
            w.steady.ball=[22,10]
            old=w.version
            w.act("tee/reset")
            self.assertFalse(w.tee_error)
            self.assertIsNone(w.steady.ball)
            self.assertTrue(w.reacquire)
            self.assertTrue(c["tracking"])
            self.assertFalse(c["lock"])
            w.accept((old,[60.,12.,22.],.99,50))
            self.assertEqual(c["pose"],[22.,10.,0.])
            p=[22.03,10.01,.02]
            for _ in range(3):w.accept((w.version,p,.95,20))
            self.assertTrue(w.reacquire)
            w.accept((w.version,p,.95,20))
            self.assertFalse(w.reacquire)
            m.np.testing.assert_allclose(c["pose"],p,atol=1e-10)
            for angle in (86.,87.,85.):
                w.accept((w.version,[31.,14.,angle],.94,30))
            self.assertEqual(c["pose"],[31.,14.,86.])
            for angle in (85.,84.,85.,85.,84.):
                w.accept((w.version,[31.,14.,angle],.87,30))
            self.assertEqual(c["pose"],[31.,14.,86.])
            w.accept((w.version,[41.,17.,90.],.5,30))
            self.assertEqual(c["pose"],[31.,14.,86.])
            w.act("tee/stop")
            self.assertFalse(w.cam.running)
            self.assertFalse(w.projector.isVisible())
            url=f'http://127.0.0.1:{w.server.server_port}/'
            self.assertEqual(urlopen(url+'floor.svg').read(),b'')
            self.assertFalse(json.load(urlopen(url+'api/tee/status'))['running'])
            self.assertEqual(len(c['zoneCorners']),4)
        finally:
            w.close()
