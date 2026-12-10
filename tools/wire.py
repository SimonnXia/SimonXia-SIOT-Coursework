"""W1 bounded ASCII framing, compatible with firmware/common/wire.hpp."""
import json
import re
import zlib
MAX_LINE = 300
MAX_PAYLOAD = 192

def encode(session, seq, kind, payload):
    if isinstance(payload, dict):
        payload = json.dumps(payload, separators=(',', ':'), ensure_ascii=True, allow_nan=False)
    body = f'W1|{session}|{seq}|{kind}|{payload}'
    wire = f'{body}|{zlib.crc32(body.encode("ascii")):08X}\n'.encode('ascii')
    decode(wire)
    return wire

def decode(line):
    if line.endswith(b'\n'):
        line = line[:-1]
    if len(line)>MAX_LINE:
        raise ValueError('overlong frame')
    try:
        version, session, seq, kind, payload, crc = line.decode('ascii').split('|')
    except (UnicodeDecodeError, ValueError) as e:
        raise ValueError('invalid envelope') from e
    if version!='W1' or not re.fullmatch('[0-9]{1,10}',session) or not re.fullmatch('[0-9]{1,10}',seq):
        raise ValueError('invalid version or integer')
    if not (0<int(session)<=0xffffffff and 0<int(seq)<=0xffffffff):
        raise ValueError('invalid session or sequence')
    if not re.fullmatch('[A-Z]{1,12}',kind) or len(payload)>MAX_PAYLOAD or any(ord(c)<32 or ord(c)>126 for c in payload):
        raise ValueError('invalid kind or payload')
    if not re.fullmatch('[0-9A-F]{8}',crc) or int(crc,16)!=zlib.crc32(line.rsplit(b'|',1)[0]):
        raise ValueError('checksum mismatch')
    return int(session), int(seq), kind, payload

class Decoder:
    def __init__(self):
        self.buf=bytearray()
        self.dropping=False
        self.errors=0
    def feed(self, chunk):
        for byte in chunk:
            if byte==10:
                if not self.dropping:
                    try: yield decode(bytes(self.buf))
                    except ValueError: self.errors+=1
                self.buf.clear(); self.dropping=False
            elif not self.dropping:
                if len(self.buf)>=MAX_LINE:
                    self.buf.clear(); self.dropping=True; self.errors+=1
                else: self.buf.append(byte)
    def finish(self):
        """Account for a truncated final frame at end-of-stream (not per chunk)."""
        if self.buf:
            self.errors+=1
        self.buf.clear()
        self.dropping=False
