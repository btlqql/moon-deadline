"""Reproduce the submitted 0.4.0 failures with RC1 using an isolated git snapshot."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
from rtos import ROOT, VERSION, tool

BASELINE = '8fbcd58d2e0612ab23407e36b65cba91e670832e'
out = ROOT / '_build/rc1-baseline'
snapshot = out / 'submitted-source'
snapshot.mkdir(parents=True, exist_ok=True)
home = Path(os.environ.get('MOON_HOME', 'D:/Codex/toolchains/moon-1.0.0-rc1' if os.name == 'nt' else str(Path.home()/'.moon')))
moonc = home / 'bin' / ('moonc.exe' if os.name == 'nt' else 'moonc')
compiler = subprocess.check_output([str(moonc), '-v'], text=True).strip()
if compiler.split()[0] != 'v' + VERSION:
    raise SystemExit(f'Requires {VERSION}; got {compiler}')
paths = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', BASELINE], cwd=ROOT, text=True).splitlines()
source_hashes = {}
for name in paths:
    if name == 'scripts/rtos.py' or name.startswith(('rtos/', 'firmware/', 'ports/')):
        data = subprocess.check_output(['git', 'show', f'{BASELINE}:{name}'], cwd=ROOT)
        target = snapshot / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        source_hashes[name] = hashlib.sha256(data).hexdigest()

steps = []


def execute(name, args):
    args = [str(arg) for arg in args]
    result = subprocess.run(args, cwd=snapshot, capture_output=True, text=True, encoding='utf-8', errors='replace')
    log = out / (name + '.log')
    log.write_text(json.dumps(args) + '\n' + result.stdout + result.stderr, encoding='utf-8')
    steps.append({'name': name, 'command': args, 'exit_code': result.returncode, 'log': log.name})
    return result.returncode, result.stdout + result.stderr


code, text = execute('build-failure', [sys.executable, snapshot/'scripts/rtos.py', '--scenario', '1', '--build-only', '--output', out])
if not code or 'core.core not found' not in text:
    raise SystemExit('The unchanged submission did not reproduce the missing core.core failure')
bundle = home / 'lib/core/_build/native/release/bundle'
case = out / 'scenario-1'
code, text = execute('layout-adaptation', [moonc, 'link-core', *(bundle/name/(name+'.core') for name in ('abort','builtin','prelude')),
    case/'rtos.core', case/'bare.core', '-main', 'btlqql/moon_deadline_firmware', '-o', case/'moonbit.c', '-target', 'native',
    '-pkg-config-path', snapshot/'firmware/moon.pkg'])
if code:
    raise SystemExit('The split-core-only adaptation failed before ARM linking')
port = snapshot / 'ports/cortex-m3'
code, text = execute('arm-link-failure', [tool('arm-none-eabi-gcc','ARM_GCC'), '-mcpu=cortex-m3', '-mthumb', '-Os', '-ffreestanding',
    '-fno-builtin', '-fwrapv', '-fno-strict-aliasing', '-ffunction-sections', '-fdata-sections', '-DMOONBIT_NATIVE_NO_SYS_HEADER',
    '-DSCENARIO=1', '-DRUN_TICKS=100', '-I', home/'include', '-nostdlib', '-Wl,--gc-sections', '-Wl,-Map='+str(case/'firmware.map'),
    '-T', port/'link.ld', port/'port.c', port/'runtime.c', port/'context.S', case/'moonbit.c', '-lgcc', '-o', case/'firmware.elf'])
if not code or 'undefined reference to `moonbit_runtime_init' not in text:
    raise SystemExit('The submitted runtime did not reproduce the missing moonbit_runtime_init symbol')
(out/'baseline.json').write_text(json.dumps({'source_head': BASELINE, 'moonc': compiler,
    'source_sha256': source_hashes, 'steps': steps, 'status': 'both_failures_reproduced'}, indent=2), encoding='utf-8')
print('Confirmed submitted core.core layout failure and, after only layout adaptation, missing moonbit_runtime_init')
