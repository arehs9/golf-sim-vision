"""Calibration must survive scrolling, odd camera frames, stray commands and busy files."""
import json,tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen
import main as m,settings
from PySide6.QtCore import QPoint,QPointF
from PySide6.QtTest import QTest

KEYS=('H','P','elementTemplate','zoneCorners','hittingZones','refs')

class Safety(unittest.TestCase):
    def setUp(self):
        self.app=m.QApplication.instance() or m.QApplication([])
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.dir=Path(tmp.name)
        for p in (patch('main.sgt.Reader'),patch('main.save'),patch('settings.root',self.dir),patch('main.root',self.dir)):
            p.start();self.addCleanup(p.stop)
        c=m.defaults()
        c.update(port=0,matWidth=48.,matLength=24.,shape=[1280,720],aimSet=True,refs=[dict(element=True)],
                 H=m.mapping(m.rect(1280,720),m.rect(48,24)),P=m.mapping(m.rect(48,24),m.rect(1920,1080)),
                 elementTemplate=dict(size=[1,1]),zoneCorners=[[-3,-4],[3,-4],[3,4],[-3,4]],zoneX=-20.,zoneY=3.)
        c['hittingZones']={'Righty:on':{k:c[k] for k in ('zoneX','zoneY','zoneCorners')}}
        self.w=m.App(c);self.c=c;self.addCleanup(self.w.close)
        self.w.reader.get.return_value=dict(state='Unavailable')
    def intact(self):return all(self.c.get(k) for k in KEYS)
    def backups(self):return list((self.dir/'backups').glob('*.json'))
    def scroll(self,widget):
        pos=QPointF(widget.mapTo(self.w,QPoint(5,5)))
        QTest.wheelEvent(self.w.windowHandle(),pos,QPoint(0,-120));self.app.processEvents()
    def test_scroll(self):
        w=self.w;w.show()
        for tab,keys in ((1,('mode',)),(2,('matWidth','ballMode'))):
            w.tabs.setCurrentIndex(tab);page=w.pages.currentWidget();bar=page.verticalScrollBar()
            for key in keys:
                box=w.inputs[key];self.app.processEvents();page.ensureWidgetVisible(box);self.app.processEvents()
                old,before=self.c[key],bar.value();box.setFocus();self.scroll(box)
                self.assertEqual(self.c[key],old)
                if bar.maximum():self.assertGreater(bar.value(),before,key)
        self.assertTrue(self.intact())
    def test_confirm(self):
        w=self.w;box=w.inputs['matWidth']
        with patch.object(m.QMessageBox,'question',return_value=m.QMessageBox.No) as ask:
            box.setValue(50);w.inputs['mode'].setCurrentIndex(1)
            self.assertEqual(ask.call_count,2)
        self.assertTrue(self.intact());self.assertEqual((box.value(),self.c['matWidth']),(48,48))
        self.assertEqual(w.inputs['mode'].currentText(),self.c['mode'])
        self.assertFalse(self.backups())
        with patch.object(m.QMessageBox,'question',return_value=m.QMessageBox.Yes):box.setValue(50)
        self.assertNotIn('H',self.c);self.assertEqual(self.c['matWidth'],50)
        saved=json.loads(self.backups()[0].read_text())
        self.assertTrue(all(saved.get(k) for k in KEYS));self.assertEqual(saved['matWidth'],48)
    def test_backup_limit(self):
        for _ in range(13):settings.keep_calibration(self.c)
        self.assertEqual(len(self.backups()),10)
    def test_frame_size(self):
        w=self.w;w.cam.running=True
        w.cam.frame=m.np.zeros((480,640,3),m.np.uint8);w.cam.t=m.clock()
        with patch.object(w,'monitor') as monitor:
            w.update_all();monitor.assert_not_called()
            self.assertTrue(self.intact());self.assertIn('size changed',w.track)
            w.tee_update();self.assertFalse(w.tee_status['live'])
            for step in (lambda:w.begin('Target'),w.ball_step,w.project):
                with self.assertRaises(ValueError):step()
            w.cam.frame=m.np.zeros((720,1280,3),m.np.uint8);w.cam.t=m.clock()
            w.update_all();monitor.assert_called_once()
    def test_command_during_calibration(self):
        w=self.w;run=w.auto_floor=m.Calibration(m.clock());w.tee_update();revision=w.tee_revision
        for key in ('tee/show','tee/align','tee/reset','calibration/start','tracking/disable'):w.act(key)
        w.advance_floor(m.clock())
        self.assertIs(w.auto_floor,run);self.assertEqual((w.tee_error,w.tee_revision,w.mode),('',revision,''))
        url=f'http://127.0.0.1:{w.server.server_port}/api/'
        with self.assertRaises(HTTPError) as error:urlopen(url+'tee/show',b'')
        self.assertEqual(error.exception.code,409)
        self.assertEqual(urlopen(url+'tee/stop',b'').status,200)
        w.act('tee/stop');self.assertIsNone(w.auto_floor)
    def test_calibration_still_reports_failure(self):
        w=self.w;w.auto_floor=m.Calibration(m.clock()-100);w.advance_floor(m.clock())
        self.assertIsNone(w.auto_floor);self.assertIn('timed out',w.tee_error);self.assertTrue(self.intact())
    def test_calibration_saves(self):
        w=self.w;w.cam.t=1;run=w.auto_floor=m.Calibration(m.clock())
        run.updates=dict(pose=[20.,28.,90.]);run.matches=[([20.,28.,90.],.95)];run.grid=[[1,2]]
        with patch.object(run,'advance',return_value=True):w.advance_floor(m.clock())
        self.assertIsNone(w.auto_floor);self.assertFalse(w.tee_error);self.assertEqual(self.c['pose'],[20.,28.,90.])
    def test_busy_file(self):
        path=self.dir/'p.json';settings.save(dict(a=1),path)
        f=path.open();threading.Timer(.12,f.close).start()
        settings.save(dict(a=2),path);self.assertEqual(json.loads(path.read_text()),dict(a=2))
        with path.open(),self.assertRaises(PermissionError):settings.save(dict(a=3),path)
    def test_draws_if_save_fails(self):
        with patch('main.save',side_effect=PermissionError),patch.object(self.w,'draw_floor') as draw:
            self.w.render();draw.assert_called_once()
if __name__=='__main__':unittest.main()
