#!/usr/bin/env python3
"""Local serial-to-SQLite recorder for the single-board SIOT Device reconstruction."""
import csv,io,json,os,secrets,threading,time,urllib.parse
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from storage import Store
from protocol import ProtocolError
ROOT=Path(__file__).resolve().parent
try:
 import serial
 from serial.tools import list_ports
except ImportError:serial=None
class Gateway:
 def __init__(self,store):self.store=store;self.lock=threading.RLock();self.thread=None;self.stop_event=threading.Event();self.status={'connected':False,'port':None,'accepted':0,'invalid':0,'duplicates':0,'error':None,'last_frame_at':None};self.port=None
 def ports(self):return [{'device':p.device,'description':p.description} for p in list_ports.comports()] if serial else []
 def connect(self,path):
  with self.lock:
   if self.thread and self.thread.is_alive():raise ValueError('Stop the current recording first')
   if serial is None:raise ValueError('Install requirements.txt to enable serial capture')
   if path not in [p['device'] for p in self.ports()]:raise ValueError('Select an available serial port')
   port=serial.Serial(port=None,baudrate=115200,timeout=.2);port.dtr=False;port.rts=False;port.port=path
   try:port.open()
   except Exception as e:raise ValueError('Cannot open port. Close Arduino Serial Monitor and other serial apps. '+str(e))
   key=self.store.start(path);self.port=port;self.stop_event.clear();self.status={'connected':True,'port':path,'accepted':0,'invalid':0,'duplicates':0,'error':None,'last_frame_at':None}
   self.thread=threading.Thread(target=self.read,args=(port,path,key),daemon=True);self.thread.start()
 def read(self,port,path,key):
  buf=bytearray();discard=False
  try:
   while not self.stop_event.is_set():
    data=port.read(2048)
    for byte in data:
     if byte==10:
      if not discard:
       try:
        result=self.store.ingest(bytes(buf),path,key)
        with self.lock:
         if result=='saved':self.status['accepted']+=1;self.status['last_frame_at']=time.time()
         elif result=='duplicate':self.status['duplicates']+=1
       except (ProtocolError,ValueError):
        with self.lock:self.status['invalid']+=1
      buf.clear();discard=False
     elif not discard:
      buf.append(byte)
      if len(buf)>4096:buf.clear();discard=True;self.status['invalid']+=1
  except Exception as e:
   with self.lock:self.status['error']=str(e)
  finally:
   port.close();self.store.stop(key)
   with self.lock:self.status['connected']=False
 def stop(self):
  self.stop_event.set()
  t=self.thread
  if t:t.join(timeout=2)
 def snapshot(self):
  with self.lock:return dict(self.status)

def make_handler(store,gateway,token,port):
 class Handler(BaseHTTPRequestHandler):
  def log_message(self,*args):pass
  def send(self,status,data,content='application/json',name=None):
   if not isinstance(data,bytes):data=(json.dumps(data,allow_nan=False) if content=='application/json' else data).encode()
   self.send_response(status);self.send_header('Content-Type',content+'; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
   if name:self.send_header('Content-Disposition','attachment; filename="'+name+'"')
   self.end_headers();self.wfile.write(data)
  def trusted(self):return self.headers.get('Host') in {f'127.0.0.1:{port}',f'localhost:{port}'}
  def do_GET(self):
   if not self.trusted():return self.send(403,{'error':'Use the local recorder address'})
   u=urllib.parse.urlparse(self.path);q=urllib.parse.parse_qs(u.query)
   try:
    if u.path=='/api/status':return self.send(200,dict(gateway=gateway.snapshot(),ports=gateway.ports(),token=token,serial_available=serial is not None))
    if u.path=='/api/dashboard':return self.send(200,store.dashboard(q.get('day',[None])[0]))
    if u.path in ['/export/frames.csv','/export/samples.csv','/export/events.csv','/export/observations.csv','/export/trials.csv']:
     kind=Path(u.path).stem;out=io.StringIO();writer=None
     for r in store.export_rows(kind):
      if writer is None:writer=csv.DictWriter(out,fieldnames=list(r));writer.writeheader()
      # Prevent spreadsheet formula interpretation of free text, while JSON/raw frames remain literal.
      writer.writerow({k:("'"+v if isinstance(v,str) and v[:1] in '=+-@' else v) for k,v in r.items()})
     return self.send(200,out.getvalue(),'text/csv','device_'+kind+'.csv')
    if u.path=='/export/report.html':
     data=store.dashboard(q.get('day',[None])[0]);data['offline_days']={}
     for d in data['days']:data['offline_days'][d['day']]=store.dashboard(d['day'])
     s=(ROOT/'web/index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','<style>'+(ROOT/'web/style.css').read_text()+'</style>')
     script='window.OFFLINE_DATA='+json.dumps(data,allow_nan=False).replace('<','\\u003c')+';\n'+(ROOT/'web/app.js').read_text()
     s=s.replace('<script src="/app.js" defer></script>','<script>'+script.replace('</script','<\\/script')+'</script>')
     return self.send(200,s,'text/html','device_week_report.html')
    path=ROOT/'web'/('index.html' if u.path=='/' else u.path.lstrip('/'))
    if path.resolve().parent!=(ROOT/'web').resolve() or not path.is_file():return self.send(404,{'error':'Not found'})
    mime={'.html':'text/html','.js':'application/javascript','.css':'text/css'}.get(path.suffix)
    if not mime:return self.send(404,{'error':'Not found'})
    return self.send(200,path.read_bytes(),mime)
   except (ValueError,TypeError) as e:return self.send(400,{'error':str(e)})
  def do_POST(self):
   origin=self.headers.get('Origin')
   if not self.trusted() or self.headers.get('X-Recorder-Token')!=token or (origin and origin not in {f'http://127.0.0.1:{port}',f'http://localhost:{port}'}):return self.send(403,{'error':'Local recorder session required'})
   try:
    n=int(self.headers.get('Content-Length','0'))
    if not 0<n<=4096:raise ValueError('Invalid request size')
    d=json.loads(self.rfile.read(n))
    if not isinstance(d,dict):raise ValueError('Expected JSON object')
    if self.path=='/api/connect':gateway.connect(d.get('port'))
    elif self.path=='/api/stop':gateway.stop()
    elif self.path=='/api/annotation':store.annotate(d)
    else:return self.send(404,{'error':'Not found'})
    return self.send(200,{'ok':True})
   except (ValueError,TypeError) as e:return self.send(400,{'error':str(e)})
 return Handler
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8767);p.add_argument('--database',type=Path,default=ROOT/'data/device_interactions.sqlite3');args=p.parse_args()
 store=Store(args.database);gateway=Gateway(store);server=ThreadingHTTPServer(('127.0.0.1',args.port),make_handler(store,gateway,secrets.token_urlsafe(32),args.port));print(f'SIOT Device Recorder: http://127.0.0.1:{args.port} (no hardware connection until Record)',flush=True)
 try:server.serve_forever()
 except KeyboardInterrupt:pass
 finally:gateway.stop();server.server_close()
