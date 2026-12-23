"""Draws assets/icon.ico and assets/icon.png. Run after changing the picture."""
import struct,sys
from pathlib import Path
from PySide6.QtCore import QBuffer,QByteArray,Qt
from PySide6.QtGui import QGuiApplication,QImage,QPainter
from PySide6.QtSvg import QSvgRenderer
def art(small):
    k=1.5 if small else 1
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256"><defs>
<linearGradient id="g" x2="0" y2="1"><stop stop-color="#12856b"/><stop offset="1" stop-color="#07382f"/></linearGradient></defs>
<rect x="8" y="8" width="240" height="240" rx="54" fill="url(#g)"/>
<path d="M56 94V72a16 16 0 0 1 16-16h22M162 56h22a16 16 0 0 1 16 16v22M200 162v22a16 16 0 0 1-16 16h-22M94 200H72a16 16 0 0 1-16-16v-22" fill="none" stroke="#39faff" stroke-width="{13*k}" stroke-linecap="round"/>
{'' if small else '<path d="M128 128H232" stroke="#ffd23f" stroke-width="9" stroke-dasharray="18 13"/>'}
<circle cx="128" cy="128" r="{40 if small else 36}" fill="#fff"/>
{'' if small else '<g fill="#c5d3d0"><circle cx="118" cy="117" r="5"/><circle cx="137" cy="114" r="5"/><circle cx="128" cy="131" r="5"/><circle cx="146" cy="130" r="5"/><circle cx="112" cy="136" r="5"/><circle cx="133" cy="147" r="5"/></g>'}
</svg>'''
def png(size):
    image=QImage(size,size,QImage.Format_ARGB32);image.fill(Qt.transparent);p=QPainter(image);p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(art(size<40).encode())).render(p);p.end();b=QBuffer();b.open(QBuffer.WriteOnly);image.save(b,'PNG');return bytes(b.data())
if __name__=='__main__':
    app=QGuiApplication(sys.argv);folder=Path(__file__).parent/'assets';folder.mkdir(exist_ok=True)
    sizes=[16,20,24,32,40,48,64,128,256];parts=[png(s) for s in sizes];at=6+16*len(sizes);head=struct.pack('<3H',0,1,len(sizes));body=b''
    for s,data in zip(sizes,parts):head+=struct.pack('<4B2H2I',s%256,s%256,0,0,1,32,len(data),at+len(body));body+=data
    (folder/'icon.ico').write_bytes(head+body);(folder/'icon.png').write_bytes(parts[-1])
