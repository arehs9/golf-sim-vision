"""Marking, adjusting and mapping. The camera and projector are simulated."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QPointF
import main as m,calibrate
from steady import zone
import test_simple
np=m.np;cv=m.cv

class Event:
    def __init__(self,p,button=m.Qt.LeftButton):self.p=QPointF(*p);self.b=button
    def position(self):return self.p
    def button(self):return self.b

class Calibrate(unittest.TestCase):
    make=test_simple.Simple.make;play=test_simple.Simple.play
    def ready(self,**k):
        w=self.make();self.c.update(k);self.play()
        w.reader.get.return_value=dict(state='Detected',clubData=self.c.get('clubData'));return w
    def at(self,p,button=m.Qt.LeftButton):
        """A mouse event over picture pixel p."""
        h,w=(self.w.frozen if self.w.job else self.w.cam.frame).shape[:2];l=self.w.preview;s=min(l.width()/w,l.height()/h)
        return Event(((p[0]-w/2)*s+l.width()/2,(p[1]-h/2)*s+l.height()/2),button)
    def pull(self,a,b):self.w.click(self.at(a));self.w.drag(self.at(b));self.w.drop(self.at(b))
    def test_one_corner_moves_and_three_stay(self):
        w=self.ready(clubData=True);before=zone(self.c).copy();w.edit_zone();e=w.zone_edit
        self.assertTrue(w.learning and not w.bar.isHidden());self.assertIn('>4</text>',w.graphic)
        start=e.points.copy();w.zone_pick(2);w.zone_nudge(1,0);w.zone_nudge(0,1)
        np.testing.assert_allclose(e.points[2],start[2]+.25);np.testing.assert_allclose(e.points[[0,1,3]],start[[0,1,3]])
        np.testing.assert_allclose(zone(self.c),before);want=e.points.copy();w.bar.save.click()
        self.assertFalse(w.learning or w.zone_edit);self.assertEqual(list(self.c['hittingZones']),['Righty:on'])
        np.testing.assert_allclose(zone(self.c),want,atol=1e-3);self.assertTrue(w.bar.isHidden())
    def test_drag_undo_cancel(self):
        w=self.ready();before=zone(self.c).copy();w.edit_zone();e=w.zone_edit;p=e.pixels();start=e.points.copy()
        self.pull(p[3],p[3]+[-20,15]);self.assertEqual(e.pick,3)
        np.testing.assert_allclose(e.pixels()[3],p[3]+[-20,15],atol=1);np.testing.assert_allclose(e.points[:3],start[:3])
        w.click(self.at(p[0]));w.drop(self.at(p[0]));self.assertEqual(len(e.history),1)
        w.bar.undo.click();np.testing.assert_allclose(e.points,start);self.assertFalse(w.bar.undo.isEnabled())
        self.pull(p[1],p[3]);self.assertTrue(calibrate.convex(e.points))
        w.bar.cancel.click();np.testing.assert_allclose(zone(self.c),before);self.assertFalse(w.learning)
    def test_corner_follows_ball(self):
        w=self.ready();w.edit_zone();e=w.zone_edit;target=e.points[0]+[-.8,-.6]
        px=m.transform(np.linalg.inv(self.c['H']),[target])[0];r=.84*1280/48
        def look(ms,fn):
            self.assertNotIn('circle',w.graphic);self.assertFalse(w.bar.save.isEnabled())
            w.cam.frame=np.zeros((720,1280,3),np.uint8);cv.circle(w.cam.frame,tuple(int(v) for v in np.round(px)),round(r),(255,)*3,-1);w.cam.t=m.clock()+.5;fn()
        with patch.object(m.QTimer,'singleShot',side_effect=look):w.zone_pick(0);w.bar.ball.click()
        np.testing.assert_allclose(e.points[0],target,atol=.25);self.assertIn('circle',w.graphic)
        def dark(ms,fn):w.cam.frame=np.zeros((720,1280,3),np.uint8);w.cam.t=m.clock()+.5;fn()
        kept=e.points.copy()
        with patch.object(m.QTimer,'singleShot',side_effect=dark):w.bar.ball.click()
        np.testing.assert_allclose(e.points,kept);self.assertIn('No single',w.note.text())
    def test_edit_refused_or_dropped_when_unsafe(self):
        w=self.ready(clubData=True);w.track='Uncertain'
        with self.assertRaises(ValueError):w.edit_zone()
        w.track='Match 95%';w.edit_zone();w.sync_club(dict(clubData=False));self.assertFalse(w.zone_edit or w.learning);self.assertNotIn('hittingZones',self.c)
        w.edit_zone();w.stop();self.assertFalse(w.zone_edit)
    def test_mirrored_corners_numbered_from_top_left(self):
        for shape in ([[3,4],[-3,4],[-3,-4],[3,-4]],[[-3,4],[-3,-4],[3,-4],[3,4]]):
            np.testing.assert_array_equal(np.array(shape)[calibrate.clockwise(shape)],[[-3,-4],[3,-4],[3,4],[-3,4]])
    def test_direction_adjusts_from_saved_line(self):
        w=self.ready();w.begin('Target');self.assertEqual(len(w.points),2);old=[p[:] for p in w.points];self.pull(old[1],[old[1][0],old[1][1]+30])
        self.assertEqual(w.job,'Target');w.bar.save.click();self.assertEqual(w.job,'')
        np.testing.assert_allclose(self.c['target'][0],[24,20],atol=.05);self.assertGreater(self.c['target'][1][1],20.5)
    def test_marks_can_be_undone_and_need_saving(self):
        w=self.ready();w.begin('Target');w.bar.clear.click();self.assertFalse(w.bar.save.isEnabled());w.click(self.at([200,300]));w.drop(None)
        w.click(self.at([200,300],m.Qt.RightButton));self.assertEqual(w.points,[]);self.assertEqual(w.job,'Target')
        w.click(self.at([200,300],m.Qt.RightButton));self.assertEqual(w.job,'');self.assertEqual(self.c['target'],[[24,20],[40,20]])
    def test_redo_previous_ball(self):
        w=self.ready();w.ball_step();w.take_ball([400,100]);w.take_ball([700,100]);w.bar.undo.click()
        self.assertEqual(len(w.ballPoints),1);self.assertIn('Ball 2 of 4',w.info.text());self.assertIn('top right',w.note.text())
    def test_moved_camera_keeps_everything_but_the_view(self):
        corners=[[0,0],[1279,0],[1279,719],[0,719]];w=self.ready(floorPoints=corners,stripFit=dict(camera=[],projector=[]),directMat=False)
        kept={k:m.copy.deepcopy(self.c[k]) for k in ('P','target','refs','zoneCorners','zoneX')};w.begin('Floor');self.assertEqual(len(w.points),4)
        self.pull(corners[0],[60,40]);w.bar.save.click()
        self.assertEqual({k:self.c[k] for k in kept},kept);self.assertNotIn('stripFit',self.c);self.assertEqual(self.c['stripSeed'],self.c['floorPoints'])
        np.testing.assert_allclose(m.transform(self.c['H'],[[60,40]]),[[0,0]],atol=.1);self.assertTrue(list((self.dir/'backups').glob('*.json')))
    def test_turned_mat_starts_over(self):
        corners=[[0,0],[1279,0],[1279,719],[0,719]];w=self.ready(floorPoints=corners);w.begin('Floor');w.points=corners[1:]+corners[:1];w.save_marks()
        self.assertNotIn('P',self.c);self.assertFalse(self.c['aimSet'] or self.c['refs'])
    def world(self,w):
        """What the camera sees of a dark mat on a light floor, lit by the projector."""
        A=np.array([[.34,.012,300.],[-.01,.345,170.],[0,0,1]]);self.A=A
        mat=np.float32([[240,330],[1360,330],[1360,870],[240,870]]);cam=m.transform(A,mat);look=np.full((720,1280),.8,np.float32)
        cv.fillConvexPoly(look,np.int32(np.round(cam)),.3);self.c.update(floorPoints=cam.tolist(),shape=[1280,720],H=m.mapping(cam,m.rect(48,24)))
        self.truth=m.mapping(m.rect(48,24),mat)
        def show(image):w.cam.frame=np.uint8(cv.warpPerspective(image,A,(1280,720),flags=cv.INTER_AREA)*look[...,None])
        w.show_test_frame=show;show(np.zeros((1080,1920,3),np.uint8))
    def test_projector_maps_itself_in_a_new_setup(self):
        w=self.ready()
        for k in ('P','stripFit','stripSeed','edgeFit'):self.c.pop(k,None)
        self.c.update(refs=[],aimSet=False);self.c.pop('zoneCorners');self.world(w);w.ready();self.assertEqual(w.stage,2);self.assertFalse(w.boardButton.isHidden())
        t=[m.clock()]
        with patch.object(w,'floor_screen',return_value=m.QApplication.primaryScreen()),patch('main.clock',side_effect=lambda:t[0]),patch.object(w,'floor_time',side_effect=lambda:t[0]),patch.object(w,'tee_project'):
            w.cam.t=t[0];w.next_step();self.assertTrue(w.auto_floor,w.note.text())
            for _ in range(60):
                if not w.auto_floor:break
                t[0]+=.5;w.cam.t=t[0];w.advance_floor(t[0])
            self.assertFalse(w.auto_floor);self.assertEqual(w.tee_error,'');w.ready();self.assertEqual(w.stage,3)
        want=m.transform(self.truth,m.rect(48,24));np.testing.assert_allclose(m.transform(self.c['P'],m.rect(48,24)),want,atol=6)
        self.assertEqual(len(self.c['stripFit']['camera']),176,w.note.text());self.assertTrue(w.centralWidget().isEnabled())
        w.projector.hide()
    def test_pictures(self):
        m.QApplication.instance() or m.QApplication([])
        for stage in range(7):
            for flip in (False,True):self.assertTrue(m.QSvgRenderer(m.QByteArray(calibrate.picture(stage,1,flip).encode())).isValid())
if __name__=='__main__':unittest.main()
