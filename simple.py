"""Everyday screens: Play, Something changed, Graphics and Shot data.

They only drive the controls that already exist under Advanced, so there is one copy of every setting.
"""
import logging
from time import monotonic as clock
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup,QCheckBox,QFormLayout,QHBoxLayout,QLabel,QPushButton,
                               QRadioButton,QScrollArea,QVBoxLayout,QWidget)
from vision import monitor_side

NAMES=dict(play='Play',fix='Something changed',look='Graphics',data='Shot data',advanced='Advanced')
GOOD,WARN,BUSY='#0d5c47','#7a4b00','#1f4a6e'
# (key, label, style name or None). Style switches use that guide's "visible" control.
GRAPHICS=[('On the floor',[('zone','Hitting area','Zone'),('ball','Ball ring','Ball'),('putt','Putting line','Putting'),
                           ('path','Dashed club path','Backstroke'),('stance','Stance line','Stance'),
                           ('straight','Straight guide lines','Straight'),('target','Target marks','Target'),
                           ('monitor','Monitor edge','Monitor'),('hint','Turn hint','Advice'),('outline','Mat outline',None)]),
          ('After a shot',[('floorLaunch','Red launch line',None),('floorPath','Blue club path',None),
                           ('floorStats','Shot numbers',None),('floorImpact','Impact spot',None)]),
          ('Pureplay only',[('floorBefore','Pin, slope, wind and lie before a shot',None)])]
STYLE='''QCheckBox::indicator,QRadioButton::indicator{width:15px;height:15px;border:1px solid #8aa3b5;background:#0b1218}
QCheckBox::indicator{border-radius:3px} QRadioButton::indicator{border-radius:8px}
QCheckBox::indicator:checked,QRadioButton::indicator:checked{background:#65e7bd;border-color:#65e7bd}
QPushButton:checked{background:#09745d;font:bold 10pt "Segoe UI"}'''
KEYS=[k for _,rows in GRAPHICS for k,*_ in rows]
PRESETS=dict(Minimal={'zone','ball'},Putting={'zone','ball','putt','path'},Everything=set(KEYS))
CHANGES=[
 ('projector','I moved the projector','Vision maps the floor again by itself. This takes about a minute. Clear the mat and stand back.',
  'Everything else','Realign floor'),
 ('camera','I moved the camera','Drag the four mat corners to where they are now. Vision then realigns the floor by itself. A backup is saved first.',
  'Direction, launch monitor and hitting areas. Check them afterwards, and fix only what is off','Adjust the mat corners'),
 ('stickers','I replaced the stickers','Leave the monitor still, with all its stickers visible.',
  'Floor, direction and hitting area','Relearn stickers'),
 ('monitor','Vision can’t find the monitor','Click the four top corners of the monitor, so Vision learns how it looks now. Do this after a change in lighting or a new camera height.',
  'Floor, direction and hitting areas','Mark the monitor'),
 ('zone','The hitting area is off','Move only the corner that is wrong. The other three stay where they are.',
  'Floor, direction and stickers','Adjust the corners'),
 ('straight','The straight line is off','Drag either end of the line until it points straight at the screen.',
  'Floor, stickers and hitting area','Adjust the direction')]

def text(value,style=''):
    w=QLabel(value);w.setWordWrap(True)
    if style:w.setStyleSheet(style)
    return w

class Card(QWidget):
    """The current setup step, copied from the Start here page so both always agree."""
    def __init__(self,app):
        super().__init__();self.app=app;v=QVBoxLayout(self);v.setContentsMargins(0,0,0,0)
        self.title=text('','font:bold 14pt Segoe UI;color:#65e7bd');v.addWidget(self.title)
        self.dots=QLabel();v.addWidget(self.dots);self.art=QLabel();v.addWidget(self.art)
        self.body=text('','background:#1c3040;padding:10px;font:11pt Segoe UI');v.addWidget(self.body)
        self.pairs=[]
        for source in (app.step,app.boardButton,app.findButton,app.ballButton):
            b=QPushButton();b.clicked.connect(lambda _,s=source:s.click());v.addWidget(b);self.pairs.append((b,source))
        self.pairs[0][0].setStyleSheet('background:#09745d;font:bold 11pt Segoe UI;padding:11px')
    def refresh(self):
        a=self.app;setup=a.stage<7 and not a.zone_edit
        name=a.stage_name if a.screens and a.screens.missing() else ''
        self.title.setText(a.info.text()+(f'<br>{name}' if name and a.info.text().startswith('Step') else ''));self.body.setText(a.guide.text())
        self.dots.setHidden(not (setup and name))
        self.dots.setText('&nbsp;'.join(f'<span style="font-size:15pt;color:{"#65e7bd" if n<a.stage else "#ffd23f" if n==a.stage else "#3b5163"}">●</span>' for n in range(7)))
        self.art.setPixmap(a.art.pixmap())
        for b,source in self.pairs:b.setText(source.text());b.setHidden(source.isHidden())

class Screens:
    def __init__(self,app,nav):
        self.app=app;self.name='play';self.lost=None;self.syncing=False
        self.nav={}
        for key,title in NAMES.items():
            b=QPushButton(title);b.setCheckable(True);b.clicked.connect(lambda _,k=key:self.go(k));nav.addWidget(b);self.nav[key]=b
        self.pages={k:self.page() for k in NAMES if k!='advanced'}
        self.play();self.fix();self.look();self.data()
    def page(self):
        area=QScrollArea();area.setWidgetResizable(True);body=QWidget();area.setWidget(body);area.setStyleSheet(STYLE)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        QVBoxLayout(body).setAlignment(Qt.AlignTop);self.app.pages.addWidget(area);return area
    def body(self,key):return self.pages[key].widget().layout()
    def simple(self):return self.name!='advanced'
    def go(self,name):
        a=self.app;self.name=name
        for k,b in self.nav.items():
            b.setChecked(k==name);b.setStyleSheet('background:#09745d;font:bold 10pt Segoe UI' if k==name else '')
        for w in (a.tabs,a.status,a.cameraBar):w.setVisible(name=='advanced')
        if name=='advanced':a.pages.setCurrentIndex(a.tabs.currentIndex())
        else:a.pages.setCurrentWidget(self.pages[name])
        self.refresh()
    def run(self,fn):
        """Show a refused step as a message, never as a silent failure."""
        try:fn()
        except (ValueError,RuntimeError) as e:self.app.note.setText(str(e))
        except Exception as e:logging.exception('Simple screen');self.app.note.setText(str(e))
        self.app.ready()
    def realign(self):
        self.app.act('tee/align')
        if self.app.tee_error:self.app.note.setText(self.app.tee_error)

    # Play
    def play(self):
        v=self.body('play')
        self.state=text('');v.addWidget(self.state)
        self.help=text('','font:11pt Segoe UI');v.addWidget(self.help)
        self.main=QPushButton();self.main.setStyleSheet('background:#09745d;font:bold 11pt Segoe UI;padding:11px')
        self.main.clicked.connect(lambda:self.run(self.action));v.addWidget(self.main);self.action=lambda:None
        self.card=Card(self.app);v.addWidget(self.card)
        self.rows=QWidget();form=QFormLayout(self.rows);form.setContentsMargins(0,0,0,0);v.addWidget(self.rows);self.checks={}
        for key,title in [('camera','Camera'),('projector','Projector'),('monitor','Launch monitor'),('ball','Ball')]:
            w=text('');form.addRow(title,w);self.checks[key]=w
        self.again=QPushButton('Realign floor');self.again.clicked.connect(lambda:self.run(self.realign));v.addWidget(self.again)
        self.halt=QPushButton('Stop camera');self.halt.clicked.connect(lambda:self.run(self.app.stop));v.addWidget(self.halt)
        self.hide=QPushButton('Hide to tray');self.hide.clicked.connect(self.app.hide);v.addWidget(self.hide)
    def missing(self):
        c=self.app.c;return not (c.get('H') and c.get('P') and c.get('aimSet') and c.get('refs') and c.get('zoneCorners'))
    def busy(self):
        a=self.app;return bool(a.learning or a.job or a.mode)
    def health(self):
        """(color, title, help, button, action) for the first thing that needs attention, plus the four checks."""
        a=self.app;c=a.c;cam=a.cam;t=clock()
        live=cam.running and cam.frame is not None and t-cam.t<2;sized=a.size_changed()
        found=bool(live and not sized and c['tracking'] and not c['lock'] and a.track.startswith(('Match','Housing')))
        side=monitor_side(c) if c.get('aimSet') and c.get('refs') else ''
        shown=a.projector.isVisible();sgt=a.sgtState
        checks=dict(camera='Working' if live and not sized else 'Wrong picture size' if sized else 'Starting' if cam.running else 'Stopped',
            projector='On' if shown else 'Not found' if c.get('directMat') else 'Using OBS or off',
            monitor=f'Found, {side.lower()} side' if found else 'Locked' if c['lock'] else 'Not tracking' if not c['tracking'] else 'Not found' if live else 'Waiting for camera',
            ball={'Detected':'Ready','Find Ball':'Place a ball in the hitting area','Calculating':'Reading shot'}.get(sgt,'SGT not connected' if c.get('sgtGate') else 'Camera only') if live else 'Waiting for camera')
        # A blink of the camera or a passing hand is not a problem worth showing.
        self.lost=None if found or not live else self.lost or t
        if a.auto_floor:return (BUSY,'Aligning the floor',a.auto_floor.phase or 'Stand back from the mat.','',None),checks
        if self.missing():return (WARN,'Finish setup','','',None),checks
        if self.busy():return (BUSY,'Setup in progress','','',None),checks
        if not cam.running:return (WARN,'Vision is stopped','','Start Vision',a.start),checks
        if sized:return (WARN,'Camera picture changed','Your calibration is safe. Restart the camera to restore it.','Stop camera',a.stop),checks
        if not live:return (BUSY,'Waiting for the camera',str(cam.status),'',None),checks
        if c['lock'] or not c['tracking']:
            return (WARN,'Tracking is off','The floor will not follow the monitor.','Turn on tracking',self.track_on),checks
        if self.lost and t-self.lost>3:
            why='Check that all the stickers can be seen.' if 'sticker' in a.track else 'Clear anything covering the monitor or its stickers.'
            return (WARN,'Can’t see the monitor',why+' The floor is holding its last position.','Look again',self.track_on),checks
        if not found:return (BUSY,'Looking for the monitor','','',None),checks
        if c.get('directMat') and not shown:
            return (WARN,'Projector not found','Turn on the floor projector and check it is connected.','',None),checks
        if c.get('sgtGate') and sgt in ('Unavailable','Off'):
            return (WARN,'SGT is not connected','Open SGT and check the launch monitor is on.','',None),checks
        return (GOOD,'Ready to play','Place a ball in the hitting area.' if sgt=='Find Ball' else '','',None),checks
    def track_on(self):
        a=self.app;a.lockBox.setChecked(False);a.trackingBox.setChecked(True);a.next=0

    # Something changed
    def fix(self):
        v=self.body('fix');a=self.app
        self.fixCard=Card(a);v.addWidget(self.fixCard)
        self.menu=QWidget();m=QVBoxLayout(self.menu);m.setContentsMargins(0,0,0,0);v.addWidget(self.menu)
        m.addWidget(text('What changed?','font:bold 14pt Segoe UI;color:#65e7bd'))
        self.choice=None;self.options={}
        for key,title,*_ in CHANGES:
            b=QPushButton(title);b.setCheckable(True);b.clicked.connect(lambda _,k=key:self.choose(k));m.addWidget(b);self.options[key]=b
        self.plan=text('Choose one. Vision repeats only that part.','background:#1c3040;padding:10px;font:11pt Segoe UI');m.addWidget(self.plan)
        self.begin=QPushButton();self.begin.setStyleSheet('background:#09745d;font:bold 11pt Segoe UI;padding:11px');self.begin.hide()
        self.begin.clicked.connect(lambda:self.run(self.repair));m.addWidget(self.begin)
        self.redo=QPushButton('Mark all four with a ball instead');self.redo.hide();self.redo.clicked.connect(lambda:self.run(self.mark_all));m.addWidget(self.redo)
        b=QPushButton('Restore a calibration backup');b.clicked.connect(lambda:self.run(a.restore_backup));m.addWidget(b)
    def choose(self,key):
        self.choice=key
        for k,b in self.options.items():b.setChecked(k==key)
        _,_,what,keep,button=next(row for row in CHANGES if row[0]==key)
        if key=='zone':
            c=self.app.c;side=monitor_side(c) if c.get('aimSet') and c.get('refs') else ''
            what+=f'\n\nThis is the {side}, {self.app.zone_status().split(" /")[0]} area. Move the monitor or change Club Data first to adjust another.' if side else ''
        if key=='straight' and self.app.c.get('straightSource','Manual')!='Manual':
            what+='\n\nNow it follows the edges of the mat automatically. Saving a line by hand replaces that. Straight reference under Advanced turns it back on.'
        self.plan.setText(f'{what}\n\nStays saved: {keep}.');self.begin.setText(button);self.begin.show();self.redo.setVisible(key=='zone')
    def repair(self):
        a=self.app
        if self.busy() or a.auto_floor:raise ValueError('Finish or cancel the current step first.')
        if self.missing() and self.choice!='camera':raise ValueError('Finish setup on Play first.')
        if self.choice=='projector':self.realign()
        elif self.choice=='stickers':a.learn_stickers()
        elif self.choice=='zone':a.edit_zone()
        elif self.choice=='monitor':a.mark_monitor()
        elif self.choice=='straight':a.begin('Target')
        elif self.choice=='camera':
            a.begin('Floor')
    def mark_all(self):
        if self.busy() or self.app.auto_floor:raise ValueError('Finish or cancel the current step first.')
        self.app.redo_balls()

    # Graphics
    def look(self):
        v=self.body('look');row=QHBoxLayout();v.addWidget(text('Show on the floor','font:bold 14pt Segoe UI;color:#65e7bd'));v.addLayout(row)
        self.presets={}
        for name in PRESETS:
            b=QPushButton(name);b.setCheckable(True);b.clicked.connect(lambda _,n=name:self.preset(n));row.addWidget(b);self.presets[name]=b
        self.mine=QPushButton('Back to my own choices');self.mine.clicked.connect(self.restore_mine);v.addWidget(self.mine)
        self.switches={}
        for title,rows in GRAPHICS:
            v.addWidget(text(title,'font:bold 11pt Segoe UI;margin-top:8px'))
            for key,label,style in rows:
                box=self.control(key,style)
                if box is None:continue
                w=QCheckBox(label);w.toggled.connect(lambda on,b=box:self.flip(b,on));v.addWidget(w);self.switches[key]=(w,box)
        v.addWidget(text('Colors, thickness and position are under Advanced.','color:#a2b4c4'))
    def control(self,key,style):
        a=self.app
        if style is None:return a.inputs.get(key)
        return a.styleBoxes.get((style,'visible'))
    def flip(self,box,on):
        if self.syncing:return
        box.setChecked(on);self.refresh()
    def shown(self):return {k for k,(_,box) in self.switches.items() if box.isChecked()}
    def match(self):return next((n for n,keys in PRESETS.items() if self.shown()==keys&set(self.switches)),None)
    def apply(self,keys):
        for k,(_,box) in self.switches.items():box.setChecked(k in keys)
        self.refresh()
    def preset(self,name):
        # Remember a personal mix once, so trying a preset never loses it.
        if self.match() is None:self.app.c['graphicsMine']=sorted(self.shown())
        self.apply(PRESETS[name]);self.app.store()
    def restore_mine(self):
        keys=self.app.c.pop('graphicsMine',None)
        if keys is not None:self.apply(set(keys));self.app.store()

    # Shot data
    def data(self):
        v=self.body('data');a=self.app
        v.addWidget(text('Where do shots come from?','font:bold 14pt Segoe UI;color:#65e7bd'))
        group=QButtonGroup(self.pages['data']);self.sources={}
        for key,label in [('sgt','SGT'),('pureplay','Pureplay')]:
            b=QRadioButton(label);group.addButton(b);v.addWidget(b);self.sources[key]=b
        self.sources['pureplay'].toggled.connect(self.source)
        self.feed=text('','background:#1c3040;padding:10px;font:11pt Segoe UI');v.addWidget(self.feed)
        self.connect=QPushButton('Connect to Pureplay');self.connect.clicked.connect(lambda:self.run(a.reader.retry));v.addWidget(self.connect)
        self.steps=text('1.  Open Pureplay.\n2.  In Settings > Accessories, set Allow apps from to This PC.\n3.  Approve Golf Sim Vision when Pureplay asks. Read-only is enough.');v.addWidget(self.steps)
        self.club=QCheckBox('Show club data instead of distances');v.addWidget(self.club)
        self.club.toggled.connect(lambda on:None if self.syncing else a.inputs['floorClubStats'].setChecked(on))
        self.auto=QCheckBox('Bigger hitting area for putts');v.addWidget(self.auto)
        self.auto.toggled.connect(lambda on:None if self.syncing else a.inputs['clubAuto'].setChecked(on))
        self.auto_note=text('','color:#a2b4c4');v.addWidget(self.auto_note)
        v.addWidget(text('SGT always finds the ball. Pureplay can supply the shot, club and course numbers.','color:#a2b4c4'))
    def source(self,on):
        if not self.syncing:self.app.inputs['pureplay'].setChecked(on);self.refresh()

    def refresh(self):
        a=self.app
        if not self.simple():return
        self.syncing=True
        try:
            if self.name=='play':
                (color,title,help_,button,action),checks=self.health()
                self.state.setText(title);self.state.setStyleSheet(f'background:{color};color:white;font:bold 18pt Segoe UI;padding:14px;border-radius:6px')
                self.help.setText(help_);self.help.setHidden(not help_)
                self.main.setText(button);self.main.setHidden(not button);self.action=action or (lambda:None)
                guide=self.missing() or self.busy();self.card.setHidden(not guide or bool(a.auto_floor));self.card.refresh()
                self.again.setHidden(guide);self.rows.setHidden(guide);self.halt.setHidden(not a.cam.running)
                for k,w in checks.items():self.checks[k].setText(w)
            elif self.name=='fix':
                busy=self.busy();self.fixCard.setHidden(not busy);self.fixCard.refresh();self.menu.setHidden(busy)
                self.options['stickers'].setHidden(a.c.get('markerMode')=='No stickers')
            elif self.name=='look':
                for w,box in self.switches.values():w.setChecked(box.isChecked())
                name=self.match()
                for n,b in self.presets.items():b.setChecked(n==name)
                self.mine.setHidden('graphicsMine' not in a.c)
            elif self.name=='data':
                on=bool(a.c.get('pureplay'));self.sources['pureplay' if on else 'sgt'].setChecked(True)
                sgt={'Unavailable':'not connected','Off':'off'}.get(a.sgtState,'connected')
                status=a.feedData.get('pureplay') or 'Connecting'
                self.feed.setText(f'SGT: {sgt}'+(f'\nPureplay: {status}' if on else ''))
                ready='supplying' in status
                self.steps.setHidden(not on or ready);self.connect.setHidden(not on or ready)
                self.club.setChecked(bool(a.c.get('floorClubStats')))
                auto=bool(a.c.get('clubAuto'));self.auto.setChecked(auto);self.auto.setHidden(not on);self.auto_note.setHidden(not on)
                self.auto_note.setText(f"Club Data: {a.feedData.get('clubNote') or 'Connecting'}." if auto else
                    'Vision turns Club Data off on the green or with the putter, on for full shots, and puts your own setting back afterwards. Putts then have no club numbers.')
        finally:self.syncing=False
