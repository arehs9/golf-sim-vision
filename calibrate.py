"""Tools for marking and adjusting calibration points, plus the setup pictures."""
import cv2 as cv
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout,QHBoxLayout,QLabel,QPushButton,QVBoxLayout,QWidget
from vision import floor,rect,transform

# How many points each kind of marking needs, and where each one goes.
CORNERS=['top left','top right','bottom right','bottom left']
TOP=['front left','front right','rear right','rear left']
POINTS=dict(Floor=CORNERS,Projector=CORNERS,Reference=TOP,Manual=TOP,
            Target=['the starting point near the ball','a point farther toward the screen'])
NUDGE=.25

def convex(p):
    p=np.float32(p);return bool(cv.isContourConvex(p) and cv.contourArea(p)>=1)
def clockwise(px):
    """Order for four picture points: top left first, then clockwise."""
    px=np.asarray(px,float);d=px-px.mean(0)
    order=np.argsort(np.arctan2(d[:,1],d[:,0]))
    return np.roll(order,-int(np.argmin(px[order].sum(1))))
def nearest(points,at,limit):
    if not len(points):return None
    d=np.linalg.norm(np.asarray(points,float)-at,axis=1);i=int(np.argmin(d))
    return i if d[i]<=limit else None
def same_view(old,new):
    """The mat was marked the same way round, so directions saved on it still hold."""
    a,b=np.subtract(old[1],old[0]),np.subtract(new[1],new[0])
    return a@b>.85*np.linalg.norm(a)*np.linalg.norm(b)

class ZoneEdit:
    """A draft hitting area. Nothing is saved until Save."""
    def __init__(self,c,points,anchor,slot,source):
        self.c=c;self.anchor=list(anchor);self.slot=slot;self.source=source
        points=np.asarray(points,float);self.points=points[clockwise(self.pixels(points))]
        self.pick=0;self.history=[];self.blank=False;self.dragging=False
    def pixels(self,points=None):return transform(np.linalg.inv(self.c['H']),self.points if points is None else points)
    def remember(self):self.history=[*self.history[-49:],self.points.copy()]
    def move(self,to):
        new=self.points.copy();new[self.pick]=to
        if not convex(new):return False
        self.points=new;return True
    def nudge(self,dx,dy):
        self.remember()
        if self.move(self.points[self.pick]+[dx*NUDGE,dy*NUDGE]):return True
        self.history.pop();return False
    def undo(self):
        if self.history:self.points=self.history.pop()
    def svg(self,camera=False):
        W,H=self.c.get('shape',[1280,720]) if camera else (1920,1080)
        out=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
        # A dark floor keeps projected lines from being mistaken for the ball.
        if self.blank and not camera:return out+'</svg>'
        p=transform(np.linalg.inv(self.c['H']) if camera else self.c['P'],self.points);mid=p.mean(0);k=W/1920
        out+='<polygon points="'+' '.join(f'{x:.1f},{y:.1f}' for x,y in p)+f'" fill="#39faff" fill-opacity=".12" stroke="#39faff" stroke-width="{5*k:.1f}"/>'
        for i,(x,y) in enumerate(p):
            on=i==self.pick;color='#ffd23f' if on else '#39faff'
            away=(p[i]-mid)/max(np.linalg.norm(p[i]-mid),1e-6);tx,ty=p[i]+away*48*k
            out+=(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{(20 if on else 12)*k:.1f}" fill="none" stroke="{color}" stroke-width="{5*k:.1f}"/>'
                  f'<text x="{tx:.1f}" y="{ty+14*k:.1f}" font-family="Segoe UI" font-weight="bold" font-size="{(46 if on else 34)*k:.0f}" text-anchor="middle" fill="{color}">{i+1}</text>')
        return out+'</svg>'

def draw_points(f,points,job,active=None,limit=9):
    """Numbered marks with a magnifier, drawn on a copy of the frozen picture."""
    clean=f.copy();p=np.int32(np.round(np.asarray(points,float).reshape(-1,2)))
    if len(p)>1:
        if job=='Target':cv.arrowedLine(f,tuple(map(int,p[0])),tuple(map(int,p[1])),(63,210,255),2,cv.LINE_AA,tipLength=.05)
        else:cv.polylines(f,[p],len(p)==4,(255,250,57),2,cv.LINE_AA)
    for i,(x,y) in enumerate(p):
        color=(63,210,255) if i==active else (255,250,57)
        cv.circle(f,(int(x),int(y)),7,color,2,cv.LINE_AA)
        cv.putText(f,str(i+1),(int(x)+10,int(y)-10),0,.8,(0,0,0),5,cv.LINE_AA);cv.putText(f,str(i+1),(int(x)+10,int(y)-10),0,.8,color,2,cv.LINE_AA)
    if active is not None and active<len(p):
        x,y=map(int,p[active]);r=22;zoom=8;pad=cv.copyMakeBorder(clean,r,r,r,r,cv.BORDER_CONSTANT)
        view=cv.resize(pad[y:y+2*r+1,x:x+2*r+1],None,fx=zoom,fy=zoom,interpolation=cv.INTER_CUBIC);n=view.shape[0]
        cv.line(view,(n//2,0),(n//2,n),(63,210,255),1);cv.line(view,(0,n//2),(n,n//2),(63,210,255),1)
        h,w=f.shape[:2]
        if h>n+16 and w>n+16:
            # Keep the magnifier in the corner away from the point.
            u=8 if x>w/2 else w-n-8;v=8 if y>h/2 else h-n-8
            f[v:v+n,u:u+n]=view;cv.rectangle(f,(u-1,v-1),(u+n,v+n),(255,255,255),1)
    return f

class Bar(QWidget):
    """Controls under the picture, so they are in reach from every screen."""
    def __init__(self,app):
        super().__init__();self.app=app;v=QVBoxLayout(self);v.setContentsMargins(0,4,0,4)
        self.zone=QWidget();row=QHBoxLayout(self.zone);row.setContentsMargins(0,0,0,0);v.addWidget(self.zone)
        row.addWidget(QLabel('Corner'));self.corners=[]
        for i in range(4):
            b=self.button(str(i+1),lambda _,n=i:app.zone_pick(n));b.setCheckable(True);b.setToolTip(CORNERS[i].capitalize()+' in the picture');row.addWidget(b);self.corners.append(b)
        row.addSpacing(14);row.addWidget(QLabel('Move ¼ in'));self.arrows=[]
        for text,dx,dy,tip in (('←',-1,0,'left'),('↑',0,-1,'up'),('↓',0,1,'down'),('→',1,0,'right')):
            b=self.button(text,lambda _,x=dx,y=dy:app.zone_nudge(x,y));b.setAutoRepeat(True);b.setToolTip('Move '+tip+' in the picture');row.addWidget(b);self.arrows.append(b)
        row.addSpacing(14);self.ball=self.button('Use the ball on the mat',lambda _:app.zone_ball());row.addWidget(self.ball,1)
        row=QHBoxLayout();v.addLayout(row)
        self.undo=self.button('Undo',lambda _:app.undo_mark());self.clear=self.button('Clear all',lambda _:app.clear_marks())
        self.cancel=self.button('Cancel',lambda _:app.cancel_mark());self.save=self.button('Save',lambda _:app.save_marks())
        self.save.setStyleSheet('QPushButton{background:#09745d;font:bold 11pt "Segoe UI"} QPushButton:disabled{background:#1b2b36;color:#6d8191}')
        for b in (self.undo,self.clear,self.cancel):row.addWidget(b)
        row.addWidget(self.save,1);self.hide()
    def button(self,text,fn):
        b=QPushButton(text);b.setFocusPolicy(Qt.NoFocus);b.clicked.connect(fn);return b
    def refresh(self):
        a=self.app;edit=a.zone_edit;marking=a.job in POINTS;self.setVisible(bool(edit or marking or a.learning))
        self.zone.setVisible(bool(edit));self.clear.setVisible(marking);self.save.setVisible(bool(edit or marking))
        self.undo.setText('Undo' if edit or marking else 'Redo the previous ball')
        self.undo.setEnabled(bool(edit.history if edit else a.points if marking else a.ballPoints))
        self.cancel.setText('Cancel, keep the old area' if edit or a.learning and a.c.get('zoneCorners') else 'Cancel')
        if edit:
            for i,b in enumerate(self.corners):
                b.setChecked(i==edit.pick);b.setStyleSheet('background:#ffd23f;color:#111921;font:bold 11pt "Segoe UI"' if i==edit.pick else '')
            self.ball.setEnabled(not edit.blank);self.save.setEnabled(not edit.blank);self.save.setText('Save hitting area')
        elif marking:
            self.clear.setEnabled(bool(a.points));self.save.setEnabled(len(a.points)==len(POINTS[a.job]))
            self.save.setText({'Floor':'Save mat corners','Target':'Save direction'}.get(a.job,'Save'))

def picture(stage,done=0,flip=False):
    """A small drawing of what to do. The overhead view has the impact screen on the right."""
    A,B,Y,G='#39faff','#8aa3b5','#ffd23f','#65e7bd'
    X=lambda x:330-x if flip else x
    W=lambda x,w:330-x-w if flip else x
    t=lambda x,y,s,c=B,size=12:f'<text x="{X(x)}" y="{y}" font-family="Segoe UI" font-size="{size}" text-anchor="middle" fill="{c}">{s}</text>'
    dot=lambda x,y,n,mirror=True:(lambda c,cx:f'<circle cx="{cx}" cy="{y}" r="11" fill="{c if n<=done else "#111921"}" stroke="{c}" stroke-width="2"/><text x="{cx}" y="{y+4.5}" font-family="Segoe UI" font-weight="bold" font-size="13" text-anchor="middle" fill="{"#111921" if n<=done else c}">{n}</text>')(G if n<=done else Y if n==done+1 else B,X(x) if mirror else x)
    mat=f'<rect x="{W(50,200)}" y="24" width="200" height="84" fill="#1d4a37" stroke="{B}"/>'
    screen=f'<rect x="{W(296,8)}" y="14" width="8" height="104" fill="{B}"/>'+t(292,133,'Screen')
    monitor=f'<rect x="{W(150,44)}" y="116" width="44" height="22" rx="3" fill="#0a0f14" stroke="{Y if stage in (4,6) else B}" stroke-width="2"/>'
    ball=lambda x,y:f'<circle cx="{X(x)}" cy="{y}" r="6" fill="white"/>'
    if stage==0:body=mat+screen+f'<rect x="{W(135,30)}" y="50" width="30" height="22" rx="4" fill="#111921" stroke="{Y}" stroke-width="2"/><circle cx="{X(150)}" cy="61" r="6" fill="none" stroke="{Y}" stroke-width="2"/>'+t(150,92,'Overhead camera',Y)
    elif stage==1:body=mat+''.join(dot(x,y,n,False) for n,(x,y) in enumerate((((80,24),(280,24),(280,108),(80,108)) if flip else ((50,24),(250,24),(250,108),(50,108))),1))
    elif stage==2:body=mat+screen+''.join(f'<circle cx="{X(x)}" cy="{y}" r="2.5" fill="white"/>' for x in range(62,250,16) for y in range(34,106,16))
    elif stage==3:body=mat+screen+f'<line x1="{X(92)}" y1="66" x2="{X(222)}" y2="66" stroke="{Y}" stroke-width="3" stroke-dasharray="7 5"/>'+dot(80,66,1)+dot(236,66,2)
    elif stage==4:body=mat+screen+monitor+t(172,152,'Launch monitor',Y)
    elif stage==5:body=mat+screen+monitor+f'<polygon points="{X(130)},40 {X(214)},40 {X(214)},92 {X(130)},92" fill="none" stroke="{A}" stroke-dasharray="4 4"/>'+''.join(dot(x,y,n,False) for n,(x,y) in enumerate(((116,40),(200,40),(200,92),(116,92)) if flip else ((130,40),(214,40),(214,92),(130,92)),1))
    else:body=mat+screen+monitor+f'<rect x="{W(130,84)}" y="40" width="84" height="52" fill="{A}" fill-opacity=".15" stroke="{A}" stroke-width="2"/>'+ball(172,66)
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 330 158" width="660" height="316"><rect width="330" height="158" rx="8" fill="#0b1218"/>'+body+'</svg>'
