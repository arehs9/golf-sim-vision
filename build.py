"""Builds the Windows app, a zip of it, and the installer into release/.

    .venv\\Scripts\\python.exe build.py
"""
import hashlib,os,shutil,subprocess,sys,zipfile
from pathlib import Path
from version import NAME,VERSION
here=Path(__file__).parent;out=here/'release';work=here/'build'/'app'
def run(*args,**k):subprocess.run([str(a) for a in args],check=True,cwd=here,**k)
def main():
    out.mkdir(exist_ok=True);work.mkdir(parents=True,exist_ok=True)
    run(sys.executable,'make_icon.py',env=dict(os.environ,QT_QPA_PLATFORM='offscreen'))
    run(sys.executable,'-m','PyInstaller','--noconfirm','--log-level','WARN','--distpath',work/'dist','--workpath',work/'work',NAME+'.spec')
    app=work/'dist'/NAME
    shutil.copy2(here/'THIRD-PARTY-NOTICES.md',app);shutil.copy2(here/'packaging'/'README.txt',app)
    if (here/'LICENSE').exists():shutil.copy2(here/'LICENSE',app/'LICENSE.txt')
    # This compiler is part of Windows.
    compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    code=work/'Setup.cs';code.write_text((here/'packaging'/'Setup.cs').read_text(encoding='utf8').replace('@VERSION@',VERSION),encoding='utf8')
    def compile_setup(to,*extra):
        run(compiler,'/nologo','/target:winexe','/platform:x64','/optimize+','/win32icon:'+str(here/'assets/icon.ico'),'/win32manifest:'+str(here/'packaging/Setup.manifest'),
            *('/reference:'+n+'.dll' for n in ('System.IO.Compression','System.IO.Compression.FileSystem','System.Windows.Forms','System.Drawing','System.Core','Microsoft.CSharp')),
            '/out:'+str(to),*extra,code)
    # The same program without the app inside it is the uninstaller.
    remover=work/'Uninstall.exe';compile_setup(remover)
    inner=work/'app.zip';portable=out/f'Golf-Sim-Vision-{VERSION}-portable.zip'
    with zipfile.ZipFile(portable,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as b,zipfile.ZipFile(inner,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as a:
        a.write(remover,remover.name)
        for p in sorted(app.rglob('*')):
            if p.is_file():a.write(p,p.relative_to(app));b.write(p,Path(NAME)/p.relative_to(app))
    setup=out/f'Golf-Sim-Vision-{VERSION}-Setup.exe';compile_setup(setup,'/resource:'+str(inner)+',app.zip')
    lines=[f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}' for p in (setup,portable)]
    (out/'SHA256SUMS.txt').write_text('\n'.join(lines)+'\n')
    for p in (setup,portable):print(p.name,round(p.stat().st_size/1e6),'MB')
if __name__=='__main__':main()
