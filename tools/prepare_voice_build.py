#!/usr/bin/env python3
"""Stage an isolated Xiaozhi build; optionally compile. Never flash or open serial."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'vendor/xiaozhi'
PATCH = ROOT / 'firmware/voice_overlay/xiaozhi-2.1.0-hooks.patch'
OLEDS = {
    'ssd1306-128x32': 'CONFIG_OLED_SSD1306_128X32',
    'ssd1306-128x64': 'CONFIG_OLED_SSD1306_128X64',
    'sh1106-128x64': 'CONFIG_OLED_SH1106_128X64',
}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_logged(command, cwd, log, timeout):
    # A timeout must also stop Ninja/compiler children, not just idf.py.
    process = subprocess.Popen(command, cwd=cwd, stdout=log,
                               stderr=subprocess.STDOUT, start_new_session=True)
    try:
        return process.wait(timeout=timeout)
    except (subprocess.TimeoutExpired, KeyboardInterrupt):
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
        raise


def verify_configuration(path, variant, oled):
    """Check effective Kconfig, not merely the requested defaults."""
    config = {}
    for line in path.read_text().splitlines():
        if line.startswith('CONFIG_') and '=' in line:
            name, value = line.split('=', 1)
            config[name] = value
    required = {
        'CONFIG_IDF_TARGET': '"esp32s3"',
        'CONFIG_BOARD_TYPE_BREAD_COMPACT_WIFI': 'y',
        OLEDS[oled]: 'y',
        'CONFIG_ESPTOOLPY_FLASHSIZE_16MB': 'y',
        'CONFIG_SPIRAM': 'y',
        'CONFIG_SPIRAM_MODE_OCT': 'y',
    }
    if variant == 'hooks':
        required['CONFIG_SIOT_VOICE_HOOKS'] = 'y'
    mismatches = [name for name, value in required.items() if config.get(name) != value]
    disabled = ['CONFIG_SEND_WAKE_WORD_DATA', 'CONFIG_USE_AUDIO_DEBUGGER',
                'CONFIG_USE_ACOUSTIC_WIFI_PROVISIONING']
    if variant == 'baseline':
        disabled.append('CONFIG_SIOT_VOICE_HOOKS')
    mismatches.extend(name for name in disabled if config.get(name, 'n') != 'n')
    return mismatches


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', type=Path, required=True,
                        help='New absolute path without spaces, outside vendor')
    parser.add_argument('--variant', choices=['baseline', 'hooks'], required=True)
    parser.add_argument('--oled', choices=OLEDS, required=True,
                        help='Explicit build assumption, NOT hardware identification')
    parser.add_argument('--build', action='store_true',
                        help='Run idf.py build after staging; IDF must be activated')
    parser.add_argument('--timeout', type=int, default=1200)
    args = parser.parse_args()
    dest = args.destination.expanduser().resolve()
    if not args.destination.expanduser().is_absolute() or any(c.isspace() for c in str(dest)):
        parser.error('ESP-IDF requires an absolute destination without whitespace')
    vendor_root = (ROOT / 'vendor').resolve()
    if dest.exists() or dest == vendor_root or vendor_root in dest.parents:
        parser.error('Destination must be new and outside vendor; nothing will be overwritten')
    if not (SOURCE / 'CMakeLists.txt').is_file():
        parser.error('Missing vendor/xiaozhi source')
    if args.timeout <= 0:
        parser.error('timeout must be positive')
    idf = shutil.which('idf.py')
    if args.build and not idf:
        parser.error('idf.py unavailable: activate ESP-IDF first, or omit --build to stage only')

    source_hashes = {str(p.relative_to(SOURCE)): sha256(p)
                     for p in sorted(SOURCE.rglob('*')) if p.is_file()}
    shutil.copytree(SOURCE, dest, ignore=shutil.ignore_patterns(
        '.git', 'build', 'managed_components', 'sdkconfig', 'sdkconfig.old', '__pycache__'))
    evidence = dest / 'siot-evidence'
    evidence.mkdir()
    (evidence / 'source_sha256.json').write_text(json.dumps(source_hashes, indent=2) + '\n')
    if args.variant == 'hooks':
        subprocess.run(['git', 'apply', '--check', str(PATCH)], cwd=dest, check=True)
        subprocess.run(['git', 'apply', str(PATCH)], cwd=dest, check=True)
        shutil.copy2(PATCH, evidence / PATCH.name)

    # Same explicit board/display/privacy choices for both builds. Baseline has
    # unmodified vendor C++ source. This is not the seller's 0.3.2 binary profile.
    defaults = [
        'CONFIG_BOARD_TYPE_BREAD_COMPACT_WIFI=y',
        OLEDS[args.oled] + '=y',
        'CONFIG_SEND_WAKE_WORD_DATA=n',
        'CONFIG_USE_AUDIO_DEBUGGER=n',
        'CONFIG_USE_ACOUSTIC_WIFI_PROVISIONING=n',
    ]
    if args.variant == 'hooks':
        defaults.append('CONFIG_SIOT_VOICE_HOOKS=y')
    (dest / 'siot.defaults').write_text('\n'.join(defaults) + '\n')
    command = [idf or 'idf.py', '-DIDF_TARGET=esp32s3',
               '-DSDKCONFIG_DEFAULTS=sdkconfig.defaults;siot.defaults',
               '-DBOARD_TYPE=bread-compact-wifi',
               '-DBOARD_NAME=bread-compact-wifi', 'build']
    result = {
        'created_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'variant': args.variant, 'oled_build_assumption': args.oled,
        'target': 'esp32s3', 'source_version': '2.1.0',
        'memory_build_assumption': 'vendor ESP32-S3 defaults: 16MB flash, octal PSRAM',
        'hooks_patch_sha256': sha256(PATCH) if args.variant == 'hooks' else None,
        'source_manifest_sha256': sha256(evidence / 'source_sha256.json'),
        'build_command_argv': command, 'status': 'prepared_not_compiled',
        'hardware_tested': False, 'flashed': False,
        'note': 'No UART or strong hooks. Wake detector remains vendor default; '
                'button-only continuous ambient capture is not implemented.',
    }
    result_path = evidence / 'result.json'
    result_path.write_text(json.dumps(result, indent=2) + '\n')
    print(f'Prepared {dest}\nEvidence: {result_path}', flush=True)
    if not args.build:
        print('PREPARATION ONLY: no ESP32 compilation and no hardware access.')
        return 0

    result['status'] = 'build_started'
    result_path.write_text(json.dumps(result, indent=2) + '\n')
    log_path = evidence / 'build.log'
    print(f'Compiling; output: {log_path}', flush=True)
    code = 1
    try:
        with log_path.open('w') as log:
            version_code = run_logged([idf, '--version'], dest, log, 30)
            if version_code != 0:
                raise subprocess.CalledProcessError(version_code, [idf, '--version'])
            code = run_logged(command, dest, log, args.timeout)
        result['idf_exit_code'] = code
        result['status'] = 'target_build_passed' if code == 0 else 'target_build_failed'
        if code == 0:
            result['configuration_mismatches'] = verify_configuration(
                dest / 'sdkconfig', args.variant, args.oled)
            if result['configuration_mismatches']:
                result['status'] = 'target_build_configuration_mismatch'
                code = 2
    except (OSError, subprocess.SubprocessError, KeyboardInterrupt) as error:
        code = 1
        result['status'] = 'target_build_failed'
        result['error'] = str(error)
    finally:
        result['wrapper_exit_code'] = code
        result['finished_utc'] = dt.datetime.now(dt.timezone.utc).isoformat()
        result['artifacts_sha256'] = {
            str(p.relative_to(dest)): sha256(p)
            for p in [dest / 'sdkconfig', dest / 'dependencies.lock',
                      dest / 'build/xiaozhi.bin', dest / 'build/xiaozhi.elf'] if p.is_file()
        }
        result_path.write_text(json.dumps(result, indent=2) + '\n')
    print(f"{result['status']}; see {log_path}. No hardware tested or flashed.")
    return code


if __name__ == '__main__':
    sys.exit(main())
