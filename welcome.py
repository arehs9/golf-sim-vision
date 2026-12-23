"""First-run questions. Every answer uses an existing setting, so all of it can be changed later."""
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import (QApplication,QButtonGroup,QCheckBox,QComboBox,QDialog,QGridLayout,QHBoxLayout,QLabel,
                               QPushButton,QRadioButton,QStackedWidget,QVBoxLayout,QWidget)
from capture import cameras
import simple

TURN=dict(Right=0,Top=90,Left=180,Bottom=270)
NUMBERS=('floorStats','floorLaunch','floorPath','floorImpact')

class Welcome(QDialog):
    def __init__(self,app):
        super().__init__(app);self.app=app;self.setWindowTitle('Welcome to Golf Sim Vision');self.setMinimumSize(620,560)
        self.setStyleSheet(simple.STYLE);v=QVBoxLayout(self);self.stack=QStackedWidget();v.addWidget(self.stack,1)
        self.start();self.camera();self.projector();self.options();self.finish()
        row=QHBoxLayout();v.addLayout(row)
        self.skip=QPushButton('Skip for now');self.skip.clicked.connect(self.reject);row.addWidget(self.skip);row.addStretch(1)
        self.back=QPushButton('Back');self.back.clicked.connect(lambda:self.show_page(self.stack.currentIndex()-1));row.addWidget(self.back)
        self.next=QPushButton('Next');self.next.clicked.connect(self.forward);self.next.setDefault(True)
        self.next.setStyleSheet('background:#09745d;font:bold 11pt "Segoe UI";padding:9px 26px');row.addWidget(self.next)
        self.want=False;self.timer=QTimer(self);self.timer.timeout.connect(self.watch);self.timer.start(120);self.finished.connect(self.done_with);self.show_page(0)
    def page(self,title,words=''):
        w=QWidget();v=QVBoxLayout(w);v.setAlignment(Qt.AlignTop);v.setSpacing(10);self.stack.addWidget(w)
        v.addWidget(simple.text(title,'font:bold 17pt Segoe UI;color:#65e7bd'))
        if words:v.addWidget(simple.text(words,'font:11pt Segoe UI'))
        return v
    def start(self):
        self.page('Welcome to Golf Sim Vision','Vision watches your mat with an overhead camera and draws the hitting area, putting line and shot numbers on the floor.\n\n'
            'You will need:\n  •  a camera above the mat, looking straight down\n  •  a projector aimed at the floor, connected as a second display\n  •  your launch monitor beside the mat\n  •  a tape measure and one white golf ball\n\n'
            'These questions take about a minute. Vision then guides you through seven setup steps, about ten minutes in all.')
    def camera(self):
        v=self.page('Which camera looks down at the mat?');self.source=QComboBox();v.addWidget(self.source)
        self.source.addItem('Choose a camera');self.source.addItems(list(cameras()));self.source.currentTextChanged.connect(self.pick)
        self.view=QLabel('Choose a camera to see its picture.');self.view.setAlignment(Qt.AlignCenter);self.view.setFixedHeight(290);self.view.setStyleSheet('background:#070d12');v.addWidget(self.view)
        self.ask=simple.text('Where is the impact screen in this picture? Vision turns the picture so the screen is on the right.','font:11pt Segoe UI');v.addWidget(self.ask)
        row=QHBoxLayout();v.addLayout(row);self.sides={}
        for side in TURN:
            b=QPushButton(side);b.clicked.connect(lambda _,s=side:self.turn(s));row.addWidget(b);self.sides[side]=b
    def projector(self):
        v=self.page('Which display is the floor projector?','Turn the projector on. In Windows, press Win+P and choose Extend. Vision never covers your main display.')
        self.floor=QComboBox();v.addWidget(self.floor);self.floor_note=simple.text('','color:#ffd23f');v.addWidget(self.floor_note)
        b=QPushButton('Look for displays again');b.clicked.connect(self.find_displays);v.addWidget(b);self.find_displays()
    def options(self):
        v=self.page('How do you play?','You can change all of these later.');c=self.app.c;self.boxes={}
        def box(key,title,on,indent=0):
            w=QCheckBox(title);w.setChecked(on);w.setStyleSheet(f'font:11pt "Segoe UI";margin-left:{indent}px');v.addWidget(w);self.boxes[key]=w;return w
        again=not c.get('welcome')
        box('sgt','I use a Spectrum Element with SGT',bool(c.get('sgtGate',True)))
        pure=box('pureplay','I play in Pureplay. Show its shot and course details on the floor',bool(c.get('pureplay')))
        club=box('clubAuto','Use a bigger hitting area for putts (turns Club Data off on the green)',bool(c.get('clubAuto')),26)
        def allowed():
            both=pure.isChecked() and self.boxes['sgt'].isChecked();club.setEnabled(both)
            if not both:club.setChecked(False)
        pure.toggled.connect(allowed);self.boxes['sgt'].toggled.connect(allowed);allowed()
        box('sgtRed','Turn the hitting area red until a ball is ready',bool(c.get('sgtRed',True)))
        box('numbers','Show my numbers on the floor after each shot',all(c.get(k,True) for k in NUMBERS))
        box('auto','Start the camera when Vision opens',bool(c.get('auto')) if again else True)
        v.addWidget(simple.text('Floor graphics','font:bold 11pt Segoe UI;margin-top:8px'))
        self.graphics=QButtonGroup(self);self.looks={}
        for name,words in (('Minimal','hitting area and ball'),('Putting','adds the putting line, distances and club path'),('Everything','every guide')):
            b=QRadioButton(f'{name}: {words}');b.setStyleSheet('font:11pt "Segoe UI"');self.graphics.addButton(b);v.addWidget(b);self.looks[name]=b
        if again:
            b=QRadioButton('Keep my current graphics');b.setStyleSheet('font:11pt "Segoe UI"');self.graphics.addButton(b);v.addWidget(b);b.setChecked(True)
        else:self.looks['Putting'].setChecked(True)
    def finish(self):
        self.last=simple.text('','font:11pt Segoe UI');self.page('Ready for setup').addWidget(self.last)
    def show_page(self,i):
        self.stack.setCurrentIndex(i);last=i==self.stack.count()-1;self.back.setVisible(i>0);self.skip.setVisible(not last);self.next.setText('Start setup' if last else 'Next')
        if last:
            words='The Play screen shows one step at a time, with a picture for each.\n\nHave these ready:\n  •  the mat width and depth in inches\n  •  the camera height above the mat\n  •  the size of the launch monitor and its height above the mat\n  •  one white golf ball'
            if self.boxes['pureplay'].isChecked():words+='\n\nFor Pureplay: open Pureplay, go to Settings > Accessories and set Allow apps from to This PC. Approve Golf Sim Vision when it asks. Read-only is enough.'
            if self.boxes['clubAuto'].isChecked():words+='\n\nFor the bigger putting area: Vision needs a hitting area for Club Data on and another for Club Data off. After setup, turn Club Data off in SGT, then use Something changed > The hitting area is off to mark it.'
            self.last.setText(words)
    def forward(self):
        i=self.stack.currentIndex()
        if i==self.stack.count()-1:self.accept();return
        self.show_page(i+1)
    def pick(self,name):
        if self.source.currentIndex()<1:return
        a=self.app;a.inputs['source'].setCurrentText(name)
        if a.c['source']!=name:self.source.setCurrentIndex(max(0,self.source.findText(a.c['source'])));return
        self.view.setText('Opening the camera…');self.want=True
    def turn(self,side):
        a=self.app;old=int(a.c.get('rotate',0));new=(old+TURN[side])%360;a.inputs['rotate'].setCurrentText(str(new));self.want=self.source.currentIndex()>0
        if int(a.c.get('rotate',0))!=new:self.ask.setText('The picture was not turned, so your saved calibration is unchanged.');return
        self.ask.setText('The impact screen should now be on the right. If it is not, choose where it is now.')
    def watch(self):
        cam=self.app.cam
        if self.want and not cam.running and not (cam.worker and cam.worker.is_alive()):self.app.start()
        if cam.frame is not None and cam.running and self.stack.currentIndex()==1:
            from main import pix
            p=pix(cam.frame);self.view.setPixmap(p.scaled(self.view.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
        elif self.want and self.stack.currentIndex()==1 and cam.status.startswith('Retrying'):self.view.setText('This camera did not open. Close other programs that use it, or choose another.')
    def find_displays(self):
        main=QApplication.primaryScreen();names=[s.name() for s in QApplication.screens() if s!=main]
        self.floor.clear();self.floor.addItems([*names,'Set this up later'])
        i=self.floor.findText(self.app.floor_name());self.floor.setCurrentIndex(max(0,i))
        self.floor_note.setText('' if names else 'No second display found yet.')
    def done_with(self,result):
        self.timer.stop();a=self.app;c=a.c
        first=c.get('welcome');c['welcome']=False
        if result!=QDialog.Accepted:
            a.store();a.note.setText('You can run these questions again from Advanced > Start here.');return
        name=self.floor.currentText()
        if name!='Set this up later':
            c['floorDisplay']=name;a.direct.setText('Project directly to '+name)
            if c.get('P') and not a.direct.isChecked():a.direct.setChecked(True)
        on={k:w.isChecked() for k,w in self.boxes.items()}
        for key,value in dict(pureplay=on['pureplay'],clubAuto=on['clubAuto'],sgtGate=on['sgt'],sgtRed=on['sgt'] and on['sgtRed'],auto=on['auto']).items():a.inputs[key].setChecked(value)
        look=next((n for n,b in self.looks.items() if b.isChecked()),None)
        if look:a.screens.preset(look)
        if look and first:c.pop('graphicsMine',None)
        for key in NUMBERS:a.inputs[key].setChecked(on['numbers'])
        a.store();a.screens.go('play');a.ready()
