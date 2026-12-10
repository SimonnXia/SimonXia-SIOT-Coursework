import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from wire import encode,decode,Decoder
from capture import connect,save,validate,export,SequenceConflict

class WireTests(unittest.TestCase):
    def test_cpp_python_vector(self):
        line=subprocess.check_output([str(Path(__file__).resolve().parents[1]/'.build/wire_test')])
        session,seq,kind,payload=decode(line)
        self.assertEqual(encode(session,seq,kind,payload),line)
    def test_chunk_and_overflow_recovery(self):
        line=encode(123,1,'LUX',{'uptime_ms':10,'lux':123.4,'valid':True})
        d=Decoder();out=[]
        data=b'x'*400+b'\n'+line+line.replace(b'123.4',b'923.4')+line
        for b in data:out.extend(d.feed(bytes([b])))
        self.assertEqual(len(out),2);self.assertEqual(d.errors,2)
    def test_malformed(self):
        for data in [b'',b'W2|1|1|PING|{}|00000000',b'W1|0|0|A|{}|FFFFFFFF']:
            with self.assertRaises(ValueError): decode(data)
        # Correct checksums ensure these tests reach envelope validation.
        for body in [b'W1|4294967296|1|PING|{}',b'W1|1|0|PING|{}',b'W1|1|1|PING|bad\x00payload']:
            with self.assertRaises(ValueError):decode(body+f'|{zlib.crc32(body):08X}\n'.encode())
        self.assertEqual(decode(encode(0xffffffff,0xffffffff,'PING','{}'))[:2],(0xffffffff,0xffffffff))
    def test_truncated_final_frame(self):
        d=Decoder();line=encode(123,1,'LUX',{'uptime_ms':0,'lux':2,'valid':True})
        self.assertEqual(list(d.feed(line[:-1])),[])
        d.finish();self.assertEqual(d.errors,1)
        d.finish();self.assertEqual(d.errors,1)
        self.assertEqual(len(list(d.feed(line))),1)
        list(d.feed(b'x'*400));d.finish();self.assertEqual(d.errors,2)
    def test_database_dedup_and_provenance(self):
        with tempfile.TemporaryDirectory() as td:
            db=connect(Path(td)/'test.sqlite3');f=decode(encode(123,1,'SOUND',{'uptime_ms':100,'dbfs':-42.5,'valid':True}))
            self.assertEqual(save(db,'voice','synthetic',f),1)
            self.assertEqual(save(db,'voice','synthetic',f),0)
            self.assertEqual(save(db,'voice-second','synthetic',f),1)
            self.assertEqual(db.execute('SELECT DISTINCT provenance FROM samples').fetchall(),[('synthetic',)])
            export(db,Path(td)/'test.csv')
            self.assertIn('synthetic',(Path(td)/'test.csv').read_text());db.close()
    def test_conflicting_identity_preserves_original(self):
        with tempfile.TemporaryDirectory() as td:
            db=connect(Path(td)/'test.sqlite3')
            original=decode(encode(123,1,'LUX',{'uptime_ms':100,'lux':20,'valid':True}))
            changed=decode(encode(123,1,'LUX',{'uptime_ms':100,'lux':200,'valid':True}))
            self.assertEqual(save(db,'robot','synthetic',original),1)
            with self.assertRaises(SequenceConflict):save(db,'robot','synthetic',changed)
            self.assertEqual(json.loads(db.execute('SELECT payload FROM samples').fetchone()[0])['lux'],20)
            self.assertEqual(save(db,'robot','synthetic',original),0)
            for source,provenance in [('robot','typo'),('=SUM(A1)','real')]:
                with self.assertRaises(ValueError):save(db,source,provenance,changed)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM samples').fetchone()[0],1)
            db.close()
    def test_privacy_and_quality_schema(self):
        for value in [dict(uptime_ms=0,dbfs=-50,valid=True,pcm=[1,2]),dict(uptime_ms=0,dbfs=None,valid=True),dict(uptime_ms=0,dbfs=2,valid=True)]:
            with self.assertRaises(ValueError):validate('SOUND',json.dumps(value))
        with self.assertRaises(ValueError):validate('SOUND','{"uptime_ms":0,"dbfs":NaN,"valid":false}')
        self.assertIsNone(validate('SOUND','{"uptime_ms":0,"dbfs":null,"valid":false}')['dbfs'])
        with self.assertRaises(ValueError):validate('LUX','{"uptime_ms":0,"lux":20,"lux":200,"valid":true}')
        with self.assertRaises(ValueError):validate('STATUS','{"uptime_ms":0,"state":[]}')
    def test_capture_cli_counts_failures(self):
        root=Path(__file__).resolve().parents[1]
        good=encode(1,1,'LUX',{'uptime_ms':1,'lux':10,'valid':True})
        conflict=encode(1,1,'LUX',{'uptime_ms':1,'lux':20,'valid':True})
        private=encode(1,2,'EVENT',{'uptime_ms':1,'event':'button','transcript':'DO_NOT_STORE'})
        with tempfile.TemporaryDirectory() as td:
            result=subprocess.run([sys.executable,'-B',str(root/'tools/capture.py'),'--db',str(Path(td)/'test.sqlite3'),
                                   '--source','robot','--provenance','synthetic','--export',str(Path(td)/'out.csv')],
                                  input=good+good+conflict+private+good[:-1],capture_output=True,check=True)
            self.assertEqual(json.loads(result.stderr),{'accepted':1,'duplicates':1,'sequence_conflicts':1,'schema_errors':1,'frame_errors':1})
            self.assertNotIn('DO_NOT_STORE',(Path(td)/'out.csv').read_text())
if __name__=='__main__':unittest.main()
