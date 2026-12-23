"""The everyday screens. No camera, projector, launch monitor or real settings are used."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import main as m,simple

class Simple(unittest.TestCase):
    def make(self,ready=True):
        m.QApplication.instance() or m.QApplication([])
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.dir=Path(tmp.name)
        for p in (patch('main.sgt.Reader'),patch('main.save'),patch('settings.root',self.dir),patch('main.root',self.dir)):p.start();self.addCleanup(p.stop)
        c=m.guide_defaults(m.defaults());c.update(port=0,auto=False,directMat=False,sgtGate=True)
        if ready:c.update(matWidth=48.,matLength=24.,shape=[1280,720],aimSet=True,target=[[24,20],[40,20]],pose=[24.,30.,90.],refs=[dict(element=True)],
            H=m.mapping(m.rect(1280,720),m.rect(48,24)),P=m.mapping(m.rect(48,24),m.rect(1920,1080)),
            zoneCorners=[[-3,-4],[3,-4],[3,4],[-3,4]],zoneX=-20.,zoneY=3.,tracking=True,lock=False)
        w=self.w=m.App(c);self.c=c;self.s=w.screens;self.addCleanup(w.close);w.reader.get.return_value=dict(state='Unavailable');w.show();return w
    def play(self):
        w=self.w;w.cam.running=True;w.cam.frame=m.np.zeros((720,1280,3),m.np.uint8);w.cam.t=m.clock();w.track='Match 95%';w.sgtState='Detected';w.ready()
    def state(self):self.w.ready();return self.s.state.text()
    def test_opens_on_play_with_nothing_technical(self):
        w=self.make();self.assertIs(w.pages.currentWidget(),self.s.pages['play'])
        self.assertTrue(w.tabs.isHidden() and w.cameraBar.isHidden() and w.status.isHidden())
        self.assertEqual(self.state(),'Vision is stopped');self.assertEqual(self.s.main.text(),'Start Vision')
        with patch.object(w,'start') as start:self.s.action=start;self.s.main.click();start.assert_called_once()
    def test_health(self):
        w=self.make();self.play();self.assertEqual(self.state(),'Ready to play');self.assertTrue(self.s.main.isHidden());self.assertTrue(self.s.card.isHidden())
        self.assertIn('Found',self.s.checks['monitor'].text())
        w.sgtState='Unavailable';self.assertEqual(self.state(),'SGT is not connected');w.sgtState='Detected'
        self.c['directMat']=True;self.assertEqual(self.state(),'Projector not found');self.c['directMat']=False
        w.track='Uncertain • holding position';self.assertEqual(self.state(),'Looking for the monitor')
        self.s.lost-=4;self.assertIn('see the monitor',self.state());self.assertEqual(self.s.main.text(),'Look again')
        w.track='Match 95%';self.assertEqual(self.state(),'Ready to play');self.assertIsNone(self.s.lost)
        w.lockBox.setChecked(True);self.assertEqual(self.state(),'Tracking is off');self.s.main.click();self.assertFalse(self.c['lock'])
        w.cam.frame=m.np.zeros((480,640,3),m.np.uint8);self.assertEqual(self.state(),'Camera picture changed')
    def test_setup_steps_show_on_play(self):
        w=self.make(ready=False);self.assertEqual(self.state(),'Finish setup');self.assertFalse(self.s.card.isHidden())
        self.assertEqual(self.s.card.title.text(),'Step 1 of 7<br>Start the camera');self.assertTrue(self.s.again.isHidden())
        with patch.object(w,'next_step') as step:
            w.step.clicked.disconnect();w.step.clicked.connect(step);self.s.card.pairs[0][0].click();step.assert_called_once()
    def test_changes_run_the_right_step(self):
        w=self.make();self.play();self.s.go('fix')
        for key,name in (('projector','act'),('stickers','learn_stickers'),('zone','edit_zone'),('straight','begin')):
            with self.subTest(key),patch.object(w,name) as fn:
                self.s.options[key].click();self.assertIn('Stays saved',self.s.plan.text());self.s.begin.click();fn.assert_called_once()
        with patch.object(w,'begin') as fn:self.s.options['camera'].click();self.s.begin.click();fn.assert_called_once_with('Floor')
        with patch.object(w,'redo_balls') as fn:self.s.options['zone'].click();self.s.redo.click();fn.assert_called_once()
        self.assertTrue(self.c['H'] and self.c['P'])
    def test_change_steps_stay_on_screen(self):
        w=self.make();self.play();self.s.go('fix');self.s.options['straight'].click();self.s.begin.click()
        self.assertEqual(w.job,'Target');self.assertTrue(self.s.menu.isHidden());self.assertIn('Check each mark',self.s.fixCard.body.text())
        w.bar.clear.click();self.assertIn('1 of 2',self.s.fixCard.body.text())
        w.bar.cancel.click();self.assertEqual(w.job,'');self.assertFalse(self.s.menu.isHidden());self.assertEqual(self.s.name,'fix')
        self.s.options['zone'].click();self.s.begin.click();self.assertTrue(w.zone_edit);self.assertIn('Adjust',self.s.fixCard.title.text())
        w.bar.cancel.click();self.s.redo.click();self.assertTrue(w.learning);self.assertFalse(self.s.fixCard.pairs[3][0].isHidden());self.assertEqual(self.s.name,'fix')
        w.bar.cancel.click();self.assertFalse(w.learning);self.assertTrue(self.c['zoneCorners'])
    def test_refused_step_says_why(self):
        w=self.make();self.s.go('fix');self.s.options['straight'].click();self.s.begin.click();self.assertIn('live',w.note.text().lower())
        self.c['refs']=[];self.s.options['stickers'].click();self.s.begin.click();self.assertIn('Finish setup',w.note.text())
    def test_graphics(self):
        w=self.make();self.s.go('look');self.assertEqual(set(self.s.switches),set(simple.KEYS));styles=self.c['styles']
        self.s.switches['stance'][0].click();mine=self.s.shown();self.assertIsNone(self.s.match())
        self.s.presets['Minimal'].click();self.assertEqual(self.s.shown(),{'zone','ball'})
        self.assertTrue(styles['Zone']['visible']);self.assertFalse(styles['Putting']['visible'] or self.c['floorStats'] or self.c['outline'])
        self.s.presets['Everything'].click();self.assertEqual(self.s.shown(),set(simple.KEYS));self.assertFalse(self.s.mine.isHidden())
        self.s.mine.click();self.assertEqual(self.s.shown(),mine);self.assertTrue(self.s.mine.isHidden())
        w.styleBoxes['Zone','visible'].setChecked(False);self.s.refresh();self.assertFalse(self.s.switches['zone'][0].isChecked())
    def test_shot_data(self):
        w=self.make();self.s.go('data');self.assertTrue(self.s.steps.isHidden());self.s.sources['pureplay'].click();self.assertTrue(self.c['pureplay'])
        self.assertFalse(self.s.steps.isHidden());self.s.connect.click();w.reader.retry.assert_called_once()
        w.feedData=dict(pureplay='Connected, supplying shots');self.s.refresh();self.assertTrue(self.s.steps.isHidden());self.assertIn('supplying',self.s.feed.text())
        self.s.club.click();self.assertTrue(self.c['floorClubStats']);self.s.sources['sgt'].click();self.assertFalse(self.c['pureplay'])
    def test_advanced_and_tee_time_pages(self):
        w=self.make();self.s.go('advanced');self.assertFalse(w.tabs.isHidden());self.assertEqual(w.pages.currentIndex(),0)
        w.tabs.setCurrentIndex(2);self.assertEqual(w.pages.currentIndex(),2)
        for key,name in (('show','play'),('calibration','fix'),('graphics','look'),('sgt','data'),('camera','advanced')):
            w.tee_action(key);self.assertEqual(self.s.name,name)
        self.assertEqual(w.pages.currentIndex(),1)
if __name__=='__main__':unittest.main()
