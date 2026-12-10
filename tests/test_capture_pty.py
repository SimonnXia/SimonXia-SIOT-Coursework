"""Exercise the POSIX serial reader using only a temporary synthetic PTY."""
import csv
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from wire import encode


@unittest.skipUnless(os.name=='posix','capture serial implementation is POSIX-only')
class PseudoSerialTests(unittest.TestCase):
    def test_fragmented_serial_to_database_and_csv(self):
        import pty
        import termios

        master,slave=pty.openpty()
        original=termios.tcgetattr(slave)
        proc=None
        try:
            with tempfile.TemporaryDirectory() as td:
                db_path=Path(td)/'synthetic.sqlite3'
                csv_path=Path(td)/'synthetic.csv'
                proc=subprocess.Popen([
                    sys.executable,'-B',str(ROOT/'tools/capture.py'),
                    '--port',os.ttyname(slave),'--baud','115200',
                    '--db',str(db_path),'--export',str(csv_path),
                    '--source','pty-synthetic','--provenance','synthetic',
                ],stdout=subprocess.PIPE,stderr=subprocess.PIPE)

                # Do not write until capture.py has opened/configured this PTY.
                deadline=time.monotonic()+5
                while termios.tcgetattr(slave)[3] & termios.ICANON:
                    self.assertIsNone(proc.poll(),'capture exited before serial setup')
                    self.assertLess(time.monotonic(),deadline,'serial setup timed out')
                    time.sleep(0.01)

                lux=encode(321,1,'LUX',{'uptime_ms':100,'lux':12.5,'valid':True})
                sound=encode(321,2,'SOUND',{'uptime_ms':101,'dbfs':-42,'valid':True})
                conflict=encode(321,1,'LUX',{'uptime_ms':100,'lux':120,'valid':True})
                bad_crc=sound.replace(b'-42',b'-43')
                # Deliberately fragmented, corrupted, duplicated and concatenated frames.
                os.write(master,lux[:9])
                os.write(master,lux[9:]+bad_crc+lux+conflict+sound)

                deadline=time.monotonic()+5
                while True:
                    with sqlite3.connect(db_path) as db:
                        rows=db.execute('SELECT provenance,kind,payload FROM samples ORDER BY id').fetchall()
                    if len(rows)==2:
                        break
                    self.assertIsNone(proc.poll(),'capture exited while reading serial input')
                    self.assertLess(time.monotonic(),deadline,'serial frames were not committed')
                    time.sleep(0.01)

                # SIGINT uses the recorder's normal stop/export path. No USB device exists.
                proc.send_signal(signal.SIGINT)
                stdout,stderr=proc.communicate(timeout=5)
                self.assertEqual(proc.returncode,0,stderr.decode())
                self.assertEqual(stdout,b'')
                self.assertEqual(json.loads(stderr),{
                    'accepted':2,'duplicates':1,'sequence_conflicts':1,
                    'schema_errors':0,'frame_errors':1,
                })
                self.assertEqual([r[:2] for r in rows],[('synthetic','LUX'),('synthetic','SOUND')])
                self.assertEqual(json.loads(rows[0][2])['lux'],12.5)
                self.assertEqual(json.loads(rows[1][2])['dbfs'],-42)
                with csv_path.open(newline='',encoding='utf-8') as f:
                    exported=list(csv.DictReader(f))
                self.assertEqual(len(exported),2)
                self.assertTrue(all(r['provenance']=='synthetic' for r in exported))
                restored=termios.tcgetattr(slave)
                # Darwin may set PENDIN while restoring canonical mode; that is
                # transient kernel input state, not a serial configuration change.
                restored[3] &= ~getattr(termios,'PENDIN',0)
                original[3] &= ~getattr(termios,'PENDIN',0)
                self.assertEqual(restored,original)
        finally:
            if proc is not None and proc.poll() is None:
                proc.kill()
                proc.communicate(timeout=5)
            os.close(master)
            os.close(slave)


if __name__=='__main__':
    unittest.main()
