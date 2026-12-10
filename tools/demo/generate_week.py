#!/usr/bin/env python3
"""Deterministic synthetic visualization fixture. NEVER writes the recording database."""
import os,sys,time,json,math,random,tempfile,sqlite3,zlib,csv,gzip
from pathlib import Path
from unittest.mock import patch
os.environ['TZ']='Asia/Shanghai';time.tzset()
ROOT=Path(__file__).resolve().parents[2]
REC=Path(os.environ.get('DEVICE_RECORDER',ROOT/'SIOT DeviceRecorder'))
if not REC.exists():REC=Path('/Users/summer/Desktop/Robotttt/SIOT DeviceRecorder')
sys.path.insert(0,str(REC))
from storage import Store
from protocol import parse
OUT=ROOT/'output/demo';OUT.mkdir(exist_ok=True)
END=1796745600 # overwritten below with explicit time-zone boundary
import datetime as dt
END=dt.datetime(2026,12,9,tzinfo=dt.timezone(dt.timedelta(hours=8))).timestamp()
START=END-604800;SEED=71003;rng=random.Random(SEED)
provenance={'kind':'synthetic','label':'Synthetic seven-day demonstration — not hardware measurements.','seed':SEED,'timezone':'Asia/Shanghai','start':START,'end_exclusive':END,'nominal_sample_hz':1,'generator':'tools/demo/generate_week.py','method':'Scripted daily contexts, periodic voice and commanded-motion cycles; seeded noise. Missing intervals deliberately inserted. No human observations or success labels generated.'}
with tempfile.TemporaryDirectory(prefix='siot_synthetic_') as tmp:
 store=Store(Path(tmp)/'synthetic.sqlite3');batch=[];seq=0;cmd=0;events=[];previous=None;active_command=None
 def add(j,t):
  global seq,batch
  seq+=1;payload=json.dumps(j,separators=(',',':'));body=f'WL1|71003|{seq}|{payload}';raw=body+'|'+f'{zlib.crc32(body.encode()):08x}'
  # Validate a representative sample each minute and every event; this is not a firmware replay.
  if int(t-START)%60==0 or j['type']=='event':parse(raw)
  batch.append(('synthetic_fixture',71003,seq,'synthetic_week',t,j['uptime_ms'],j['type'],payload,raw))
  if j['type']=='event':events.append({'provenance':'synthetic','received_unix_s':t,**j})
  if len(batch)>=5000:
   conn.executemany('INSERT INTO frames(device,boot,seq,capture,received,uptime,type,payload,raw) VALUES (?,?,?,?,?,?,?,?,?)',batch);batch=[]
 def event(t,name,source,**kw):
  ms=int((t-START)*1000);add(dict(type='event',uptime_ms=ms,observed_at_ms=ms,event=name,source=source,**kw),t)
 with store.db() as conn, gzip.open(OUT/'synthetic_samples.csv.gz','wt',newline='') as fp:
  writer=None
  for s in range(604800):
   day=s//86400;sec=s%86400;hour=sec//3600
   # Deliberate 20-minute gap every day; 90-minute gap on day 4.
   missing=12*3600+1200<=sec<12*3600+2400 or (day==3 and 16*3600<=sec<17*3600+1800)
   if missing:continue
   t=START+s;study=9<=hour<12 or 14<=hour<18;interact=18<=hour<21;media=21<=hour<23
   cycle=sec%900;voice='idle'
   if (study or interact) and cycle<65:voice='listening' if cycle<18 else 'connecting' if cycle<25 else 'speaking'
   # Connecting is a native state; do not invent an independently sensed "thinking" state.
   ir12=(study or interact) and sec%300<3
   ir13=(study or interact) and sec%420<4
   touch=(study or interact) and 0<=cycle<2
   local=voice=='idle' and sec%300 in range(100,110) and (study or interact)
   phase=sec%300-100
   angle=90+(30*(phase/2 if phase<2 else 1 if phase<5 else max(0,(8-phase)/3))) if local else 90
   yaw=angle if day%2==0 else 180-angle;pitch=90+((angle-90)/2)
   moving=local and (phase<2 or 5<=phase<8)
   eligible=voice=='idle' and not local and not (108<=sec%300<112 and (study or interact)) and not (65<=cycle<66 and (study or interact))
   valid=eligible and rng.random()>.015
   level=(-67 if hour<9 or hour>=23 else -56 if study else -49 if interact else -39 if media else -64)+rng.gauss(0,2.6)+math.sin(sec/430)*1.8 if valid else None
   j=dict(type='sample',uptime_ms=s*1000,observed_at_ms=s*1000,firmware='device-reconstruction-1',ir12=bool(ir12),ir13=bool(ir13),touch=bool(touch),voice_state=voice,ambient_eligible=bool(eligible),audio_valid=bool(valid),dbfs=round(level,2) if valid else None,audio_windows=10 if eligible else 0,audio_valid_windows=10 if valid else 0,audio_age_ms=30 if valid else None,motion_enabled=True,moving=bool(moving),yaw_command_deg=round(yaw,2),pitch_command_deg=round(pitch,2),queue_drops=0,feature_drops=0)
   if previous:
    for key in ['ir12','ir13','touch']:
     if j[key]!=previous[key]:event(t,('press' if j[key] else 'release') if key=='touch' else ('active' if j[key] else 'inactive'),key)
    if voice!=previous['voice_state']:event(t,voice,'voice_state')
   if local and phase==0:
    cmd+=1;active_command=dict(command_id=cmd,requested_at_ms=s*1000,requested_yaw=120 if day%2==0 else 60,requested_pitch=105,target_yaw=120 if day%2==0 else 60,target_pitch=105)
    event(t,'command_started','mcp' if interact else 'ir_glance',**active_command)
   if local and phase==2 and active_command:event(t,'target_commanded_unverified','mcp' if interact else 'ir_glance',**active_command)
   if local and phase==8 and active_command:event(t,'command_completed_unverified','mcp' if interact else 'ir_glance',**active_command)
   add(j,t);previous=j
   row={'provenance':'synthetic','received_unix_s':t,**j}
   if writer is None:writer=csv.DictWriter(fp,fieldnames=list(row));writer.writeheader()
   writer.writerow(row)
  if batch:conn.executemany('INSERT INTO frames(device,boot,seq,capture,received,uptime,type,payload,raw) VALUES (?,?,?,?,?,?,?,?,?)',batch)
 with patch('storage.time.time',return_value=END-0.001):
  data=store.dashboard('2026-12-08');data['provenance']=provenance;data['offline_days']={}
  for day in data['days']:
   d=store.dashboard(day['day']);d['provenance']=provenance;data['offline_days'][day['day']]=d
 # No historical dates imply real field sessions: provenance is embedded and visibly displayed.
 (OUT/'synthetic_dashboard.json').write_text(json.dumps(data,allow_nan=False,separators=(',',':')))
 with (OUT/'synthetic_events.csv').open('w') as f:
  w=csv.DictWriter(f,fieldnames=['provenance','received_unix_s','type','uptime_ms','observed_at_ms','event','source','command_id','requested_at_ms','requested_yaw','requested_pitch','target_yaw','target_pitch']);w.writeheader();w.writerows(events)
 html=(REC/'web/index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','<style>'+(REC/'web/style.css').read_text()+'</style>')
 script='window.OFFLINE_DATA='+json.dumps(data,allow_nan=False,separators=(',',':')).replace('<','\\u003c')+';\n'+(REC/'web/app.js').read_text()
 html=html.replace('<script src="/app.js" defer></script>','<script>'+script.replace('</script','<\\/script')+'</script>')
 (OUT/'SIOT Device_Seven_Day_Demo.html').write_text(html)
 provenance['samples']=data['totals']['samples'];provenance['events']=len(events);provenance['audio_processed_seconds']=data['totals']['audio_processed_seconds'];provenance['sample_coverage_percent']=data['totals']['week_coverage_percent']
 (OUT/'PROVENANCE.json').write_text(json.dumps(provenance,indent=2));print(json.dumps(provenance),flush=True)
