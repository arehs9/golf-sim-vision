import json,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
actions='start stop tracking/enable tracking/disable overlay/lock overlay/unlock overlay/refresh replay/trigger replay/play replay/save calibration/start'.split()
actions += ['tee/'+key for key in ('start','stop','reset','align','show','graphics','sgt','camera','calibration')]
def serve(app,port):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):self.handle_api(True)
        def do_GET(self):self.handle_api(False)
        def handle_api(self,post):
            host=f'127.0.0.1:{self.server.server_port}'
            if self.headers.get('Host')!=host or self.headers.get('Origin','http://'+host)!='http://'+host or self.headers.get('Sec-Fetch-Site') in ['cross-site','same-site']:
                return self.send_error(403)
            key=self.path.removeprefix('/api/')
            mime='application/json'
            if post:
                if not self.path.startswith('/api/') or key not in actions:return self.send_error(404)
                if getattr(app,'tee_status',{}).get('phase') and key not in ('stop','tee/stop'):return self.send_error(409)
                app.command.emit(key);data=b'{"queued":true}'
            elif self.path=='/overlay':
                data=b'<style>body{margin:0;background:transparent}svg{width:100%;height:100%}</style><script>let prev;async function poll(){try{let s=await(await fetch("/floor.svg")).text();if(prev!==s)document.body.innerHTML=prev=s}finally{setTimeout(poll,250)}}poll()</script>';mime='text/html'
            elif self.path=='/api/tee/status':data=json.dumps(app.tee_status).encode()
            elif self.path=='/floor.svg':data=(app.graphic if not getattr(app,'tee_paused',False) else '').encode();mime='image/svg+xml'
            elif self.path in ['/api/status','/api/performance','/api/measurements']:data=json.dumps(app.stats.get(key,{})).encode()
            else:return self.send_error(404)
            self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
    class Server(ThreadingHTTPServer):
        # On Windows, reusing an address would silently share the port with another program.
        allow_reuse_address=False
    try:server=Server(('127.0.0.1',port),Handler)
    except OSError:server=Server(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start();return server
