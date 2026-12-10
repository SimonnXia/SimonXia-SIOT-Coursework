#!/usr/bin/env python3
"""Cross-check real C++ wire encoding with the existing Recorder JS receiver.
Uses transient synthetic frames only. Does not open serial or touch databases.
"""
from pathlib import Path
import subprocess, tempfile, json, argparse
p=argparse.ArgumentParser();p.add_argument('--recorder',type=Path,required=True);a=p.parse_args()
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix='siot-wire-test-') as temp:
 d=Path(temp);cpp=d/'emit.cc';exe=d/'emit'
 cpp.write_text(r'''
#include "wire.hpp"
#include <iostream>
int main(){
 const char* kinds[]={"SOUND","SOUND","LUX","LUX"};
 const char* payloads[]={"{\"dbfs\":-36.25,\"valid\":true,\"uptime_ms\":1000}","{\"dbfs\":null,\"valid\":false,\"uptime_ms\":2000}","{\"lux\":120.8,\"valid\":true,\"uptime_ms\":1000}","{\"lux\":null,\"valid\":false,\"uptime_ms\":2000}"};
 for(int i=0;i<4;i++){siot::Frame f;f.session=i<2?100:200;f.seq=i+1;f.kind=kinds[i];f.payload=payloads[i];std::cout<<siot::encode(f);}
}
''')
 subprocess.run(['c++','-std=c++17','-I'+str(root/'common'),str(cpp),'-o',str(exe)],check=True)
 frames=subprocess.check_output([str(exe)],text=True)
 js='''const assert=require('node:assert/strict');const api=require(process.argv[1]);let input='';process.stdin.on('data',x=>input+=x);process.stdin.on('end',()=>{const f=input.trim().split('\\n').map(api.decode);assert.equal(f.length,4);assert.deepEqual(f.map(x=>x.value),[-36.25,null,120.8,null]);assert.deepEqual(f.map(x=>x.session),[100,100,200,200]);assert.equal(api.decode(input.split('\\n')[0].replace('-36.25','-36.26')),null);console.log('Recorder contract: 4 synthetic C++ frames decoded; corrupt CRC rejected. No serial or database access.');});'''
 subprocess.run(['node','-e',js,str(a.recorder.resolve()/'web/serial_protocol.js')],input=frames,text=True,check=True)
