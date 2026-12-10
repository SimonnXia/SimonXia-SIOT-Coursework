"""Synthetic 604800-row capacity test in a temporary database; no field data."""
import sys,tempfile,time,json,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from storage import Store
from test_recorder import sample,wire
with tempfile.TemporaryDirectory(prefix='device-synthetic-week-') as folder:
 s=Store(Path(folder)/'synthetic.sqlite3');now=time.time();start=now-604799;t=time.monotonic();payload=json.dumps(sample());raw=wire().strip()
 with s.db() as c:
  c.executemany('INSERT INTO frames(device,boot,seq,capture,received,uptime,type,payload,raw) VALUES (?,?,?,?,?,?,?,?,?)',(('SYNTHETIC',1,i+1,'capacity-test',start+i,i*1000,'sample',payload,raw) for i in range(604800)))
 load=time.monotonic()-t;t=time.monotonic();d=s.dashboard();query=time.monotonic()-t
 print(json.dumps(dict(evidence='SYNTHETIC CAPACITY TEST ONLY; temporary DB deleted',rows=604800,insert_seconds=round(load,3),dashboard_seconds=round(query,3),database_bytes=os.path.getsize(s.path),returned_samples=d['totals']['samples'],minute_bins=len(d['minutes'])),indent=2))
 assert d['totals']['samples']>=604790
