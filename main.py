import sys,ctypes,ctypes.wintypes,copy,logging,re
from PySide6.QtWidgets import *
from PySide6.QtGui import *
from PySide6.QtCore import *
from PySide6.QtSvg import QSvgRenderer
import psutil
from settings import *
from replay import *
from server import serve
from probe import modes
from capture import HD_TO_GRID
from steady import Steady,learn_ball,PositionMap,zone
import sgt,time,floor_shots,simple,calibrate,welcome
from version import NAME,VERSION,asset
from vision import zone_key,zone_source,sticker_points,dot_reference,track_element,weak_rotation
from auto_floor import Calibration

def set_straight(c,mode):
    if mode=='Manual':
        if 'manualTarget' in c:c['target']=c.pop('manualTarget')
        c['straightSource']=mode
        return
    fit=c.get('stripFit') or {}
    if not c.get('aimSet') or not fit.get('camera') or any(fit.get(k)!=c.get(k) for k in ('H','shape','P')):
        raise ValueError('Set the screen direction and run Reset Golf vision first.')
    points=floor(c,fit['camera']).reshape(4,-1,2)
    manual=c.get('manualTarget',c['target'])
    a,b=np.array(manual,float)
    edges=points[::2] if c['matWidth']>=c['matLength'] else points[1::2]
    directions=[]
    for edge in edges:
        if len(edge)<10:raise ValueError('Run Reset Golf vision to measure the mat edges.')
        v=cv.fitLine(edge[2:-2],cv.DIST_HUBER,0,.01,.01).flatten()[:2].astype(float)
        if v@(b-a)<0:v=-v
        directions.append(v)
    if edges[0,:,1].mean()>edges[1,:,1].mean():directions.reverse()
    if mode=='Both edges' and directions[0]@directions[1]<math.cos(math.radians(3)):
        raise ValueError('Mat edges disagree by more than 3°. Clear the strip and recalibrate.')
    v={'Both edges':sum(directions),'Lefty edge':directions[0],'Righty edge':directions[1]}[mode]
    c.update(manualTarget=manual,straightSource=mode,
             target=[a.tolist(),(a+v*np.linalg.norm(b-a)/np.linalg.norm(v)).tolist()])

logging.basicConfig(filename=root/'vision.log',level=logging.INFO,format='%(asctime)s %(message)s')
def pix(f,g=''):
    h,w=f.shape[:2];p=QPixmap.fromImage(QImage(f.data,w,h,f.strides[0],QImage.Format_BGR888))
    if g:
        painter=QPainter(p);QSvgRenderer(QByteArray(g.encode())).render(painter);painter.end()
    return p
def showpic(label,p):
    label.setPixmap(p.scaled(label.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
class App(QMainWindow):
    command=Signal(str);result=Signal(object);notice=Signal(str)
    def __init__(self,c):
        super().__init__();self.c=c;self.cam=Camera(c);self.stats={};self.graphic=''
        self.simple='--advanced' not in sys.argv
        self.steady=Steady();self.confirmations=0;self.monitorStamp=0
        self.tee_status={};self.tee_revision=0;self.tee_error=''
        self.tee_paused='--tee' in sys.argv
        self.reacquire=False
        self.auto_floor=None;self.floor_result=''
        self.angle_reference=None;self.angle_after=0
        self.floorShot=floor_shots.FloorShot()
        self.sgtState='Unavailable';self.session=sgt.Session();self.puttCal=sgt.PuttCalibration()
        self.lastSGT=None
        for key in sgt.OPTIONS:c.setdefault(key,key in ('sgtRed','sgtGate'))
        self.cam.record=not self.simple
        self.zoneSlot=None;self.clubLive=False
        self.learning=False;self.ballPoints=[];self.mark=None;self.zone_edit=None;self.held=None;self.picked=None
        self.mode='';self.job='';self.points=[];self.samples=[];self.busy=False;self.next=0;self.until=0;self.candidate=None
        self.track='Manual';self.ms=0;self.pending=None;self.clip=[];self.playing=False;self.index=0;self.last=-100;self.history=[]
        self.saving=False;self.prev=None;self.stream=None;self.gpu=None;self.ob='';self.tick=0;self.version=0
        self.setWindowTitle('Golf Sim Vision');self.resize(1200,780)
        self.setWindowIcon(QIcon(str(asset('icon.ico'))))
        self.setStyleSheet("""QWidget{background:#111921;color:#edf5fa;font:10pt 'Segoe UI'} QPushButton,QComboBox,QDoubleSpinBox,QSpinBox,QLineEdit{background:#233444;padding:7px;border:1px solid #354c61;border-radius:5px} QPushButton:hover,QTabBar::tab:selected{background:#126653} QTabBar::tab{padding:10px} QGroupBox{font-weight:bold;color:#66e2bf;padding-top:18px;margin-top:8px}""")
        base=QWidget();self.setCentralWidget(base);v=QVBoxLayout(base)
        self.title=QLabel('GOLF SIM  /  VISION');self.title.setStyleSheet('font:bold 17pt Segoe UI;color:#65e7bd');v.addWidget(self.title)
        self.status=QLabel();v.addWidget(self.status)
        nav=QHBoxLayout();v.addLayout(nav);self.screens=None;self.styleBoxes={}
        self.tabs=QTabWidget();v.addWidget(self.tabs)
        row=QHBoxLayout();v.addLayout(row,1)
        left=QVBoxLayout();row.addLayout(left,1)
        self.preview=QLabel('Start the camera or Demo to begin');self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored);self.preview.setStyleSheet('background:#070d12')
        left.addWidget(self.preview,1);self.preview.mousePressEvent=self.click
        self.preview.mouseMoveEvent=self.drag;self.preview.mouseReleaseEvent=self.drop
        self.bar=calibrate.Bar(self);left.addWidget(self.bar)
        self.note=QLabel('Follow the highlighted step on the right.');self.note.setWordWrap(True);left.addWidget(self.note)
        self.notice.connect(self.note.setText);self.command.connect(self.act);self.result.connect(self.accept)
        self.pages=QStackedWidget();self.pages.setFixedWidth(365);row.addWidget(self.pages)
        self.tabs.currentChanged.connect(self.show_tab)
        self.tv=QLabel(None,Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowDoesNotAcceptFocus|Qt.Tool)
        self.tv.setAttribute(Qt.WA_ShowWithoutActivating);self.tv.setStyleSheet('background:black');self.tv.setAlignment(Qt.AlignCenter)
        self.tv.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.displays={s.name():s for s in QApplication.screens()}
        self.projector=QLabel(None,Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowDoesNotAcceptFocus|Qt.Tool)
        self.projector.setAttribute(Qt.WA_ShowWithoutActivating)
        self.projector.setScaledContents(True)
        self.projector.setStyleSheet('background:black')
        self.projector.setMinimumSize(1,1)
        self.projector.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        c.setdefault('outline',False)
        self.page('Dashboard');self.info=QLabel();self.info.setWordWrap(True);self.form.addRow(self.info)
        if self.simple:
            self.tabs.setTabText(0,'Start here')
            self.info.setStyleSheet('font: bold 15pt Segoe UI;color:#65e7bd')
            self.checklist=QLabel();self.form.addRow(self.checklist)
            self.art=QLabel();self.form.addRow(self.art);self.art_key=None
            self.guide=QLabel();self.guide.setWordWrap(True);self.guide.setMaximumWidth(310)
            self.guide.setStyleSheet('background:#1c3040;padding:10px;font:11pt Segoe UI')
            self.form.addRow(self.guide)
            self.step=QPushButton();self.form.addRow(self.step);self.step.clicked.connect(self.next_step)
            self.step.setStyleSheet('background:#09745d;font:bold 11pt Segoe UI;padding:11px')
            self.findButton=QPushButton('Find Spectrum Element')
            self.form.addRow(self.findButton);self.findButton.clicked.connect(self.find_monitor)
            self.boardButton=QPushButton('Use the checkerboard instead');self.form.addRow(self.boardButton)
            self.boardButton.clicked.connect(lambda:self.pattern('Pattern'))
            self.ballButton=QPushButton('Teach four ball corners');self.form.addRow(self.ballButton)
            self.ballButton.clicked.connect(self.ball_step)
            self.cancelBall=QPushButton('Cancel ball setup');self.form.addRow(self.cancelBall)
            self.cancelBall.clicked.connect(self.end_ball);self.cancelBall.hide()
            self.label('Saved automatically  •  Only repeat setup if something changes.')
            self.btn('Run the first-time questions again',self.show_welcome)
            self.field('outline','Fixed mat outline')
            c.setdefault('followBall',True)
            self.field('followBall','Follow stationary ball')
            c.setdefault('ballShift',1.)
            self.field('ballShift','Ball movement (in)').setSingleStep(.25)
            if 'Backstroke' in c['styles']:
                self.field('visible','Stance line',obj=c['styles']['Stance'])
                self.field('visible','Dashed club path',obj=c['styles']['Backstroke'])
            self.field('visible','Monitor edge guide',obj=c['styles']['Monitor'])
            self.btn('Fine-tune white monitor guide',self.tune_edge)
            self.field('visible','Straight guide lines',obj=c['styles']['Straight'])
            self.field('shift','Realign after move (in)').setSingleStep(.05)
            self.field('turn','Realign after turn (°)').setSingleStep(.1)
            self.direct=QCheckBox('Project directly to '+self.floor_name())
            self.form.addRow(self.direct);self.direct.toggled.connect(self.project_direct)
            if c.get('directMat') and c.get('P') and not self.tee_paused:self.direct.setChecked(True)
            self.field('putt','Putting line',['Target','Monitor','Both'])
            c.setdefault('sixHole',False)
            self.field('sixHole','In-game putting marks')
            self.puttFeet=6
            self.btn('Mark 3 ft in-game putt',lambda:self.begin_putt(3))
            self.btn('Mark 6 ft in-game putt',lambda:self.begin_putt(6))
            self.label('Use a flat green at 10 stimp. Mark the 6 ft putt first. Until you mark 3 ft, the app estimates it at half the roll. The 4 and 5 ft dashes are estimates.')
            for key,name in [('Zone','Hitting area'),('Ball','Ball position'),('Putting','Putting line'),('Target','Target guide'),('Heading','Monitor direction'),('Advice','Alignment feedback')]:
                self.field('visible',name,obj=c['styles'][key])
            self.field('auto','Start camera on launch')
        self.field('lock','Lock floor overlay');self.field('tracking','Automatic tracking')
        self.btn('Save diagnostic image',self.diagnostic);self.btn('Minimize to tray',self.hide)
        self.page('Camera');self.field('source','Input',['Demo','File']+list(cameras()))
        self.btn('Choose photo or video',self.file);self.modeBox=self.field('mode','Calibration grid',['1280x720 fps=60','1920x1080 fps=30','640x480 fps=120'])
        c.setdefault('elementHD',False)
        self.field('elementHD','1080p Element detail')
        self.label('HD USB Camera: keep the 1280 x 720 calibration grid selected. HD detail captures 1920 x 1080 at 30 fps for stickers. Stop and start the camera to apply.')
        self.btn('Read device modes while stopped',self.scan)
        self.field('rotate','Rotate',[0,90,180,270]);self.field('flip','Flip',['None','Horizontal','Vertical','Both'])
        self.btn('Open live driver image controls',lambda:setattr(self.cam,'prop',True))
        self.field('demoX','Demo center X');self.field('demoAngle','Demo rotation')
        self.label('Stop before changing input. Start again to apply. Driver controls depend on hardware.')
        self.page('Calibration')
        c.setdefault('ballMode','Automatic')
        self.ballChoice=self.field('ballMode','Ball detection',['Automatic','White only']+(['Learned'] if c.get('ballSignature') else []))
        self.btn('Learn ball',self.start_ball_sample)
        self.label('Place one ball in the hitting area. Choose Learn ball and click its center in the frozen view. Right-click to cancel.')
        c.setdefault('markerMode','No stickers')
        self.field('markerMode','Monitor stickers',['Four required','Auto','No stickers'])
        c.setdefault('useSideDot',False)
        self.field('useSideDot','Check fifth sticker on ball side')
        self.dotInfo=QLabel('Waiting for an Element measurement');self.dotInfo.setWordWrap(True)
        self.form.addRow(self.dotInfo)
        self.btn('Relearn four sticker positions',self.learn_stickers)
        self.label('Use after moving or replacing stickers. Leave the Element still at its tracked position. This preserves the target direction.')
        self.label('Four required holds the last alignment if stickers are missing or the monitor turns more than 15° from the target axis.')
        self.label('Auto uses four bright corner stickers for angle when visible. No stickers uses the original monitor image only.')
        self.label('Advanced calibration only. For normal setup, follow Start here. Lens correction is optional and resets floor mapping.')
        self.btn('Collect lens view',self.lens);self.btn('Fit lens from 10+ views',self.fit)
        for k,l in [('matWidth','Rectangle width'),('matLength','Rectangle depth'),('ceiling','Camera height'),('footX','Camera left-right'),('footY','Camera front-back')]:self.field(k,l+' (in)')
        self.btn('Restore calibration backup',self.restore_backup)
        self.btn('Mark mat corners',lambda:self.begin('Floor'))
        self.btn('Set direction toward screen',lambda:self.begin('Target'))
        self.straightSource=QComboBox()
        self.straightSource.addItems(['Manual','Both edges','Righty edge','Lefty edge'])
        self.straightSource.setCurrentText(c.get('straightSource','Manual'))
        self.straightSource.currentTextChanged.connect(self.choose_straight)
        self.straightSource.installEventFilter(self)
        self.form.addRow('Straight reference',self.straightSource)
        self.label('Both edges averages the two long sides of the hitting strip. Manual restores your two points.')
        self.btn('Show projector checkerboard',lambda:self.pattern('Pattern'))
        self.btn('Detect projected board',self.project)
        self.btn('Manual • four outer inner corners',lambda:self.begin('Projector'))
        self.btn('Verify • project 12 inch square',lambda:self.pattern('Verify'))
        self.btn('Enter measured side',self.measure)
        self.btn('Return to overlay / cancel',lambda:self.pattern(''))
        c.setdefault('leftLayout','Mirror')
        if self.simple:
            self.label('Hitting zones / Club Data')
            self.zoneInfo=QLabel();self.zoneInfo.setWordWrap(True);self.form.addRow(self.zoneInfo)
            self.label('Move the Element to the desired side and set Club Data in SGT. Wait for tracking, then teach four corners. An untaught side mirrors the other side for that setting.')
            self.zoneButtons={}
            for mode in (True,False):
                for hand in ('Righty','Lefty'):
                    key=zone_key(hand,mode)
                    b=QPushButton()
                    self.zoneButtons[key]=b
                    b.clicked.connect(lambda checked=False,h=hand,m=mode:self.teach_slot(h,m))
                    self.form.addRow(b)
            self.zone_labels()
        self.page('Launch monitor')
        self.label('Confirm monitor model and measure in inches. Click four top corners starting at front left, then front right, rear right, rear left.')
        c.setdefault('model','Unconfirmed');self.field('model','Model')
        for k in ['width','length','height','zoneX','zoneY']:self.field(k,k)
        self.btn('Capture four-corner reference',lambda:self.begin('Reference'))
        self.btn('Manual four-corner position',lambda:self.begin('Manual'))
        self.btn('Set current center as ideal',self.ideal)
        self.btn('Clear tracking references',self.clear_references)
        for k in ['interval','fast','settle','shift','turn','confidence','tolerance']:
            if not self.simple or k not in ('shift','turn'):self.field(k,k)
        self.page('Overlay designer')
        if not self.simple:self.field('putt','Putting',['Target','Monitor','Both'])
        self.field('hide','Hide aligned')
        for k,s in c['styles'].items():
            if k in ('Monitor','Ideal'):s.setdefault('extension',8.)
            box=QGroupBox(k);self.form.addRow(box);old=self.form;self.form=QFormLayout(box)
            for key in s:
                if self.simple and key=='visible' and k in ['Straight','Monitor','Zone','Ball','Putting','Target','Heading','Advice','Stance','Backstroke']:continue
                self.field(key,key,obj=s)
            self.form=old
        self.page('Swing replay')
        self.slider=QSlider(Qt.Horizontal);self.slider.sliderMoved.connect(self.seek);self.form.addRow(self.slider)
        for l,fn in [('Capture swing',self.trigger),('Play',self.play),('Pause / resume',self.pause),('Previous frame',lambda:self.seek(self.index-1)),('Next frame',lambda:self.seek(self.index+1)),('Save MP4',self.encode),('Discard selected clip',self.discard),('Close playback',self.finish)]:self.btn(l,fn)
        self.list=QListWidget();self.list.setMaximumHeight(95);self.form.addRow(self.list);self.list.itemClicked.connect(self.select)
        self.field('display','Output',['In app']+list(self.displays));self.field('speed','Speed',['1','0.5','0.25'])
        for k in ['pre','post','delay','loops','guides','retain','folder','motion','sensitivity','mic','level']:self.field(k,k)
        c.setdefault('ballTrigger',False);self.field('ballTrigger','White ball departure')
        self.ballCount=0;self.delayed=None
        self.label('Motion threshold is % of image changed. Mic level is peak 0–1. Retain 0 disables automatic MP4 deletion.')
        self.page('Performance');self.metrics=QLabel();self.form.addRow(self.metrics)
        self.page('Settings')
        if not self.simple:
            self.field('hotkey','Global capture',[f'F{i}' for i in range(1,13)])
            self.field('auto','Start on launch')
        self.field('tray','Minimize to tray');self.field('port','Port on restart')
        self.label('OBS Browser Source • 1920 × 1080');self.url=QLineEdit();self.url.setReadOnly(True);self.form.addRow(self.url)
        for s in self.displays.values():self.label(f'{s.name()}   {s.geometry().getRect()}')
        self.btn('Export profile and style preset',self.backup);self.btn('Import profile and restart',self.restore)
        self.btn('Open data and logs',lambda:os.startfile(root))
        self.btn('Exit',self.close)
        self.page('SGT')
        self.label('After each shot / floor projector')
        for key,title in floor_shots.OPTIONS.items():
            c.setdefault(key,True)
            self.field(key,title)
        c.setdefault('floorClubStats',False)
        self.field('floorClubStats','Statistics show club data (speed, face, attack)')
        self.label('Red and blue are measured from your saved straight direction. Lines stay until the next confirmed ball or monitor move. Statistics and horizontal impact (mm) clear after 8 seconds or sooner if a new ball is confirmed.')
        self.label('Element connection')
        self.sgtInfo=QLabel();self.sgtInfo.setWordWrap(True);self.form.addRow(self.sgtInfo)
        self.label('Element events are primary. Keep SGT open in Chrome for Club Data, club selection and backup. Position assistance learns from single, stationary balls in different spots.')
        for k,title in sgt.OPTIONS.items():self.field(k,'Compact shot summary (6 seconds)' if k=='sgtFeedback' else title)
        self.label('Shot results show speed, horizontal angle and SGT distance for 6 seconds. SGT distance may differ from PurePlay.')
        self.label('Auto-calibration uses flat 10 stimp putts. Wait for three consistent rolls with a single visible resting ball. Turn it off to return to your manual marks.')
        self.positions=PositionMap();self.feedData={}
        c.setdefault('useElementPositions',True)
        self.field('useElementPositions','Use verified Element positions')
        self.label('Pureplay shot data / optional')
        c.setdefault('pureplay',False)
        self.field('pureplay','Use Pureplay shot data')
        c.setdefault('floorBefore',True)
        self.field('floorBefore','Show pin, slope, wind and lie before each shot')
        c.setdefault('clubAuto',False)
        self.field('clubAuto','Turn Club Data off for putts in Pureplay')
        self.btn('Connect to Pureplay',lambda:self.reader.retry())
        self.label('Only for playing in Pureplay. In Pureplay, open Settings > Accessories, set Allow apps from to This PC, then approve Golf Sim Vision as read-only. Element still tracks the ball, and takes over shots when Pureplay is closed or at its menu. Face angle comes only from Pureplay.')
        self.reader=sgt.Reader(c)
        self.cameraBar=QWidget();bar=QHBoxLayout(self.cameraBar);bar.setContentsMargins(0,0,0,0);v.addWidget(self.cameraBar)
        if self.simple:
            for i in [5,6,7]:self.tabs.setTabVisible(i,False)
            self.tabs.setTabText(4,'Graphics');self.tabs.setTabText(2,'Recalibrate')
            self.title.setText('GOLF SIM VISION   /   Floor alignment')
            self.screens=simple.Screens(self,nav)
            self.ready();self.screens.go('play');self.note.setText('')
        for l,fn in [('Start camera',self.start),('Stop camera',self.stop)]+([] if self.simple else [('Capture replay',self.trigger),('Return to live',self.finish)]):
            b=QPushButton(l);b.clicked.connect(lambda _,f=fn:f());bar.addWidget(b)
        self.tray=QSystemTrayIcon(self.windowIcon(),self);menu=QMenu(self);menu.addAction('Show',self.reveal);menu.addAction('Exit',self.close)
        self.tray.setContextMenu(menu);self.tray.activated.connect(self.reveal);self.tray.show()
        self.server=serve(self,c['port']);self.url.setText(f"http://127.0.0.1:{self.server.server_port}/overlay")
        if c['port'] and self.server.server_port!=c['port']:self.note.setText(f"Port {c['port']} is in use by another program. The OBS and Tee Time links use {self.server.server_port} until Vision restarts.")
        self.timer=QTimer(self);self.timer.timeout.connect(self.update_all);self.timer.start(33)
        if not self.simple:self.hot()
        self.render()
        if c['auto'] and not self.tee_paused:self.start()
    def ready(self):
        c=self.c
        live=self.cam.running and self.cam.frame is not None and clock()-self.cam.t<2
        matched=self.track.startswith('Match') or getattr(self,'verified',False)
        steps=[
          (live,'Start the camera','Start camera','Start the camera above the mat. Vision asks which camera to use the first time.'),
          ('H' in c,'Mark the mat','Mark mat corners','Measure the mat in inches, then click its four corners in the picture. You can drag any corner before saving.'),
          ('P' in c,'Map the floor projector','Map the projector','Turn on the floor projector and clear the mat. Vision projects dots, reads them with the camera and does the rest. It takes a few seconds.'),
          (c.get('aimSet'),'Point toward the screen','Set target direction','Click two points on a straight line toward the impact screen. Start near the ball. Farther apart is more accurate.'),
          (c['refs'],'Teach the launch monitor','Measure and mark monitor','Put the monitor where you normally use it, with nothing covering it. Leave it still through the next step.'),
          (c.get('zoneCorners'),'Mark four readable ball spots','Teach four ball corners','Put one white ball at each corner of the area the monitor can read. Any corner can be adjusted later on its own.'),
          (c['tracking'] and not c['lock'] and matched,'Check automatic tracking','Enable tracking','Clear the view of the monitor. Wait for a match and check the projected lines.')]
        i=next((n for n,s in enumerate(steps) if not s[0]),len(steps))
        self.stage=i;self.stage_name=steps[i][1] if i<7 else ''
        self.checklist.setText('<table cellspacing="5">'+''.join(
            f'<tr><td style="color:{color}">{mark}</td><td style="color:{color}">{n+1}. {s[1]}</td></tr>'
            for n,s in enumerate(steps) for color,mark in [('#66e2bf','✓') if s[0] else ('#ffdb86','▶') if n==i else ('#a2b4c4','○')])+'</table>')
        label,guide=steps[i][2:] if i<len(steps) else ('','Check the outline and ball spot before playing. Next time, just open the app and wait for tracking.')
        title=f'Step {i+1} of 7' if i<7 else advice(c)
        if i==0 and self.cam.running:
            label='';guide='Waiting for camera video. If it stays blank, check the Camera tab.'
        elif i==6:
            if c['lock']:label='Unlock and start tracking'
            elif c['tracking']:label='Check monitor again'
        if self.mode=='Pattern':
            label='Detect checkerboard';guide='When you see the full board on the mat, click Detect. If it fails, use manual mapping under Recalibrate.'
        if self.zone_edit:
            title='Adjust the hitting area';guide=self.zone_guide();label=''
        elif self.learning:
            title=f'Ball {len(self.ballPoints)+1} of 4';guide=self.note.text();label=''
        elif self.job=='Sample':
            title='Learn ball';guide='Click the center of the ball. Right-click to cancel.';label='Cancel selection'
        elif self.job=='Putt':
            title=f'Mark the {self.puttFeet} ft in-game putt';guide='Click the center of the stopped ball. Its distance along the putting line will be saved. Right-click to cancel.';label='Cancel selection'
        elif self.job=='Element':
            title='Confirm Spectrum Element'
            guide='The arrow follows the long side. Click the short end nearest the impact screen, then confirm. Right-click to cancel.'
            label='Confirm monitor and direction'
        elif self.job:
            order=calibrate.POINTS[self.job];n=len(self.points)
            if i==7:title=dict(Floor='Adjust the mat corners',Target='Adjust the direction').get(self.job,'Mark the points')
            if n<len(order):
                guide=f'Click {n+1} of {len(order)} in the picture: {order[n]}. Drag a mark to adjust it.'
                if self.job=='Reference':guide+=' Use the top face. Front is the end pointing toward the screen.'
            else:guide='Check each mark. Drag any that are off, then click Save under the picture.'
            label=''
        if i==7 and not self.learning and not self.job:
            if self.track.startswith('Uncertain') or clock()<self.steady.until:
                title='Holding position';guide='Waiting for a clear, steady view. Your setup is saved.'
            if not self.direct.isChecked():guide+=' Direct projection is off. Check OBS or turn it on below.'
        self.info.setText(title);self.guide.setText(guide)
        self.step.setText(label);self.step.setVisible(bool(label))
        self.findButton.setVisible(bool(live and c.get('elementTemplate') and i==4 and not self.job and not self.mode))
        self.ballButton.setText(self.ballButton.text() if self.learning else 'Teach four ball corners')
        self.ballButton.setVisible(not self.zone_edit and (self.learning or (i==5 and not self.job and not self.mode)))
        self.boardButton.setVisible(i==2 and not self.job and not self.mode)
        if self.zone_edit:stage,done=5,self.zone_edit.pick
        elif self.learning:stage,done=5,len(self.ballPoints)
        elif self.job in calibrate.POINTS:stage,done=dict(Floor=1,Projector=2,Target=3).get(self.job,4),len(self.points)
        else:stage,done=min(i,6),0
        key=stage,done,c.get('screenEnd')=='left'
        if key!=self.art_key:
            self.art_key=key;art=QPixmap(660,316);art.fill(Qt.transparent);p=QPainter(art)
            QSvgRenderer(QByteArray(calibrate.picture(*key).encode())).render(p);p.end();art.setDevicePixelRatio(2);self.art.setPixmap(art)
        self.bar.refresh()
        if self.screens:self.screens.refresh()
    def zone_status(self):
        c=self.c
        mode=c.get('clubData')
        if mode is None:return 'Club Data unknown'
        label='Club Data '+('on' if mode else 'off')
        if not self.clubLive:label+=' (last known)'
        if c.get('zoneCorners') and c.get('aimSet'):label+=' / '+zone_source(c)[2]
        return label
    def zone_labels(self):
        if not hasattr(self,'zoneButtons'):return
        c=self.c
        hand=monitor_side(c) if c.get('aimSet') else 'Setup'
        self.zoneInfo.setText(hand+' / '+self.zone_status())
        for key,b in self.zoneButtons.items():
            action='Reteach' if key in c.get('hittingZones',{}) else 'Teach'
            b.setText(action+' '+key.replace(':',' / Club Data '))
    def teach_slot(self,hand,mode):
        if self.job or self.mode or self.learning or self.auto_floor:
            self.note.setText('Finish or cancel the current calibration first.');return
        if not self.c.get('aimSet') or monitor_side(self.c)!=hand:
            self.note.setText('Wait for Vision to track the Element as '+hand+'.');return
        if self.reader.get().get('clubData') is not mode:
            self.note.setText('Open SGT and set Club Data '+('on' if mode else 'off')+'.');return
        if not self.cam.running or self.cam.frame is None:
            self.note.setText("Start Vision first.");return
        self.redo_balls()
    def redo_balls(self):
        if not self.c['refs'] or not self.c.get('P') or not self.c.get('aimSet'):
            self.note.setText('Complete the first five steps on Start here first.');return
        self.open_tab(0);self.ball_step()
    def show_welcome(self):
        if self.job or self.mode or self.learning or self.auto_floor:self.note.setText('Finish or cancel the current step first.');return
        self.questions=welcome.Welcome(self);self.questions.open()
    def mark_monitor(self):
        if self.job or self.mode or self.learning or self.auto_floor:raise ValueError('Finish or cancel the current step first.')
        self.live();self.lockBox.setChecked(False)
        if self.ask_sizes([('width','Width of the end facing the screen'),('length','Length, front to back'),('height','Height from the mat to its top')]):self.begin('Reference')
    def edit_zone(self):
        """Adjust the saved hitting area one corner at a time."""
        c=self.c
        if self.job or self.mode or self.learning or self.auto_floor:raise ValueError('Finish or cancel the current step first.')
        if not (c.get('refs') and c.get('H') and c.get('P') and c.get('aimSet') and c.get('zoneCorners')):raise ValueError('Mark the four ball spots first.')
        self.check_size();self.live()
        if c['tracking'] and not c['lock'] and not self.track.startswith(('Match','Housing')):
            raise ValueError('Vision cannot see the monitor clearly. Clear the view, then try again.')
        current=self.reader.get().get('clubData')
        if current is None and c.get('hittingZones'):raise ValueError('Open SGT first. Each side and Club Data setting has its own hitting area.')
        slot=None
        if current is not None:c['clubData']=current;slot=zone_key(monitor_side(c),current)
        self.learning=True;self.ballPoints=[];self.anchor=c['pose'][:];self.zoneSlot=slot
        self.zone_edit=calibrate.ZoneEdit(c,zone(c),self.anchor,slot,zone_source(c)[2])
        self.tabs.tabBar().setEnabled(False);self.pattern('')
        self.note.setText('Keep the monitor still. Nothing changes until you save.');self.ready()
    def zone_guide(self):
        e=self.zone_edit
        if e.blank:return 'Looking for the ball…'
        text='Pick the corner that is off, 1 to 4. The yellow one is selected on the floor too.\n\nDrag it in the picture, use the arrows, or put a ball where it should be and click Use the ball.\n\nThe other corners stay put.'
        if e.slot:
            hand,mode=e.slot.split(':');text+=f'\n\nThis is the {hand}, Club Data {mode} area.'
            if e.source!='saved':text+=' It is using another area until you save.'
        return text
    def redraw_zone(self):
        self.graphic=self.drawing();self.draw_floor();self.ready()
    def zone_pick(self,i):
        if self.zone_edit and not self.zone_edit.blank:self.zone_edit.pick=i;self.redraw_zone()
    def zone_nudge(self,dx,dy):
        e=self.zone_edit
        if not e or e.blank:return
        if not e.nudge(dx,dy):self.note.setText('That would fold the hitting area. Move another corner first.')
        self.redraw_zone()
    def zone_ball(self):
        """Darken the floor for a moment, then move the selected corner to the ball."""
        e=self.zone_edit
        if not e or e.blank:return
        e.blank=True;self.redraw_zone();started=clock()
        def look():
            if self.zone_edit is not e:return
            e.blank=False
            try:
                frame=self.live();point=ball_pixel(self.c,frame) if self.cam.t>started+.35 else None
                if point is None:self.note.setText('No single white ball found. Leave one ball in view, or drag the corner instead.')
                else:
                    e.remember()
                    if e.move(floor(dict(self.c,height=.84),[point],True)[0]):self.note.setText(f'Corner {e.pick+1} moved to the ball.')
                    else:e.history.pop();self.note.setText(f'The ball is not near corner {e.pick+1}. Check which corner is yellow.')
            except ValueError as err:self.note.setText(str(err))
            self.redraw_zone()
        QTimer.singleShot(900,look)
    def undo_mark(self):
        if self.zone_edit:
            if not self.zone_edit.blank:self.zone_edit.undo()
            self.redraw_zone();return
        if self.learning:
            if self.ballPoints:self.ballPoints.pop();self.ball_prompt()
        elif self.points:self.points.pop();self.picked=None
        self.ready()
    def clear_marks(self):self.points=[];self.picked=None;self.ready()
    def cancel_mark(self):
        if self.learning:self.end_ball()
        else:self.pattern('')
        self.note.setText('Canceled. Nothing changed.');self.ready()
    def save_marks(self):
        try:
            if self.zone_edit:self.save_edit()
            else:self.save_points()
        except ValueError as e:self.note.setText(str(e))
        self.ready()
    def save_edit(self):
        e=self.zone_edit
        if e.blank:return
        if e.slot and (self.reader.get().get('clubData') is not self.c['clubData'] or e.slot!=zone_key(monitor_side(self.c),self.c['clubData'])):
            self.end_ball();raise ValueError('Side or Club Data changed. The old area was kept.')
        save_zone(self.c,e.points,e.anchor,e.slot)
        self.end_ball();self.note.setText('Hitting area saved.')
    def find_monitor(self):
        f=self.live().copy();p,s=find_element(self.c,f)
        if p is None:
            self.note.setText('No clear match. Clear the view or mark the monitor manually in step 5.');return
        self.frozen=f;self.job='Element';self.points=[];self.version+=1
        self.box=element_axis(self.c,p)
        self.note.setText('Check the yellow box. Choose the edge facing the impact screen.')
        self.ready()
    def confirm_monitor(self):
        c=self.c
        h,ok=QInputDialog.getDouble(self,'Monitor height','Height from mat to monitor top (inches)',c['height'],.1,c['ceiling']-.1,2)
        if not ok:return
        self.inputs['height'].setValue(h)
        p,s=find_element(c,self.frozen)
        if p is None:return
        seed=c['elementTemplate']
        seed['edge']=(seed.get('edge',0)+int(np.argmin(np.linalg.norm(p-self.box[0],axis=1))))%4
        q=floor(c,self.box,True)
        for k,i in [('width',1),('length',3)]:self.inputs[k].setValue(float(np.linalg.norm(q[i]-q[0])))
        self.inputs['model'].setText('Spectrum Element');c['model']='Spectrum Element'
        c['refs']=[dict(element=True)];c['pose']=pose(c,self.box);c['ideal']=c['pose'][:2]
        self.lockBox.setChecked(False);self.trackingBox.setChecked(True)
        self.pattern('');self.next=0;self.note.setText('Monitor saved. Leave it in place while completing the checklist.')
    def ask_sizes(self,keys):
        dialog=QDialog(self);dialog.setWindowTitle('Enter measurements in inches')
        form=QFormLayout(dialog);boxes={}
        for k,title in keys:
            b=QDoubleSpinBox();b.setRange(.01,1000);b.setValue(self.c[k]);form.addRow(title,b);boxes[k]=b
        ok=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        ok.accepted.connect(dialog.accept);ok.rejected.connect(dialog.reject);form.addRow(ok)
        if not dialog.exec():return False
        for k,b in boxes.items():
            self.inputs[k].setValue(b.value())
        return True
    def project_direct(self,on):
        self.c['directMat']=on
        if not on:self.projector.hide();return
        screen=self.floor_screen()
        if not screen:
            self.direct.setChecked(False);self.note.setText(f'Connect {self.floor_name()} as a separate secondary display.');return
        self.projector.setGeometry(screen.geometry());self.projector.show();self.render()
    def floor_name(self):return self.c.get('floorDisplay') or ('Hichip TV' if self.c.get('P') else 'floor projector')
    def floor_screen(self):
        # Never cover the main display.
        screen=next((s for s in QApplication.screens() if s.name().lower()==self.floor_name().lower()),None)
        return screen if screen and screen!=QApplication.primaryScreen() else None
    def map_projector(self):
        """Measure where the projector lands without the checkerboard."""
        self.check_size();self.live()
        if not self.floor_screen():
            names=[s.name() for s in QApplication.screens() if s!=QApplication.primaryScreen()]
            if not names:raise ValueError('Turn on the floor projector and set Windows to extend the desktop onto it.')
            name,ok=QInputDialog.getItem(self,'Floor projector','Which display is the floor projector?',names,0,False)
            if not ok:return
            self.c['floorDisplay']=name;self.direct.setText('Project directly to '+name)
        self.tee_paused=False;self.direct.setChecked(True)
        if not self.projector.isVisible():self.project_direct(True)
        self.version+=1;self.candidate=None;self.reacquire=False;self.tee_error=''
        self.auto_floor=Calibration(clock(),True);self.floor_result=''
        self.centralWidget().setEnabled(False);self.tee_project()
    def ball_step(self):
        self.check_size()
        if not self.learning:
            current=self.reader.get().get('clubData')
            if current is None and self.c.get('hittingZones'):
                self.note.setText('Open SGT so Vision can read Club Data before teaching.');return
            self.live()
            self.zoneSlot=None
            if current is not None:
                self.c['clubData']=current
                self.zoneSlot=zone_key(monitor_side(self.c),current)
            self.learning=True;self.ballPoints=[];self.anchor=self.c['pose'][:]
            self.tabs.tabBar().setEnabled(False)
            self.cancelBall.show();self.step.hide();self.pattern('');self.ball_prompt()
        elif self.job=='Ball':
            if self.mark is not None:self.take_ball(self.mark)
            else:self.note.setText('Click the center of the ball on the frozen image.')
        else:
            self.frozen=self.live().copy();self.mark=ball_pixel(self.c,self.frozen);self.job='Ball'
            self.ballButton.setText('Confirm marked ball' if self.mark else 'Click ball in preview')
            self.note.setText('Check the yellow circle. Click the actual ball center to correct it. Right-click to retry.')
    def ball_prompt(self):
        self.job='';self.mark=None
        corner=['top left','top right','bottom right','bottom left'][len(self.ballPoints)]
        self.ballButton.setText(f'Locate ball {len(self.ballPoints)+1}/4 • {corner}')
        self.note.setText('Keep monitor still. Place one ball at the '+corner+' readable corner in the camera view. Check the monitor reads it, then click Locate.')
    def take_ball(self,p):
        if self.zoneSlot and (self.reader.get().get('clubData') is not self.c['clubData'] or
                              self.zoneSlot!=zone_key(monitor_side(self.c),self.c['clubData'])):
            self.end_ball();self.note.setText('Side or Club Data unavailable or changed. Previous corners kept.');return
        self.ballPoints.append(list(p))
        if len(self.ballPoints)<4:self.ball_prompt();self.ready();return
        try:learn_zone(self.c,self.ballPoints,self.anchor,self.zoneSlot)
        finally:self.end_ball()
        self.note.setText('Hitting area saved. If one corner is off, use Something changed > The hitting area is off to move just that one.')
    def end_ball(self):
        self.steady=Steady()
        self.tabs.tabBar().setEnabled(True)
        self.learning=False;self.zone_edit=None;self.cancelBall.hide();self.ballButton.setText('Teach four ball corners')
        self.zoneSlot=None;self.zone_labels()
        self.pattern('');self.ready()
    def next_step(self):
        if self.job=='Element':self.confirm_monitor()
        elif self.job:self.pattern('');self.note.setText('Selection canceled')
        elif self.mode=='Pattern':self.project()
        elif self.stage==0:
            if self.c['source']=='Demo':
                box=self.inputs['source'];names=[box.itemText(i) for i in range(box.count())]
                name,ok=QInputDialog.getItem(self,'Camera','Which camera looks down at the mat?',names,next((i for i,n in enumerate(names) if n not in ('Demo','File')),0),False)
                if not ok:return
                box.setCurrentText(name)
            self.start()
        elif self.stage==1:
            self.live()
            if self.ask_sizes([('matWidth','Mat width, left to right in the picture'),('matLength','Mat depth, top to bottom in the picture'),('ceiling','Camera height above the mat')]):
                # Assume the camera hangs over the middle. Advanced has exact offsets.
                self.inputs['footX'].setValue(self.c['matWidth']/2);self.inputs['footY'].setValue(self.c['matLength']/2)
                self.begin('Floor')
        elif self.stage==2:self.map_projector()
        elif self.stage==3:self.begin('Target')
        elif self.stage==4:
            self.mark_monitor()
        elif self.stage==6:
            self.lockBox.setChecked(False);self.trackingBox.setChecked(True);self.next=0
        self.ready()
    def tune_edge(self):
        side=monitor_side(self.c)
        trim=self.c.setdefault('edgeTrim',{}).setdefault(side,{})
        original=trim.copy()
        dlg=QDialog(self);dlg.setWindowTitle(side+' • White monitor guide')
        form=QFormLayout(dlg)
        form.addRow(QLabel('Keep the monitor still. Match the white line to its base.'))
        self.tuning=True;self.version+=1;self.render()
        def adjust(key,value):
            trim[key]=value
            self.graphic=svg(self.floor_config());self.draw_floor()
        for key,label,step in [('away','Away from mat (+) / toward mat (−) in',.125),('along','Toward screen (+) / away (−) in',.125),('degrees','Clockwise (+) / counterclockwise (−) °',.25),('lengthChange','Longer (+) / shorter (−) in',.125)]:
            box=QDoubleSpinBox();box.setDecimals(3);box.setRange(-20,20);box.setSingleStep(step)
            box.setValue(trim.get(key,0));box.valueChanged.connect(lambda v,k=key:adjust(k,v))
            form.addRow(label,box)
        buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept);buttons.rejected.connect(dlg.reject);form.addRow(buttons)
        if not dlg.exec():self.c['edgeTrim'][side]=original
        self.tuning=False;self.render()
    def page(self,title):
        sc=QScrollArea();sc.setWidgetResizable(True);body=QWidget();sc.setWidget(body);self.form=QFormLayout(body)
        self.pages.addWidget(sc);self.tabs.addTab(QWidget(),title);self.tabs.setFixedHeight(48)
    def show_tab(self,i):
        # The numbered pages belong to Advanced.
        self.pages.setCurrentIndex(i)
        if self.screens and self.screens.name!='advanced':self.screens.go('advanced')
    def open_tab(self,i):
        # The simple screens show each setup step themselves.
        if self.screens and self.screens.simple():self.screens.refresh()
        else:self.tabs.setCurrentIndex(i)
    def shown_tab(self):
        if self.screens and self.screens.simple():return 4 if self.screens.name=='look' else 0
        return self.tabs.currentIndex()
    def restore_backup(self):self.restore(root/'backups')
    def choose_straight(self,mode):
        try:set_straight(self.c,mode)
        except ValueError as e:
            with QSignalBlocker(self.straightSource):
                self.straightSource.setCurrentText(self.c.get('straightSource','Manual'))
            self.note.setText(str(e));return
        self.render()
        self.note.setText(f'Straight • {mode} • {target(self.c):.2f}°')
    def reset_straight(self):
        set_straight(self.c,'Manual')
        with QSignalBlocker(self.straightSource):self.straightSource.setCurrentText('Manual')
    def btn(self,title,fn):
        b=QPushButton(title);b.clicked.connect(lambda _:fn());self.form.addRow(b)
    def label(self,s):
        l=QLabel(s);l.setWordWrap(True);self.form.addRow(l)
    def field(self,k,title,options=None,obj=None):
        d=self.c if obj is None else obj;val=d[k]
        remap=obj is None and k in ('source','file','rotate','flip','mode','matWidth','matLength')
        def change(v):
            if remap:
                if v==d[k]:return
                if not self.confirm_clear():
                    with QSignalBlocker(w):
                        w.setCurrentText(str(d[k])) if options else w.setValue(d[k])
                    return
            if k in ('source','file','rotate','flip','mode','demoX','demoAngle') and self.cam.running:
                self.stop();self.note.setText('Input changed. Restart capture.')
            if remap:self.invalidate()
            if k=='color' and not re.fullmatch('#[0-9A-Fa-f]{6}',v):return
            d[k]=v
            if k in ('ballMode','leftLayout'):self.steady=Steady()
            if k in ('markerMode','useSideDot'):
                self.version+=1;self.candidate=None;self.angle_reference=None
                if self.cam.running and self.c.get('tracking') and not self.c.get('lock') and self.c.get('refs') and self.c.get('H'):
                    self.reacquire=True;self.next=0
            if k=='hotkey':self.hot()
            if k in ['tracking','lock']:self.version+=1;self.candidate=None
            self.render()
        if options:
            w=QComboBox();w.addItems(list(dict.fromkeys(map(str,[*options,val]))));w.setCurrentText(str(val))
            w.currentTextChanged.connect(lambda x:change(type(val)(x)))
        elif isinstance(val,bool):
            w=QCheckBox();w.setChecked(val);w.toggled.connect(change);setattr(self,k+'Box',w)
        elif isinstance(val,str):
            w=QLineEdit(val);w.editingFinished.connect(lambda:change(w.text()))
        else:
            w=QSpinBox() if isinstance(val,int) else QDoubleSpinBox()
            low=-999 if k in ['x','y','zoneX','zoneY','demoAngle','footX','footY'] else 1024 if k=='port' else 1 if k=='loops' else .01 if k in ['interval','fast','ceiling','shift','turn','matWidth','matLength'] or (obj is None and k in ['width','length']) else 0
            w.setRange(low,1 if k in ['opacity','confidence','level'] else 65535 if k=='port' else 60 if k in ['pre','post','loops'] else 5000)
            w.setValue(val);w.valueChanged.connect(change)
            # Report typed sizes once finished, not after each digit.
            if remap:w.setKeyboardTracking(False)
        w.installEventFilter(self)
        if obj is None:
            if not hasattr(self,'inputs'):self.inputs={}
            self.inputs[k]=w
        else:
            name=next((n for n,s in self.c['styles'].items() if s is obj),None)
            if name:self.styleBoxes[name,k]=w
        self.form.addRow(title,w);return w
    def eventFilter(self,obj,e):
        # Scrolling a page must never change the setting under the pointer.
        if e.type()==QEvent.Wheel:e.ignore();return True
        return super().eventFilter(obj,e)
    def reveal(self,*_):self.showNormal();self.raise_()
    def changeEvent(self,e):
        if e.type()==QEvent.WindowStateChange and self.isMinimized() and self.c['tray']:QTimer.singleShot(0,self.hide)
        super().changeEvent(e)
    def hot(self):
        u=ctypes.windll.user32;u.UnregisterHotKey(int(self.winId()),42)
        if not u.RegisterHotKey(int(self.winId()),42,0x4000,111+int(self.c['hotkey'][1:])):self.note.setText('Shortcut unavailable')
    def nativeEvent(self,typ,msg):
        if ctypes.wintypes.MSG.from_address(int(msg)).message==786:self.trigger();return True,0
        return super().nativeEvent(typ,msg)
    def closeEvent(self,e):
        if self.saving:self.note.setText('Wait for export to finish');e.ignore();return
        self.stop();self.reader.close();save(self.c);self.server.shutdown();self.tray.hide();QApplication.quit()
    def act(self,k):
        if self.auto_floor and k not in ('stop','tee/stop'):
            # Leave the running calibration, its status and its result alone.
            logging.info('Ignored %s during floor calibration',k);return
        if k.startswith('tee/'):
            self.tee_error=''
            try:self.tee_action(k[4:])
            except Exception as e:
                self.tee_error=str(e);logging.exception('Tee Time')
            self.tee_revision+=1
            self.tee_update()
            return
        if k.startswith('tracking'):self.trackingBox.setChecked(k.endswith('enable'))
        elif k in ['overlay/lock','overlay/unlock']:self.lockBox.setChecked(k=='overlay/lock')
        else:{'start':self.start,'stop':self.stop,'overlay/refresh':self.render,'replay/play':self.play,'replay/save':self.encode,'replay/trigger':self.trigger,'calibration/start':lambda:self.pattern('Pattern')}[k]()
    def tee_action(self,key):
        if self.auto_floor and key!='stop':
            raise RuntimeError('Floor calibration is already running.')
        pages={'show':0,'graphics':4,'camera':1,'calibration':2,'sgt':8}
        if key in pages:
            self.reveal()
            if self.screens and key!='camera':self.screens.go(dict(show='play',graphics='look',calibration='fix',sgt='data')[key])
            else:self.tabs.setCurrentIndex(pages[key]);self.show_tab(pages[key])
            return
        if self.job or self.mode or self.learning or getattr(self,'tuning',False) or self.saving:
            raise RuntimeError('Finish the current Vision setup or export first.')
        if key=='stop':
            self.tee_paused=True;self.stop();self.projector.hide()
            return
        if not self.simple:raise RuntimeError('Open Vision in floor mode first.')
        if not self.c['refs'] or 'H' not in self.c or not self.c.get('zoneCorners'):
            raise RuntimeError('Complete hitting area setup in Vision first.')
        if not self.cam.running:self.start()
        if not self.cam.running:raise RuntimeError('Camera is releasing. Retry in a moment.')
        self.tee_paused=False
        if key in ('align','reset'):self.floorShot.reset()
        if key=='align':
            if not self.c.get('directMat') or not self.c.get('P') or not (self.c.get('stripFit') or self.c.get('floorPoints')):
                raise RuntimeError('Turn on direct floor projection and check floor setup.')
            self.version+=1;self.candidate=None;self.reacquire=False
            self.auto_floor=Calibration(clock());self.floor_result=''
            self.centralWidget().setEnabled(False)
            self.tee_project()
            return
        self.lockBox.setChecked(False);self.trackingBox.setChecked(True)
        if key=='reset':
            # Discard stale frames and candidates, not the saved geometry or offsets.
            self.version+=1;self.steady=Steady();self.verified=False
            self.candidate=None;self.confirmations=0;self.reacquire=True
            self.track='Recalculating';self.monitorStamp=self.cam.t
            self.until=clock()+12;self.next=0
            self.render()
        self.tee_project()

    floor_time=staticmethod(clock)

    def show_test_frame(self,frame):
        self.projector.setPixmap(pix(frame))

    def advance_floor(self,t):
        run=self.auto_floor;finished=False
        try:
            self.tee_project()
            if self.cam.running and self.job=='' and self.mode=='':
                data=self.reader.get()
                self.sgtState=data['state']
                self.sync_club(data)
            if not run.advance(self,t):
                self.status.setText(run.phase)
                if self.screens:self.screens.refresh()
                return
            # Commit all measured geometry together only after a stable match.
            previous=copy.deepcopy(self.c)
            updated=dict(self.c,**run.updates)
            if not run.map_only:
                updated.update(tracking=True,lock=False)
                set_straight(updated,updated.get('straightSource','Manual'))
            svg(updated)
            save(previous,root/'before-auto-floor.json')
            save(updated)
            self.c.update(updated)
            if run.map_only:
                finished=True;self.floor_result=run.note or 'Projector mapped.';self.note.setText(self.floor_result);return
            self.steady=run.steady
            self.verified=True
            self.track=f'Match {run.matches[-1][1]:.0%}'
            self.next=clock()+.5
            self.angle_reference=None;self.angle_after=clock()+.55
            self.monitorStamp=self.cam.t
            self.floor_result=f'{len(run.grid[0])} dots • strip and monitor aligned • '+(run.note or 'ball found')
            self.lockBox.setChecked(False);self.trackingBox.setChecked(True)
            self.note.setText(self.floor_result)
            finished=True
        except Exception as e:
            finished=True
            logging.exception('Automatic floor alignment')
            self.tee_error='Floor calibration stopped. '+str(e)
            self.note.setText(self.tee_error)
        finally:
            if finished:
                self.auto_floor=None
                self.centralWidget().setEnabled(True)
                self.graphic=self.drawing()
                self.draw_floor()
                if self.simple:self.ready()
            self.tee_update()

    def tee_project(self):
        if not self.simple or not self.c.get('directMat') or self.tee_paused:return
        screen=self.floor_screen()
        if not screen:self.projector.hide();return
        if not self.direct.isChecked():self.direct.setChecked(True)
        elif not self.projector.isVisible() or self.projector.geometry()!=screen.geometry():
            self.projector.setGeometry(screen.geometry());self.projector.show();self.draw_floor()

    def tee_update(self):
        worker=self.cam.worker
        self.tee_status=dict(app='Golf Sim Vision',revision=self.tee_revision,error=self.tee_error,
            phase=self.auto_floor.phase if self.auto_floor else '',floorResult=self.floor_result,
            running=self.cam.running,released=not (worker and worker.is_alive()),
            live=self.cam.running and self.cam.frame is not None and clock()-self.cam.t<2 and not self.size_changed(),
            camera=self.cam.status,tracking=self.track if self.c['tracking'] else 'Manual',
            locked=self.c['lock'],resetting=self.reacquire,projecting=self.projector.isVisible(),
            headingQuality=getattr(self,"dot_detail","Waiting"),eventSource=self.feedData.get('source'),elementPosition=self.feedData.get('point'),
            zoneStatus=self.zone_status(),direct=self.c.get('directMat',False),sgt=self.sgtState,ball=self.steady.ball,
            side=monitor_side(self.c) if self.c.get('aimSet') and self.c['refs'] else 'Setup',
            pose=list(self.c['pose']),fps=self.cam.fps,shots=self.session.count)

    def render(self):
        self.graphic=self.drawing();self.store()
        self.draw_floor()
    def store(self):
        try:save(self.c)
        except OSError:
            logging.exception('Settings not saved');self.note.setText('Settings could not be saved. Vision will retry on the next change.')
    def drawing(self):
        return self.zone_edit.svg() if self.zone_edit else svg(self.floor_config(),self.mode)
    def draw_floor(self):
        if self.projector.isVisible():
            p=QPixmap(1920,1080);p.fill(Qt.black);a=QPainter(p)
            QSvgRenderer(QByteArray(self.graphic.encode())).render(a);a.end();self.projector.setPixmap(p)
    def before(self,t):
        # Lining up only: a finished shot keeps the panel until its time is up.
        if not self.c.get('floorBefore') or self.floorShot.shot and t<self.floorShot.until:return None
        course=floor_shots.before_shot(self.feedData)
        return dict(course=course,side=monitor_side(self.c),layout=floor_shots.panel_layout(self.c)) if course else None
    def floor_config(self):
        c=self.c
        if getattr(self,'tuning',False):
            return dict(c,outline=False,styles={'Monitor':dict(c['styles']['Monitor'],visible=True)})
        if not self.learning and c.get('zoneCorners'):
            c=dict(c,before=self.before(clock()),floorShot=self.floorShot.view(c,clock()),redZone=c.get('sgtRed') and self.sgtState=='Find Ball',
                   shotLabel=self.session.feedback if c.get('sgtFeedback') else '')
        if c.get('followBall') and self.steady.ball is not None:c=dict(c,activeBall=self.steady.ball)
        if c.get('sgtGate'):
            c=dict(c,ring=self.steady.ring if self.sgtState=='Detected' and c.get('followBall') else None)
            # The same confirmed center drives the ball, putt and backstroke.
            c['activeBall']=c['ring']
            if c['ring'] is not None:
                self.steady.last_putt=(list(c['ring']),screen_angle(c),target(c))
            elif c.get('followBall') and self.steady.last_putt is not None:
                c['heldPutt']=self.steady.last_putt
        if self.learning:c=dict(c,outline=False)
        if self.learning or self.simple and not (c['refs'] and c.get('aimSet') and c.get('zoneCorners')):
            return dict(c,styles={k:dict(s,visible=bool(k=='Monitor' and c['refs'] and s['visible'] and not self.learning)) for k,s in c['styles'].items()})
        return c
    def size_changed(self):
        shape=self.c.get('shape');f=self.cam.frame
        return bool(shape and f is not None and list(f.shape[1::-1])!=list(shape))
    def check_size(self):
        if self.size_changed():raise ValueError('Camera picture size differs from your calibration. Stop and start the camera first.')
    def confirm_clear(self):
        if not self.c.get('H'):return True
        return QMessageBox.question(self,'Clear saved calibration?','This clears the floor map, projector map, monitor setup and hitting areas. You will need to calibrate again.\n\nA backup will be saved first. Continue?',
            QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes
    def clear_references(self):
        if self.confirm_clear():keep_calibration(self.c);self.clearrefs()
    def invalidate(self):
        keep_calibration(self.c)
        self.reset_straight()
        self.c.pop('elementTemplate',None)
        for k in ['H','P','lens','shape']:self.c.pop(k,None)
        self.samples=[];self.clearrefs();self.pattern('')
    def clearrefs(self):
        self.steady=Steady();self.verified=False
        self.c.pop('zoneCorners',None)
        self.c.pop('leftZone',None)
        self.c.pop('hittingZones',None)
        self.c.pop('elementPositions',None)
        self.c['refs']=[];self.version+=1;self.track='Manual';self.render()
    def file(self):
        path=QFileDialog.getOpenFileName(self,'Simulation input')[0]
        if path and self.confirm_clear():self.stop();self.invalidate();self.c['file']=path;self.render()
    def scan(self):
        if not self.cam.running and self.c['source'] not in ['Demo','File']:
            for m in modes(self.c['source']):
                v=m.split('=')[0]+'='+str(round(float(m.split('=')[1])))
                if self.modeBox.findText(v)<0:self.modeBox.addItem(v)
    def start(self):
        if self.cam.worker and self.cam.worker.is_alive() and not self.cam.running:
            self.note.setText('Waiting for camera release. Retry Start.');return
        self.tee_paused=False
        self.cam.start();self.note.setText('Verify calibration after moving devices or changing OBS.')
    def stop(self):
        self.floorShot.reset()
        if self.auto_floor:
            self.auto_floor=None;self.centralWidget().setEnabled(True);self.draw_floor()
        self.reacquire=False
        self.steady=Steady();self.verified=False
        self.track='Manual';self.job='';self.candidate=None
        if self.learning:self.end_ball()
        self.cam.stop();self.version+=1;self.pending=None;self.delayed=None;self.finish();self.prev=None
        if self.stream:self.stream.close();self.stream=None
    def backup(self):
        path=QFileDialog.getSaveFileName(self,'Export','Golf.json','JSON (*.json)')[0]
        if path:save(self.c,Path(path))
    def restore(self,folder=''):
        path=QFileDialog.getOpenFileName(self,'Import',str(folder),'JSON (*.json)')[0]
        if path and not self.saving:
            c=load(Path(path));svg(c);save(self.c,root/'previous.json');self.c=c
            QProcess.startDetached(sys.executable,(['--restart'] if getattr(sys,'frozen',False) else [__file__,'--restart']));self.close()
    def ideal(self):self.c['ideal']=self.c['pose'][:2];self.render()
    def live(self):
        if self.cam.frame is None or not self.cam.running or clock()-self.cam.t>2:raise ValueError('Start a live input first')
        return correct(self.c,self.cam.frame)
    def lens(self):
        self.samples.append(board(self.cam.frame));self.note.setText(f'{len(self.samples)} views')
    def fit(self):
        if len(self.samples)<10:raise ValueError('Collect at least ten views')
        rms,K,D,*_=cv.calibrateCamera([np.c_[grid,np.zeros(35,np.float32)]]*len(self.samples),self.samples,self.cam.frame.shape[1::-1],None,None)
        if not self.confirm_clear():return
        self.invalidate();self.c['lens']=[K.tolist(),D.tolist()];self.render();self.note.setText(f'Lens fit RMS {rms:.2f} px')
    def pattern(self,m):
        self.job='';self.mode=m;self.points=[];self.held=self.picked=None;self.version+=1;self.render();self.bar.refresh()
    def start_ball_sample(self):
        if not self.c.get('zoneCorners') or not self.cam.running or self.learning or self.mode or self.job:
            self.note.setText('Finish setup and start live tracking before learning a ball.');return
        self.begin('Sample')
        self.note.setText('Click the center of the ball. Right-click to cancel.')
    def begin_putt(self,n):
        if n==3 and not self.c.get('sixDistance'):
            self.note.setText('Mark a 6 ft in-game putt first.');return
        self.puttFeet=n;self.begin('Putt');self.ready()
    def begin(self,k):
        self.finish()
        if k!='Floor' and 'H' not in self.c:raise ValueError('Calibrate floor first')
        if k!='Floor':self.check_size()
        if k in ['Reference','Manual'] and self.c['lock']:raise ValueError('Unlock first')
        self.frozen=self.live().copy();self.job=k;self.points=[];self.held=self.picked=None;self.version+=1
        # Start from the saved marks, so one that is off can be dragged on its own.
        h,w=self.frozen.shape[:2];c=self.c;saved=None
        if k=='Floor' and c.get('shape')==[w,h]:saved=c.get('floorPoints')
        elif k=='Target' and c.get('aimSet'):saved=transform(np.linalg.inv(c['H']),c['target']).tolist()
        if saved and all(0<=x<w and 0<=y<h for x,y in saved):self.points=[list(map(float,p)) for p in saved]
        self.note.setText('Drag a mark to adjust it, or Clear all to click them again.' if self.points else 'Click the points in order. Drag any mark to adjust it. Right-click to undo.')
        self.bar.refresh()
    def click(self,e):
        if self.zone_edit:self.zone_press(e);return
        if not self.job:return
        if self.job=='Ball' and e.button()==Qt.RightButton:self.ball_prompt();return
        if e.button()==Qt.RightButton:
            if self.job in calibrate.POINTS and self.points:self.undo_mark();return
            self.pattern('');self.note.setText('Canceled. Nothing changed.')
            if self.simple:self.ready()
            return
        h,w=self.frozen.shape[:2];x,y,scale=self.picture_point(e,w,h)
        if not (0<=x<w and 0<=y<h):return
        if self.job=='Sample':
            try:sig=learn_ball(self.c,self.frozen,[x,y])
            except ValueError as err:self.note.setText(str(err));return
            self.c['ballSignature']=sig
            self.job='';self.steady=Steady()
            if self.ballChoice.findText('Learned')<0:self.ballChoice.addItem('Learned')
            self.ballChoice.setCurrentText('Learned')
            self.render();self.note.setText('Ball saved. Select Automatic to track other colors.');return
        if self.job=='Putt':
            distance=hole_distance(self.floor_config(),[x,y])
            if (self.puttFeet==3 and distance>=self.c['sixDistance']) or (self.puttFeet==6 and distance<=self.c.get('threeDistance',0)):
                self.note.setText('The 3 ft mark must be closer than the 6 ft mark. Try again.');return
            self.c['threeDistance' if self.puttFeet==3 else 'sixDistance']=distance
            self.sixHoleBox.setChecked(True);self.pattern('')
            self.note.setText(f'Saved the {self.puttFeet} ft in-game reference.');return
        if self.job=='Element':
            mid=self.box.reshape(2,2,2).mean(axis=1)
            self.box=np.roll(self.box,2*int(np.argmin(np.linalg.norm(mid-[x,y],axis=1))),axis=0);return
        if self.job=='Ball':self.take_ball([x,y]);return
        self.held=calibrate.nearest(self.points,[x,y],16/scale)
        if self.held is None:
            if len(self.points)>=len(calibrate.POINTS[self.job]):self.note.setText('All points are marked. Drag one to adjust it, then Save.');return
            self.points.append([x,y]);self.held=len(self.points)-1
        self.picked=self.held
        if self.simple:self.ready()
        else:self.bar.refresh()
    def picture_point(self,e,w,h):
        l=self.preview;scale=min(l.width()/w,l.height()/h)
        return (e.position().x()-l.width()/2)/scale+w/2,(e.position().y()-l.height()/2)/scale+h/2,scale
    def zone_press(self,e):
        edit=self.zone_edit
        if edit.blank or not self.c.get('shape'):return
        if e.button()==Qt.RightButton:self.undo_mark();return
        x,y,scale=self.picture_point(e,*self.c['shape']);i=calibrate.nearest(edit.pixels(),[x,y],24/scale)
        if i is None:self.note.setText('Drag one of the numbered corners.');return
        edit.pick=i;edit.remember();edit.dragging=True;self.redraw_zone()
    def drag(self,e):
        edit=self.zone_edit
        if edit and edit.dragging and not edit.blank:
            x,y,_=self.picture_point(e,*self.c['shape'])
            if edit.move(floor(self.c,[[x,y]])[0]):self.graphic=self.drawing();self.draw_floor()
        elif self.job in calibrate.POINTS and self.held is not None and self.held<len(self.points):
            h,w=self.frozen.shape[:2];x,y,_=self.picture_point(e,w,h)
            self.points[self.held]=[min(max(x,0.),w-1.),min(max(y,0.),h-1.)]
    def drop(self,e):
        self.held=None;edit=self.zone_edit
        if edit and edit.dragging:
            edit.dragging=False
            # Selecting a corner without moving it is not a change to undo.
            if edit.history and np.array_equal(edit.history[-1],edit.points):edit.history.pop()
            self.redraw_zone()
    def save_points(self):
        p=self.points;k=self.job;c=self.c
        if k not in calibrate.POINTS or len(p)!=len(calibrate.POINTS[k]):raise ValueError('Mark every point first.')
        h,w=self.frozen.shape[:2]
        if len(p)==4 and not calibrate.convex(p):raise ValueError('The corners cross over. Drag them into order, or Clear all.')
        if k=='Target' and np.linalg.norm(np.subtract(*p))<20:raise ValueError('Place the two points farther apart.')
        if k in ('Reference','Manual') and c['height']>=c['ceiling']:raise ValueError('The monitor height must be less than the camera height.')
        if k=='Reference':
            if self.simple and c.get('aimSet') and abs((pose(c,p)[2]-target(c)+90)%180-90)>15:
                raise ValueError('Point the monitor straight at the screen, and make point 1 the front left corner.')
            try:found,p=learn_element(c,self.frozen,p) if self.simple else (reference(self.frozen,p),p)
            except ValueError as problem:
                try:found=reference(self.frozen,p)
                except ValueError:raise problem
            if c.get('refs'):keep_calibration(c)
        self.job=''
        if k=='Floor' and c.get('H') and c.get('P') and c.get('aimSet') and c.get('refs') and c.get('zoneCorners') and c.get('shape')==[w,h] and c.get('floorPoints') and calibrate.same_view(c['floorPoints'],p):
            # Same mat, new camera view. Directions, monitor and hitting areas are saved
            # in inches, so only the picture-based measurements are replaced.
            keep_calibration(c)
            c['H']=mapping(p,rect(c['matWidth'],c['matLength']));c['floorPoints']=c['stripSeed']=p
            for old in ('stripFit','edgeFit','elementPositions'):c.pop(old,None)
            self.steady=Steady();self.verified=False;self.candidate=None;self.track='Checking the new view';self.next=0
            self.pattern('');self.note.setText('Mat corners saved. Choose Realign floor to finish.')
            if self.simple and c.get('directMat'):
                self.act('tee/align')
                if self.tee_error:self.note.setText('Mat corners saved. '+self.tee_error)
            return
        if k=='Floor':
            keep_calibration(c)
            self.reset_straight()
            c['stripSeed']=p
            for old in ('stripFit','edgeFit'):c.pop(old,None)
            c['H']=mapping(p,rect(c['matWidth'],c['matLength']));c['shape']=[w,h];c['floorPoints']=p
            c.pop('P',None);c['aimSet']=False;self.clearrefs()
        elif k=='Target':
            self.reset_straight()
            c['target']=floor(c,p).tolist();c['aimSet']=True
        elif k=='Projector':c['P']=mapping(floor(c,p),pattern[[0,6,34,28]])
        else:
            if k=='Reference' and found.get('learned'):c['elementTemplate']=found;c['refs']=[dict(element=True)]
            elif k=='Reference':c['refs'].append(found)
            c['pose']=pose(c,p);self.track='Manual'
            if self.simple and k=='Reference':
                if len(c['refs'])==1:self.ideal()
                self.trackingBox.setChecked(True);self.open_tab(0)
        self.pattern('');self.note.setText(dict(Floor='Mat corners saved.',Target='Direction saved.',Reference='Monitor saved. Leave it still.').get(k,k+' saved.'))
    def project(self):
        self.check_size();c=self.c;p=board(self.live())
        if QMessageBox.question(self,'Board order',f'First detected point {p[0].round()} px. Is this OBS upper left? No reverses both axes.')==QMessageBox.No:p=p[::-1]
        q=floor(c,p);c['P']=mapping(q,pattern);self.pattern('')
        err=np.sqrt(np.mean(np.sum((transform(np.linalg.inv(c['P']),pattern)-q)**2,axis=1)))
        self.note.setText(f'Board fit RMS {err*25.4:.2f} mm / {err:.3f} in. Verify independently.')
    def measure(self):
        x,ok=QInputDialog.getDouble(self,'Verification','Measured inches',12,0,100,3)
        if ok:self.note.setText(f'Side error {x-12:+.3f} in / {(x-12)*25.4:+.2f} mm')
    def diagnostic(self):
        f=self.live().copy();c=self.c
        contours,_=cv.findContours(cv.Canny(f,80,160),cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)
        cv.drawContours(f,[p for p in contours if cv.contourArea(p)>100],-1,(255,150,0))
        for p in c.get('floorPoints',[]):cv.circle(f,tuple(map(int,p)),6,(0,0,255),2)
        cv.putText(f,self.track+' '+str(np.round(c['pose'],2)),(10,30),0,.65,(255,255,255),2)
        path=root/time.strftime('diagnostic-%Y%m%d-%H%M%S.png');pix(f,svg(c,camera=True)).save(str(path));self.note.setText(str(path))
    def trigger(self):
        if self.simple:return
        t=clock()
        if not self.cam.running or not self.cam.buffer or self.pending or t-self.last<max(3,self.c['post']+1):return
        self.pending=self.last=t;self.note.setText('Capturing follow-through…')
    def select(self,item):
        self.finish();self.clip=self.history[self.list.row(item)];self.play()
    def discard(self):
        self.finish()
        for i,v in enumerate(self.history):
            if v is self.clip:self.history.pop(i);self.list.takeItem(i);break
        self.clip=[]
    def play(self):
        if not self.clip:return
        self.finish();self.playing=True;self.index=0;self.round=0;self.paused=False;self.base=clock()
        self.slider.setMaximum(len(self.clip)-1)
        screen=self.displays.get(self.c['display'])
        if screen and screen in QApplication.screens():
            self.tv.setGeometry(screen.geometry());self.tv.show()
    def finish(self):self.tv.hide();self.playing=False
    def seek(self,i):
        if self.playing:self.index=min(len(self.clip)-1,max(0,i));self.paused=True
    def pause(self):
        if self.playing:
            self.paused=not self.paused;self.base=clock()-(self.clip[self.index][0]-self.clip[0][0])/float(self.c['speed'])
    def playback(self,t):
        clip=self.clip;elapsed=(t-self.base)*float(self.c['speed'])
        if not self.paused:
            while self.index+1<len(clip) and clip[self.index+1][0]-clip[0][0]<=elapsed:self.index+=1
        self.slider.setValue(self.index);f=decode(clip[self.index][1])
        if self.c['guides']:f=correct(self.c,f)
        p=pix(f,svg(self.c,camera=True) if self.c['guides'] else '')
        showpic(self.preview,p)
        if self.tv.isVisible():showpic(self.tv,p)
        if not self.paused and elapsed>clip[-1][0]-clip[0][0]+.05:
            self.round+=1
            if self.round>=self.c['loops']:self.finish()
            else:self.index=0;self.base=t
    def encode(self):
        if self.saving or not self.clip:return
        clip=self.clip;c=self.c.copy();self.saving=True
        def worker():
            try:self.notice.emit(export(clip,c))
            except Exception as ex:self.notice.emit(str(ex))
            finally:self.saving=False
        threading.Thread(target=worker,daemon=True).start()
    def housing_view(self):
        # Compare the housing with itself under the same projected lines.
        # The projected border can otherwise bias a stationary template.
        c=self.c
        origin=np.array([c['footX'],c['footY']])
        center=origin+(np.array(c['pose'][:2])-origin)/(1-c['height']/c['ceiling'])
        x,y=np.rint(transform(np.linalg.inv(c['H']),[center])[0]).astype(int)
        roi=self.live()[max(y-30,0):y+30,max(x-42,0):x+42]
        if not roi.size:return None
        return cv.GaussianBlur(cv.cvtColor(roi,cv.COLOR_BGR2GRAY),(3,3),0)

    def monitor_frame(self):
        pair=getattr(self.cam,'hd_pair',None)
        f=self.live()
        cfg=dict(self.c,_usedDots=False)
        if pair is not None and 'H' in cfg and not cfg.get('lens'):
            f,frames=pair
            cfg['_nativeDots']=(frames[-1],np.asarray(cfg['H'])@HD_TO_GRID)
            cfg['_previousDots']=frames[:-1]
        return cfg,f
    def learn_stickers(self):
        if self.learning or self.auto_floor or self.job or self.mode or not self.cam.running or not self.c.get('refs'):
            self.note.setText('Start tracking and finish any open calibration first.');return
        cfg,f=self.monitor_frame()
        if '_nativeDots' not in cfg:
            # Five separate frames from an ordinary camera.
            samples=[];stamps=[]
            def look():
                if not self.cam.running or self.learning or self.job:return
                if self.cam.t not in stamps:
                    stamps.append(self.cam.t);one,frame=self.monitor_frame();samples.append(sticker_points(one,frame,one['pose']))
                if len(samples)<5:QTimer.singleShot(120,look)
                else:self.keep_stickers(samples)
            self.note.setText('Keep the monitor still…');look();return
        frame,H=cfg['_nativeDots']
        try:
            samples=[sticker_points(dict(cfg,_nativeDots=(im,H)),f,cfg['pose']) for im in (*cfg['_previousDots'],frame)]
        except ValueError as exc:
            self.note.setText(str(exc));return
        self.keep_stickers(samples)
    def keep_stickers(self,samples):
        try:ref=dot_reference(samples)
        except ValueError as exc:self.note.setText(str(exc));return
        self.c['dotReference']=ref.tolist()
        self.candidate=None;self.version+=1;self.angle_reference=None;self.next=0
        self.render();self.note.setText('Saved four sticker positions. Target direction unchanged.')
    def accept(self,r):
        self.busy=False;version,p,s,self.ms=r[:4];c=self.c
        marker=r[4] if len(r)>4 else False
        side_dot=r[6] if len(r)>6 else 0
        if version!=self.version or c['lock'] or self.job or self.mode:return
        if clock()<self.steady.until or self.learning:
            self.candidate=None;return
        if p is not None and s<max(.85,c['confidence']):p=None
        if p is not None:self.verified=True
        self.track=f'Match {s:.0%}' if p else 'Uncertain • holding position'
        if p and c.get('aimSet'):
            offset=(p[2]-target(c)+90)%180-90
            self.track+=' / '+('5 dots' if side_dot==1 and marker else '4 dots' if marker else 'housing')+f' {offset:+.2f} deg'
        if self.simple:
            precision=r[5] if len(r)>5 else None
            detail='Heading stability unavailable'
            if p and precision:
                n,sd,calibrated=precision
                detail=('Calibrated fit' if calibrated else 'Sticker axis')+f' / {n} frames'
                if n>=3:detail+=f' / angle SD {sd:.3f} deg'
            elif p and marker:detail='Sticker layout changed. Using corner axis.'
            if c.get('useSideDot') and c.get('markerMode')!='No stickers':
                detail+=' / '+{1:'Ball side confirmed',0:'Side sticker unseen',-1:'Side sticker reversed'}[side_dot]
            self.dotInfo.setText(f'Housing match {s:.0%} / '+detail)
            self.dot_detail=detail
        strict=c.get('markerMode')=='Four required'
        if strict and p is None:self.track='Check four stickers and aim • holding position'
        if side_dot==-1:self.track='Check Element direction / holding position'
        if p is not None and not self.reacquire and weak_rotation(c,p,s,marker):
            self.track=f'Housing {s:.0%} / holding angle for stickers'
            self.candidate=None;return
        confirmed_dots=marker and side_dot==1 and len(r)>5 and r[5] and r[5][2]
        if confirmed_dots and p and len(r)>7 and r[7] is not None:
            # Competing housing templates can disagree on position. Reuse the
            # calibrated anchor when the physical dots themselves stayed still.
            center=np.asarray(r[7])
            last=getattr(self,'accepted_dot_center',None)
            if last is not None and not self.reacquire and np.linalg.norm(center-last)<.16 and np.linalg.norm(np.subtract(p[:2],c['pose'][:2]))<1.6:
                p=[*c['pose'][:2],p[2]]
            if np.linalg.norm(np.subtract(p[:2],c['pose'][:2]))<c['shift'] and (last is None or np.linalg.norm(center-last)>.16):
                self.accepted_dot_center=center
        if (p is not None and not confirmed_dots and not self.reacquire and self.simple and self.projector.isVisible()
                and self.cam.running and self.cam.frame is not None and clock()-self.cam.t<1
                and np.linalg.norm(np.subtract(p[:2],c['pose'][:2]))<c['shift']):
            if clock()<self.angle_after:
                self.candidate=None;return
            image=self.housing_view()
            ref=self.angle_reference
            if image is not None:
                if ref is None or ref.shape!=image.shape:
                    self.angle_reference=image;self.candidate=None;return
                delta=cv.absdiff(image,ref)
                if (delta>7).mean()<.018:
                    self.candidate=None;return
        # Do not let weak matches
        # move the projected edge back and forth on a stationary housing.
        if p is not None and not strict and not confirmed_dots and not self.reacquire and s<.90:
            distance=np.linalg.norm(np.subtract(p[:2],c['pose'][:2]))
            if distance<c['shift'] and abs(wrap(p[2]-c['pose'][2]))<2.25:
                self.candidate=None;return
        if p is None or (not self.reacquire and not moved(c['pose'],p,c)):self.candidate=None;return
        self.until=clock()+c['settle'];self.next=clock()+1/c['fast']
        if not self.reacquire:p=filtered_pose(c['pose'],p,c)
        if self.candidate and not moved(self.candidate,p,dict(c,shift=.31,turn=.7 if strict else 2.2)):
            self.pose_samples.append(p)
            self.confirmations=len(self.pose_samples)
            rotation_only=not self.reacquire and p[:2]==c['pose'][:2]
            if self.confirmations>=(4 if self.reacquire or rotation_only else 3):
                angles=[wrap(x[2]-self.candidate[2]) for x in self.pose_samples]
                p=[float(np.median([x[i] for x in self.pose_samples])) for i in (0,1)]
                p.append(float(wrap(self.candidate[2]+np.median(angles))))
                if not self.reacquire:p=filtered_pose(c['pose'],p,c)
                logging.info('Monitor update %s -> %s, mode=%s, match=%.3f, target=%.2f',c['pose'],p,c.get('markerMode'),s,target(c))
                c['pose']=p;self.candidate=None
                self.accepted_dot_center=np.asarray(r[7]) if confirmed_dots and len(r)>7 and r[7] is not None else None
                self.angle_reference=None;self.angle_after=clock()+.55
                if self.reacquire:
                    self.reacquire=False;self.steady=Steady()
                if c.get('zoneCorners'):self.steady.monitor_changed(c)
                self.render();return
        else:self.candidate=p;self.confirmations=1;self.pose_samples=[p]
        self.track+=' • verifying'
    def monitor(self,t):
        if self.learning or getattr(self,'tuning',False):return
        c=self.c
        stable=self.steady
        if c.get('zoneCorners') and 'H' in c and not (self.job or self.mode or c['lock']):
            if t>=stable.next and stable.stamp!=self.cam.t:
                stable.next=t+(.045 if c.get('quickBall') else .18);stable.stamp=self.cam.t
                frame=self.live()
                allow=not self.reacquire and (not c.get('sgtGate') or self.sgtState=='Detected')
                point=self.feedData.get('point') if c.get('useElementPositions') and self.sgtState=='Detected' else None
                if point and (time.monotonic()-point[0]>2 or not self.clubLive or not getattr(self,'verified',False)):point=None
                if stable.update(c,frame,t,allow,self.positions,point):
                    if self.sgtState=='Detected':self.floorShot.capture(c,stable.ring,t)
                    if point and stable.single and self.positions.learn(c,point,stable.ring):
                        self.store()
                    self.graphic=self.drawing();self.draw_floor()
                if c.get('sgtCal') and self.puttCal.watch(c,frame,t,stable.ball,self.sgtState=='Detected'):
                    self.render()
            if t<stable.until:
                self.candidate=None;self.next=stable.until;return
        if not c['tracking'] or c['lock'] or not c['refs'] or self.busy or t<self.next or self.mode or self.job:return
        if self.monitorStamp==self.cam.t:return
        self.monitorStamp=self.cam.t
        self.next=t+(1/c['fast'] if t<self.until else c['interval'])
        cfg,f=self.monitor_frame();v=self.version;self.busy=True
        cfg['_nearby']=self.simple and not self.reacquire and getattr(self,'verified',False) and c.get('aimSet') and 'H' in c
        if cfg['_nearby'] and self.candidate is not None and c.get('useSideDot'):
            # Check the tentative location first without moving the actual overlay.
            cfg['pose']=list(self.candidate)
        def work():
            try:p,s=track_element(cfg,f)
            except Exception:logging.exception('Tracking');p,s=None,0
            self.result.emit((v,p,s,round(1000*(clock()-t)),cfg.get('_usedDots',False),cfg.get('_precision'),cfg.get('_sideDot',0),cfg.get('_dotCenter')))
        threading.Thread(target=work,daemon=True).start()
    def sync_club(self,data):
        value=data.get('clubData')
        self.clubLive=value is not None
        if self.learning and self.zoneSlot and value is not self.c.get('clubData'):
            self.end_ball();self.note.setText('Club Data changed or unavailable. Previous corners kept.')
        if self.clubLive and self.c.get('clubData') is not value:
            # Vision's own switch comes between shots, so keep the last result showing.
            if data.get('clubAuto') is not value:self.floorShot.reset()
            self.c['clubData']=value
            self.steady=Steady()
            self.lastSGT=None
        self.zone_labels()
    def update_sgt(self,t):
        c=self.c;data=self.reader.get()
        self.sync_club(data)
        previous=self.sgtState
        if previous=='Detected' and self.steady.ring is not None and not self.floorShot.shot:
            self.floorShot.capture(c,self.steady.ring,t)
        self.sgtState=data['state'] if any(c.get(k) for k in (*sgt.OPTIONS,*floor_shots.OPTIONS)) else 'Off'
        if c.get('sgtGate') and previous!=self.sgtState:
            self.steady.ring=None;self.steady.next=0
            if not c.get('quickBall') or self.sgtState!='Detected':
                self.steady.samples=[]
                if c.get('quickBall'):self.steady.ball=None
        self.feedData=data
        fresh=self.session.update(data,c,t)
        # Pureplay's terms exclude calibration, so only Element putts teach the roll scale.
        if fresh and c.get('sgtCal') and data.get('shotSource')!='Pureplay':self.puttCal.shot(data,t)
        if fresh and self.cam.running and c.get('aimSet') and not (self.learning or self.mode or self.job):
            self.floorShot.begin(c,data,t)
        elif self.sgtState=='Detected' and previous!='Detected' and self.floorShot.shot:
            self.floorShot.reset()
        self.floorShot.update(c,data,t)
        msg=f'SGT  •  {self.sgtState}'
        msg+=' / '+data.get('source','Waiting')
        msg+='\n'+self.zone_status()
        if data.get('pureplay'):
            msg+='\nPureplay  •  '+data['pureplay'];info=data.get('course') or {}
            detail=[str(info[k]) for k in ('club','lie') if k in info]
            if 'distance' in info:detail.append(f"{info['distance']/.9144:.0f} yd to hole")
            if 'wind' in info:detail.append(f"wind {info['wind']*2.23694:.0f} mph")
            if detail:msg+='\n'+'  /  '.join(detail)
            if c.get('clubAuto'):msg+=f"\nAutomatic Club Data  •  {data.get('clubNote')}"
        point=data.get('point')
        if point:msg+=f'\nElement raw x {point[1]:.1f}   distance {point[2]:.2f}'
        if c.get('useElementPositions') and c.get('aimSet'):
            count=len(c.get('elementPositions',{}).get(self.positions.key(c),[]))
            msg+=f'\nPosition matches {count} / {self.positions.note}'
        if 'speed' in data:
            msg+=f"\nLast shot {data['speed']:.1f} mph"
            for key,title in [('hla','HLA'),('vla','VLA'),('spin','rpm'),('carry','carry yd'),('yards','total yd'),('clubSpeed','club mph'),('clubPath','path'),('clubFace','face'),('clubAoA','attack')]:
                if key in data:msg+=f"   {title} {data[key]:.1f}"
        if c.get('sgtShots'):msg+=f'\nNew shots this session  {self.session.count}'
        if c.get('sgtCal'):msg+=f'\n{self.puttCal.note}\nConsistent roll scale  '+(f"{c['sgtScale']:.2f} in/ft" if c.get('sgtScale') else 'Learning')
        self.sgtInfo.setText(msg)
        state=self.sgtState,self.session.feedback,self.floorShot.token,t<self.floorShot.until,self.floorShot.finished(t),c.get('floorBefore') and floor_shots.before_shot(data),*((self.floorShot.shot or {}).get(k) for k in floor_shots.LATE)
        if state!=self.lastSGT:
            self.lastSGT=state;self.graphic=self.drawing();self.draw_floor()
    def placed(self,f):
        return calibrate.draw_points(f,self.ballPoints,'Ball') if self.ballPoints else f
    def update_all(self):
        t=clock();c=self.c;cam=self.cam;self.tick+=1
        self.reader.club.paused=bool(self.learning or self.job or self.mode or self.auto_floor)
        if self.auto_floor:
            self.advance_floor(t)
            return
        if self.tick%(2 if c.get('quickBall') else 4)==0:
            if not self.tee_paused:self.update_sgt(t)
            elif self.tick%12==0:self.sync_club(self.reader.get())
        if self.tick%12==0:
            if cam.running:self.tee_project()
            self.tee_update()
        live=cam.running and cam.frame is not None and t-cam.t<2
        if self.delayed and t>=self.delayed:
            self.delayed=None;self.play()
        if self.pending and t>=self.pending+c['post']:
            seg=segment(cam.buffer.copy(),self.pending,c);self.pending=None
            if len(seg)>1:
                self.clip=seg;self.history.insert(0,seg);self.list.insertItem(0,time.strftime('%H:%M:%S')+f'   {len(seg)} frames')
                if len(self.history)>4:self.history.pop();self.list.takeItem(4)
                self.delayed=t+c['delay'];self.note.setText('Replay ready')
        if self.playing:self.playback(t)
        elif not self.isVisible() or self.isMinimized():pass
        elif self.job:
            f=self.frozen.copy()
            if self.job=='Element':
                center=self.box.mean(0);edge=self.box[:2].mean(0)
                cv.polylines(f,[np.int32(self.box)],True,(255,255,255),2)
                cv.arrowedLine(f,tuple(np.int32(center)),tuple(np.int32(center+2.5*(edge-center))),(0,240,255),3)
            if self.job=='Ball' and self.mark:cv.circle(f,tuple(map(int,self.mark)),22,(0,255,255),3)
            if self.job=='Ball':self.placed(f)
            else:calibrate.draw_points(f,self.points,self.job,self.picked)
            showpic(self.preview,pix(f))
        elif self.zone_edit:
            if live:showpic(self.preview,pix(self.live(),self.zone_edit.svg(camera=True)))
        elif self.learning and live:
            showpic(self.preview,pix(self.placed(self.live().copy())))
        elif self.shown_tab()==4:
            p=QPixmap(960,540);p.fill(QColor('#162c26'));a=QPainter(p);QSvgRenderer(QByteArray(self.graphic.encode())).render(a);a.end();showpic(self.preview,p)
        elif live and self.tick%2==0:
            showpic(self.preview,pix(self.live(),svg(self.floor_config(),camera=True) if self.shown_tab() in [0,3] else ''))
        elif not live:self.preview.setText(cam.status)
        if live and self.size_changed():
            # A driver can briefly deliver another size. Hold everything and keep the calibration.
            live=False;self.candidate=None;self.track='Camera size changed • holding position'
            self.note.setText('Camera picture size changed. Your calibration is safe. Stop and start the camera to restore it.')
        if live:
            self.monitor(t)
            if not self.simple and c['ballTrigger'] and 'H' in c and self.tick%3==0:
                f=self.live()
                path=next((p for k,p in geometry(c) if k=='Ball'),None)
                if path is not None:
                    x,y,w,h=cv.boundingRect(transform(np.linalg.inv(c['H']),path))
                    roi=f[max(y,0):y+h,max(x,0):x+w]
                    if roi.size and (roi.min(axis=2)>190).mean()>.22:self.ballCount+=1
                    else:
                        if self.ballCount>=6:self.trigger()
                        self.ballCount=0
            if not self.simple and c['motion'] and self.tick%3==0:
                small=cv.cvtColor(cv.resize(cam.frame,(160,90)),cv.COLOR_BGR2GRAY)
                if self.prev is not None and (cv.absdiff(small,self.prev)>40).mean()*100>c['sensitivity']:self.trigger()
                self.prev=small
        if not self.simple and live and c['mic'] and self.stream is None:
            try:
                import sounddevice as sd
                def sound(data,*_):
                    if np.max(np.abs(data))>c['level'] and clock()-self.last>3:self.command.emit('replay/trigger')
                self.stream=sd.InputStream(channels=1,callback=sound);self.stream.start()
            except Exception:self.micBox.setChecked(False);self.note.setText('Microphone unavailable')
        if not c['mic'] and self.stream:self.stream.close();self.stream=None
        if self.tick%15:return
        if self.simple:
            if live and c.get('elementTemplate') and not c['refs'] and 'H' in c and not self.job and not self.mode and not getattr(self,'searched',False) and self.shown_tab()==0:
                self.searched=True;self.find_monitor()
            self.ready()
            tracking='Locked' if c['lock'] else self.track if c['tracking'] and c['refs'] else 'Manual'
            side=monitor_side(c) if c.get('aimSet') and c['refs'] else 'Setup'
            self.status.setText(f'{side}    •    {cam.status}    •    {cam.fps} FPS    •    {tracking}    •    SGT {self.sgtState}')
            self.stats=dict(status=dict(camera=cam.status,live=live,tracking=tracking,setup=self.step.text(),ball=self.steady.ball),performance=dict(fps=cam.fps,trackingMs=self.ms,frames=len(cam.buffer)),measurements=dict(inches=c['pose'][:2],angle=screen_angle(c),alignment=self.info.text()))
            self.stats['status']['side']=side
            self.stats['status'].update(sgt=self.sgtState,shots=self.session.count)
            self.stats['status']['ring']=self.floor_config().get('ring')
            return
        if self.tick%150==15:self.ob='running' if any((p.info['name'] or '').lower()=='obs64.exe' for p in psutil.process_iter(['name'])) else 'offline'
        try:
            import pynvml as nv
            if self.gpu is None:nv.nvmlInit();self.gpu=nv.nvmlDeviceGetHandleByIndex(0)
            gpu=nv.nvmlDeviceGetUtilizationRates(self.gpu).gpu
        except Exception:gpu='N/A'
        m=dict(cpuPercent=psutil.cpu_percent(),gpuPercent=gpu,memoryMB=round(psutil.Process().memory_info().rss/1e6),fps=cam.fps,estimatedMissing=cam.loss,trackingMs=self.ms,bufferMB=round(cam.size/1e6),frames=len(cam.buffer),clips=len(self.history))
        self.metrics.setText('\n\n'.join(f'{k}     {v}' for k,v in m.items()))
        x,y,a=c['pose'];reading=advice(c) if 'H' in c else 'Calibration required'
        tracking='Locked' if c['lock'] else self.track if c['tracking'] else 'Manual'
        status=dict(camera=cam.status,live=live,tracking=tracking,obs=self.ob,replay='Capturing' if self.pending else 'Playing' if self.playing else 'Ready' if live else 'Idle',saving=self.saving)
        self.stats=dict(performance=m,status=status,measurements=dict(inches=[x,y],mm=[x*25.4,y*25.4],angle=a,error=wrap(target(c)-a),alignment=reading,calibrated='H' in c))
        self.status.setText(f'{cam.status}    •    {cam.fps} FPS delivered    |    {tracking}    |    OBS {self.ob}    |    '+status['replay'])
        self.info.setText(f"{reading}\n\nEstimated X / Y   {x:.2f}, {y:.2f} in\n{x*25.4:.1f}, {y*25.4:.1f} mm   •   {a:.1f}°\n{len(c['refs'])} references   •   "+('Mapped' if 'P' in c else 'Projector unmapped'))
if __name__=='__main__':
    # Avoid spinning up a large worker pool for every frame and small sticker crop.
    if '--advanced' not in sys.argv:cv.setNumThreads(1)
    # The packaged app has its own identity. From source, this separates it from other Python windows.
    if not getattr(sys,'frozen',False):
        try:ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('GolfSimVision.App')
        except (AttributeError,OSError):pass
    app=QApplication(sys.argv);app.setApplicationName(NAME);app.setApplicationVersion(VERSION);app.setWindowIcon(QIcon(str(asset('icon.ico'))))
    app.setQuitOnLastWindowClosed(False)
    lock=QLockFile(str(root/'instance.lock'))
    if not lock.tryLock(5000 if '--restart' in sys.argv else 0):
        # Already running, perhaps in the tray. Bring that window forward instead.
        if '--minimized' not in sys.argv:
            try:
                from urllib.request import Request,urlopen
                ctypes.windll.user32.AllowSetForegroundWindow(-1)
                urlopen(Request(f"http://127.0.0.1:{load().get('port',8765)}/api/tee/show",b'',method='POST'),timeout=2).close()
            except (OSError,ValueError):pass
        sys.exit()
    def error(kind,value,tb):
        logging.error('Error',exc_info=(kind,value,tb))
        if 'window' in globals():window.note.setText(str(value))
        else:QMessageBox.critical(None,'Golf Sim Vision',str(value))
    sys.excepthook=error
    saved=load()
    if '--port' in sys.argv:saved['port']=int(sys.argv[sys.argv.index('--port')+1])
    window=App(saved)
    if '--minimized' not in sys.argv:
        window.show()
        if window.simple and saved.get('welcome'):QTimer.singleShot(300,window.show_welcome)
    app.exec();lock.unlock()
