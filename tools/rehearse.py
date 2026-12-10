#!/usr/bin/env python3
"""Host-only C++/Python verification. No ESP32 build, no hardware access."""
from pathlib import Path
import shutil
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
(ROOT/'.build').mkdir(exist_ok=True)
compiler=shutil.which('clang++')
if compiler is None:
    sys.exit('HOST CHECK BLOCKED: clang++ is required; no target build attempted.')

def run(label, args):
    print(label, flush=True)
    subprocess.run(args,cwd=ROOT,check=True)

print('HOST ONLY: native compiler, synthetic inputs, temporary pseudo-terminal; no hardware ports.',flush=True)
run('Compiler version:',[compiler,'--version'])
flags=['-std=c++11','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-fno-omit-frame-pointer']
run('Compile W1 protocol tests (ASan/UBSan):',
    [compiler,*flags,'tests/wire_test.cpp','-o','.build/wire_test'])
run('Compile audio feature tests (ASan/UBSan):',
    [compiler,*flags,'tests/test_audio_features.cpp','-o','.build/test_audio_features'])
run('Run synthetic audio feature tests:',[str(ROOT/'.build/test_audio_features')])
run('Compile default voice hook translation unit (host only):',
    [compiler,*flags,'-c','firmware/voice_overlay/files/main/siot/voice_hooks.cc','-o','.build/voice_hooks.o'])
run('Run Python, C++ interoperability and pseudo-terminal integration tests:',
    [sys.executable,'-B','-m','unittest','discover','-s','tests','-v'])
print('HOST ONLY PASS: W1 + audio features + weak hook compilation + synthetic capture tests; ESP32 firmware and hardware NOT tested.')
