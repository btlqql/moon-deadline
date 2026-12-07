"""Build and run the pinned MoonBit RC1 Cortex-M3 firmware (Python 3.11+)."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, hashlib, json, os, shutil, subprocess, time, tomllib

ROOT = Path(__file__).resolve().parents[1]
VERSION = '1.0.0-rc1+3c0520448'
BUILD_LOG = None

def tool(name, env):
    found = os.environ.get(env) or shutil.which(name)
    if not found and os.name == 'nt':
        found = next(Path('D:/Codex/tools/rtos').rglob(name + '.exe'), None)
    if not found:
        raise SystemExit(f'Set {env} or add {name} to PATH')
    return str(found)

def run(args, **kwargs):
    args = [str(arg) for arg in args]
    captured = kwargs.pop('capture_output', False)
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace', **kwargs)
    if BUILD_LOG:
        with BUILD_LOG.open('a', encoding='utf-8') as log:
            log.write(json.dumps(args) + '\n' + result.stdout + result.stderr)
    if result.returncode or not captured:
        print(result.stdout + result.stderr, end='')
    result.check_returncode()
    return result

def main():
    global BUILD_LOG
    started_at = datetime.now(timezone.utc).isoformat()
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--scenario', type=int, choices=range(1, 6), default=1)
    parser.add_argument('--ticks', type=int)
    parser.add_argument('--timeout', type=int, default=180)
    parser.add_argument('--output', type=Path, default=ROOT / '_build/rtos')
    parser.add_argument('--build-only', action='store_true')
    parser.add_argument('--verbose', action='store_true', help='Print the complete UART trace')
    parser.add_argument('--fault', choices=['stack','allocation','initialization'], help='Require a real guard failure (negative test)')
    a = parser.parse_args()
    ticks = a.ticks if a.ticks is not None else (150010 if a.scenario == 5 else 100)
    if ticks <= 0 or a.timeout <= 0:
        parser.error('ticks and timeout must be positive')
    out = a.output.resolve() / (f'scenario-{a.scenario}' + ('-'+a.fault if a.fault else ''))
    out.mkdir(parents=True, exist_ok=True)
    for filename in ('result.json', 'uart.log', 'firmware.elf', 'firmware.map', 'moonbit.c'):
        (out/filename).unlink(missing_ok=True)
    BUILD_LOG = out/'build.log'
    BUILD_LOG.write_text('', encoding='utf-8')
    home = Path(os.environ.get('MOON_HOME', 'D:/Codex/toolchains/moon-1.0.0-rc1' if os.name == 'nt' else str(Path.home()/'.moon'))).resolve()
    moonc = home / 'bin' / ('moonc.exe' if os.name == 'nt' else 'moonc')
    compiler = run([moonc, '-v'], capture_output=True).stdout.strip()
    if compiler.split()[0] != 'v'+VERSION:
        raise SystemExit(f'Requires MoonBit {VERSION}; got {compiler}')
    core_mod = home/'lib/core/moon.mod'
    core_version = tomllib.loads(core_mod.read_text(encoding='utf-8'))['version']
    if core_version != VERSION:
        raise SystemExit(f'Requires matching core {VERSION}; got {core_version}')
    gcc, qemu = tool('arm-none-eabi-gcc', 'ARM_GCC'), tool('qemu-system-arm', 'QEMU_ARM')
    bundle = home / 'lib/core/_build/native/release/bundle'
    # RC1 bundles individual packages, replacing the old monolithic core.core.
    core_inputs = [bundle/name/(name+'.core') for name in ('abort','builtin','prelude')]
    for path in [*core_inputs, bundle/'prelude/prelude.mi']:
        if not path.is_file():
            raise SystemExit(f'Missing {path}; run moon -C "{home/"lib/core"}" bundle --target native')
    common = ['-std-path', bundle, '-i', str(bundle/'prelude/prelude.mi')+':prelude', '-target', 'native']
    kernel_sources = [ROOT/'rtos'/f for f in ('kernel.mbt','sync.mbt','queue.mbt')]
    run([moonc, 'build-package', *kernel_sources, '-o', out/'rtos.core', '-pkg', 'btlqql/moon_deadline/rtos', *common])
    run([moonc, 'build-package', ROOT/'firmware/bridge.mbt', ROOT/'firmware/application.mbt', '-o', out/'bare.core', '-pkg', 'btlqql/moon_deadline_firmware', '-pkg-type', 'foreign_library', '-i', str(out/'rtos.mi')+':rt', *common])
    generated = out/'moonbit.c'
    run([moonc, 'link-core', *core_inputs, out/'rtos.core', out/'bare.core', '-main', 'btlqql/moon_deadline_firmware', '-o', generated, '-target', 'native', '-pkg-config-path', ROOT/'firmware/moon.pkg'])
    port = ROOT/'ports/cortex-m3'
    elf = out/'firmware.elf'
    fault_flags = ['-DINJECT_'+a.fault.upper()+'_FAULT'] if a.fault else []
    run([gcc, '-mcpu=cortex-m3', '-mthumb', '-Os', '-ffreestanding', '-fno-builtin', '-fwrapv', '-fno-strict-aliasing', '-ffunction-sections', '-fdata-sections', '-DMOONBIT_NATIVE_NO_SYS_HEADER', '-DMOONBIT_RC_BOUND_CHECK=1', '-DMOONBIT_TRIAL_DELETION=0', *fault_flags, f'-DSCENARIO={a.scenario}', f'-DRUN_TICKS={ticks}', '-I', home/'include', '-nostdlib', '-Wl,--gc-sections', '-Wl,-Map='+str(out/'firmware.map'), '-T', port/'link.ld', port/'port.c', port/'runtime.c', port/'context.S', generated, '-lgcc', '-o', elf])
    digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    sources = [*kernel_sources, ROOT/'firmware/bridge.mbt', ROOT/'firmware/application.mbt', ROOT/'firmware/moon.pkg', *(port/name for name in ('port.c','runtime.c','context.S','link.ld')), Path(__file__).resolve()]
    source_head = None
    if (ROOT/'.git').exists() and shutil.which('git'):
        # Downloaded source archives have no repository. Source hashes still
        # identify their inputs; never borrow an unrelated parent repository.
        revision = subprocess.run(['git','rev-parse','HEAD'], cwd=ROOT, capture_output=True, text=True)
        if revision.returncode == 0:
            source_head = revision.stdout.strip()
    manifest = {'status':'built', 'started_at_utc':started_at, 'source_head':source_head, 'scenario':a.scenario, 'ticks':ticks, 'elf_sha256':digest(elf), 'generated_c_sha256':digest(generated), 'gcc':run([gcc,'--version'],capture_output=True).stdout.splitlines()[0], 'moonc':compiler, 'core_version':core_version, 'qemu':run([qemu,'--version'],capture_output=True).stdout.splitlines()[0], 'platform':'QEMU mps2-an385 Cortex-M3; not a physical board',
                'source_sha256':{str(path.relative_to(ROOT)).replace('\\','/'):digest(path) for path in sources},
                'toolchain_sha256':{str(path.relative_to(home)).replace('\\','/'):digest(path) for path in [core_mod,*core_inputs,*(home/'include'/name for name in ('moonbit.h','moonbit_runtime.h','moonbit_simd.h'))]}}
    (out/'result.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    if not a.build_only:
        start=time.monotonic()
        command=[qemu,'-M','mps2-an385','-nographic','-semihosting','-icount','shift=10,align=off,sleep=off','-kernel',str(elf)]
        manifest['qemu_command']=command
        try:
            result=subprocess.run(command,capture_output=True,text=True,timeout=a.timeout)
        except subprocess.TimeoutExpired as error:
            (out/'uart.log').write_bytes((error.stdout or b'')+(error.stderr or b''))
            manifest.update(status='failed',error=f'QEMU exceeded {a.timeout}s')
            (out/'result.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
            raise SystemExit('QEMU timed out; see uart.log') from error
        output=result.stdout+result.stderr
        (out/'uart.log').write_text(output,encoding='utf-8')
        manifest.update(exit_code=result.returncode,wall_seconds=round(time.monotonic()-start,3))
        manifest['expected_panic'] = {'stack':72,'allocation':81,'initialization':88}.get(a.fault)
        lines=output.splitlines()
        markers=['MOONDEADLINE_BOOT','MOONBIT_INIT_OK','TASKS_READY ','FIRST_TASK ','TASK_ENTER ']
        positions=[next((i for i,line in enumerate(lines) if (line.startswith(marker) if marker.endswith(' ') else line==marker)),-1) for marker in markers]
        manifest['reset_to_task_verified']=-1 not in positions and positions==sorted(positions)
        if manifest['reset_to_task_verified']:
            manifest['boot_sequence']=[lines[i] for i in positions]
            manifest['reset_to_task_verified']=lines[positions[3]].split()[1]==lines[positions[4]].split()[1]
        manifest['status']='failed'
        if manifest['reset_to_task_verified']:
            if a.fault and result.returncode and f"PANIC {manifest['expected_panic']}" in lines and 'RTOS_PASS' not in lines:
                manifest['status']='guard_rejected'
            elif not a.fault and not result.returncode and lines.count('RTOS_PASS')==1 and not any(line.startswith(('PANIC ','FAULT ','CHECK_FAIL ')) for line in lines):
                manifest['status']='passed'
        manifest['finished_at_utc']=datetime.now(timezone.utc).isoformat()
        (out/'result.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
        print(output if a.verbose else '\n'.join(line for line in output.splitlines() if not line.startswith('TRACE ')))
        if a.fault:
            if manifest['status'] != 'guard_rejected':
                raise SystemExit('Expected guard failure was not detected')
            print('GUARD_REJECTION_PASS')
        elif manifest['status'] != 'passed':
            raise SystemExit('Firmware validation failed; see uart.log')
    else:
        (out/'result.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')

if __name__ == '__main__':
    main()
