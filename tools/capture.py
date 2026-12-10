#!/usr/bin/env python3
"""Read W1 sensor telemetry; never sends motor commands or opens a cloud connection."""
import argparse
import csv
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import select
import sqlite3
import sys
import time
from wire import Decoder

SCHEMAS = {
    'SOUND': {'uptime_ms','dbfs','valid'},
    'LUX': {'uptime_ms','lux','valid'},
    'STATUS': {'uptime_ms','state'},
    'EVENT': {'uptime_ms','event'},
}
STATES = {'unknown','starting','idle','connecting','listening','speaking','offline','fault'}
EVENTS = {'button','dark','reminder','dismissed','action_started','action_done','action_failed'}

class SequenceConflict(ValueError):
    """A previously recorded identity was reused for different telemetry."""

def unique_object(pairs):
    result={}
    for key,value in pairs:
        if key in result: raise ValueError('duplicate JSON key')
        result[key]=value
    return result

def validate(kind, text):
    if kind not in SCHEMAS: raise ValueError('unsupported telemetry kind')
    def reject_constant(s): raise ValueError('nonfinite JSON')
    p=json.loads(text, parse_constant=reject_constant, object_pairs_hook=unique_object)
    if not isinstance(p,dict) or set(p)!=SCHEMAS[kind]: raise ValueError('schema mismatch')
    if type(p['uptime_ms']) is not int or not 0<=p['uptime_ms']<=0xffffffffffffffff:
        raise ValueError('bad uptime_ms')
    if kind in ('SOUND','LUX'):
        if type(p['valid']) is not bool: raise ValueError('bad validity')
        value=p['dbfs'] if kind=='SOUND' else p['lux']
        if value is None:
            if p['valid']: raise ValueError('valid sample cannot be null')
        elif type(value) not in (int,float) or not math.isfinite(value): raise ValueError('bad sensor value')
        elif kind=='SOUND' and not -120<=value<=0: raise ValueError('dbfs outside supported range')
        elif kind=='LUX' and not 0<=value<=200000: raise ValueError('lux outside supported range')
    if kind=='STATUS' and (type(p['state']) is not str or p['state'] not in STATES): raise ValueError('bad state')
    if kind=='EVENT' and (type(p['event']) is not str or p['event'] not in EVENTS): raise ValueError('bad event')
    return p

def connect(path):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path)
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('''CREATE TABLE IF NOT EXISTS samples (
      id INTEGER PRIMARY KEY, received_utc TEXT NOT NULL, received_monotonic_ns INTEGER NOT NULL,
      source TEXT NOT NULL, provenance TEXT NOT NULL CHECK(provenance IN ('real','synthetic')),
      session INTEGER NOT NULL, seq INTEGER NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
      UNIQUE(source,provenance,session,seq))''')
    return db

def save(db, source, provenance, frame):
    if not isinstance(source,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}',source):
        raise ValueError('source must be a short non-personal device label')
    if provenance not in ('real','synthetic'): raise ValueError('bad provenance')
    session,seq,kind,payload=frame
    p=validate(kind,payload)
    canonical=json.dumps(p,sort_keys=True,allow_nan=False)
    with db:
        cur=db.execute('INSERT INTO samples(received_utc,received_monotonic_ns,source,provenance,session,seq,kind,payload) VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(source,provenance,session,seq) DO NOTHING',
          (dt.datetime.now(dt.timezone.utc).isoformat(),time.monotonic_ns(),source,provenance,session,seq,kind,canonical))
        if cur.rowcount==0:
            previous=db.execute('SELECT kind,payload FROM samples WHERE source=? AND provenance=? AND session=? AND seq=?',
                                (source,provenance,session,seq)).fetchone()
            if previous!=(kind,canonical):
                raise SequenceConflict('session/sequence reused with different telemetry')
    return cur.rowcount

def export(db,path):
    with open(path,'w',newline='',encoding='utf-8') as f:
        w=csv.writer(f); q=db.execute('SELECT * FROM samples ORDER BY id');w.writerow([d[0] for d in q.description]);w.writerows(q)

def chunks(port, baud):
    if not port:
        while chunk:=sys.stdin.buffer.read1(4096): yield chunk
        return
    # POSIX serial. No writes, no flash, no intentional DTR/RTS toggle.
    import termios
    import tty
    speed=getattr(termios,'B'+str(baud),None)
    if speed is None: raise ValueError('baud unavailable on this host')
    fd=os.open(port,os.O_RDONLY|os.O_NOCTTY|os.O_NONBLOCK)
    old=None
    try:
        old=termios.tcgetattr(fd);tty.setraw(fd)
        attrs=termios.tcgetattr(fd);attrs[4]=attrs[5]=speed
        attrs[2]|=termios.CLOCAL|termios.CREAD
        termios.tcsetattr(fd,termios.TCSANOW,attrs)
        while True:
            if select.select([fd],[],[],1)[0]:
                b=os.read(fd,256)
                if not b: break
                yield b
    finally:
        try:
            if old is not None: termios.tcsetattr(fd,termios.TCSANOW,old)
        finally:
            os.close(fd)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--db',required=True);ap.add_argument('--source',required=True)
    ap.add_argument('--provenance',choices=['real','synthetic'],required=True)
    ap.add_argument('--port');ap.add_argument('--baud',type=int,default=115200)
    ap.add_argument('--export');args=ap.parse_args()
    db=connect(args.db); decoder=Decoder();accepted=duplicate=rejected=conflicts=0
    try:
        for chunk in chunks(args.port,args.baud):
            for frame in decoder.feed(chunk):
                try:
                    n=save(db,args.source,args.provenance,frame)
                    accepted+=n;duplicate+=not n
                except SequenceConflict: conflicts+=1
                except (ValueError,TypeError): rejected+=1
    except KeyboardInterrupt: pass
    finally:
        decoder.finish()
        if args.export: export(db,args.export)
        db.close()
        print(json.dumps(dict(accepted=accepted,duplicates=duplicate,sequence_conflicts=conflicts,schema_errors=rejected,frame_errors=decoder.errors)),file=sys.stderr)
if __name__=='__main__':main()
