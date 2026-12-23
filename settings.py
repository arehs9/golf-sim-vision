from overlay import *
import json,os,time
from pathlib import Path
root=Path(os.environ['LOCALAPPDATA'])/'Golf Sim Vision'
root.mkdir(exist_ok=True)
config=root/'profile.json'
def defaults():
    return guide_defaults(dict(source='Demo',mode='1280x720 fps=60',rotate=0,flip='None',file='',demoX=420,demoAngle=0,
        pre=3.,post=2.,delay=0.,loops=1,speed='0.25',display='In app',folder=str(Path.home()/'Videos'/'Golf Sim Vision'),retain=0,
        matWidth=64.,matLength=36.,ceiling=120.,footX=32.,footY=18.,height=4.,width=6.,length=12.,zoneX=14.,zoneY=0.,
        target=[[32,32],[32,4]],ideal=[21.,18.],pose=[21.,18.,0.],refs=[],styles=styles(),putt='Target',hide=False,
        interval=5.,fast=5.,settle=3.,shift=.25,turn=.5,confidence=.75,tolerance=1.,tracking=False,lock=False,
        hotkey='F9',port=8765,auto=False,tray=True,guides=False,motion=False,sensitivity=12.,mic=False,level=.35))
def save(c,path=config):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(c),encoding='utf8')
    for attempt in range(12):
        # Windows refuses to replace a file while another program is reading it.
        try:temp.replace(path);return
        except PermissionError:
            if attempt==11:raise
            time.sleep(.025)
def keep_calibration(c,folder=None,keep=10):
    """Dated copy of a mapped profile, made before anything clears it."""
    if not c.get('H'):return None
    folder=folder or root/'backups';folder.mkdir(exist_ok=True)
    path=folder/time.strftime('calibration-%Y%m%d-%H%M%S.json')
    n=1
    while path.exists():
        n+=1;path=folder/(time.strftime('calibration-%Y%m%d-%H%M%S')+f'-{n}.json')
    save(c,path)
    for old in sorted(folder.glob('calibration-*.json'),key=lambda p:p.stat().st_mtime)[:-keep]:old.unlink(missing_ok=True)
    return path
def fresh():
    """A new installation: settings that suit a Spectrum Element, with nothing calibrated."""
    c=defaults()
    c.update(welcome=True,matWidth=48.,matLength=24.,ceiling=120.,footX=24.,footY=12.,width=3.9,length=6.8,height=10.1,model='Spectrum Element',
             interval=.35,fast=7.,settle=2.,shift=.7,turn=.4,tracking=True,outline=True,screenEnd='right',putt='Monitor',
             followBall=True,quickBall=True,ballShift=.35,pairedStraight=True,sixHole=True,sixDistance=45.)
    for name in ('Monitor','Ideal','Heading'):c['styles'][name]['visible']=False
    return c
def load(path=config):
    c=defaults() if path.exists() else fresh()
    if path.exists():c.update(json.loads(path.read_text(encoding='utf8')))
    return guide_defaults(c)
def guide_defaults(c):
    c['styles'].setdefault('Straight',dict(visible=True,color='#39faff',stroke=4,opacity=1.,length=36.))
    if 'Backstroke' not in c['styles']:
        c['styles']['Stance'].update(visible=True,length=36.,width=2.,color='#8fdfff')
        c['styles']['Backstroke']=dict(visible=True,length=24.,width=0.,color='#ffffff',opacity=.85,stroke=3,x=0.,y=0.)
    c.setdefault('ballShift',1.)
    return c
