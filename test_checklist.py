import unittest
from unittest.mock import patch
import main as m

class Checklist(unittest.TestCase):
    @patch('main.save')
    def test_steps(self,save):
        app=m.QApplication.instance() or m.QApplication([])
        c=m.defaults()
        c['port']=0
        w=m.App(c)
        try:
            def check(n):
                w.ready()
                self.assertEqual(w.stage,n)
            check(0)
            w.cam.running=True
            w.cam.frame=m.synthetic()
            w.cam.t=m.clock()
            check(1)
            c['H']=m.mapping(m.rect(1280,720),m.rect(48,24))
            check(2)
            c['P']=m.mapping(m.rect(48,24),m.rect(1920,1080))
            check(3)
            w.next_step()
            self.assertIn('1 of 2',w.guide.text())
            w.points.append([500,400])
            w.ready()
            self.assertIn('2 of 2',w.guide.text())
            w.pattern('')
            c['aimSet']=True
            check(4)
            for key in ['width','length','height','matWidth','matLength']:
                self.assertIn(key,w.inputs)
            c['refs']=[{}]
            check(5)
            w.ball_step()
            self.assertTrue(w.learning)
            for pt in [[400,100],[700,100],[700,300],[400,300]]:
                w.take_ball(pt)
            check(6)
            w.next_step()
            w.track='Match 93%'
            check(7)
            w.track='Uncertain'
            check(6)
            w.stop()
            check(0)
        finally:
            w.close()

if __name__=='__main__':unittest.main()
