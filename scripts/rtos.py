"""Build and run the pinned MoonBit RC3 Cortex-M3 firmware (Python 3.11+)."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, hashlib, json, os, re, shutil, subprocess, time, tomllib
from typing import Literal, TypedDict

ROOT = Path(__file__).resolve().parents[1]
VERSION = '1.0.0-rc3+59b6157b9'
ABI_HEADERS = ('moonbit.h', 'moonbit-fundamental.h', 'moonbit_runtime.h', 'moonbit_simd.h')
SELECT_EVENTS = (
    'SELECT 2 1 201', 'SELECT 2 0 101', 'SELECT_TIMEOUT 4', 'SELECT 4 0 102',
    'SELECT 5 1 202', 'SELECT 7 0 103', 'SELECT 7 0 104',
)
BUILD_LOG = None

class UARTProof(TypedDict):
    status: Literal['passed', 'guard_rejected']
    reset_to_task_verified: bool
    boot_sequence: list[str]
    tasks_ready: int
    first_task: int
    entered_tasks: list[int]
    metrics: dict[str, int]


def validate_uart(uart: str, exit_code: int, expected_panic: int | None,
                  *, scenario: int | None = None, ticks: int | None = None) -> UARTProof:
    """Validate one complete target execution; raise ValueError on invalid proof.

    This is also used to check downloaded artifacts without booting QEMU again.
    All startup records are unique except distinct task entries. Numeric fields
    have the exact decimal format printed by the port, with no trailing fields.
    """
    lines = uart.splitlines()
    startup: dict[str, tuple[int, int | None]] = {}
    entered: list[tuple[int, int]] = []
    metrics: dict[str, int] = {}
    metric_positions: list[int] = []
    activity_positions: list[int] = []
    selections: list[tuple[int, str]] = []
    terminals: list[tuple[int, str, int | None]] = []
    number = r'(0|[1-9][0-9]*)'
    startup_names = ('MOONDEADLINE_BOOT', 'MOONBIT_INIT_OK', 'TASKS_READY', 'FIRST_TASK')
    for position, line in enumerate(lines):
        name = line.split(maxsplit=1)[0] if line.split() else ''
        if name in startup_names:
            if name in startup:
                raise ValueError(f'Duplicate startup record: {name}')
            if name in startup_names[:2]:
                if line != name:
                    raise ValueError(f'Malformed startup record: {line}')
                value = None
            else:
                match = re.fullmatch(name + ' ' + number, line)
                if not match:
                    raise ValueError(f'Malformed startup record: {line}')
                value = int(match.group(1))
            startup[name] = (position, value)
        elif name == 'TASK_ENTER':
            match = re.fullmatch('TASK_ENTER ' + number, line)
            if not match:
                raise ValueError(f'Malformed task entry: {line}')
            entered.append((position, int(match.group(1))))
            activity_positions.append(position)
        elif name in ('SCENARIO', 'TICKS', 'SWITCHES', 'CHECKS', 'HEAP_BYTES',
                      'BOOT_ALLOCS', 'TRACE_STORED', 'TRACE_DROPPED'):
            match = re.fullmatch(name + ' ' + number, line)
            if not match or name in metrics:
                raise ValueError(f'Malformed or duplicate metric: {line}')
            metrics[name] = int(match.group(1))
            metric_positions.append(position)
            activity_positions.append(position)
        elif name in ('SELECT', 'SELECT_TIMEOUT'):
            selections.append((position, line))
            activity_positions.append(position)
        elif name in ('TASK_RUNS', 'TRACE'):
            fields = 2 if name == 'TASK_RUNS' else 4
            if not re.fullmatch(name + (' ' + number) * fields, line):
                raise ValueError(f'Malformed task activity record: {line}')
            activity_positions.append(position)
        elif name == 'PANIC':
            match = re.fullmatch('PANIC ' + number, line)
            if not match:
                raise ValueError(f'Malformed panic record: {line}')
            terminals.append((position, 'PANIC', int(match.group(1))))
        elif name == 'RTOS_PASS':
            if line != name:
                raise ValueError(f'Malformed completion record: {line}')
            terminals.append((position, 'RTOS_PASS', None))
        elif name in ('FAULT', 'HFSR', 'CHECK_FAIL'):
            raise ValueError(f'Target failure record: {line}')
    if len(startup) != len(startup_names) or not entered:
        raise ValueError('Reset-to-task startup sequence is incomplete')
    positions = [startup[name][0] for name in startup_names] + [entered[0][0]]
    if positions != sorted(positions):
        raise ValueError('Reset-to-task startup records are out of order')
    tasks_ready = startup['TASKS_READY'][1]
    first_task = startup['FIRST_TASK'][1]
    assert tasks_ready is not None and first_task is not None
    if tasks_ready < 1 or tasks_ready > 16:
        raise ValueError('Task count is outside the port capacity')
    task_ids = [task for _, task in entered]
    if first_task >= tasks_ready or any(task >= tasks_ready for task in task_ids):
        raise ValueError('Task identity is outside the created task set')
    if len(set(task_ids)) != len(task_ids):
        raise ValueError('A task entered more than once')
    if first_task != task_ids[0]:
        raise ValueError('First selected task differs from first actual task entry')
    if len(terminals) != 1:
        raise ValueError('Execution must contain exactly one completion or panic record')
    terminal_position, terminal_kind, panic = terminals[0]
    if terminal_position <= max(activity_positions):
        raise ValueError('Completion record precedes task execution or metrics')
    if expected_panic is None:
        if exit_code != 0 or terminal_kind != 'RTOS_PASS':
            raise ValueError('Positive scenario did not complete successfully')
        required = ('SCENARIO', 'TICKS', 'SWITCHES', 'CHECKS', 'HEAP_BYTES',
                    'BOOT_ALLOCS', 'TRACE_STORED', 'TRACE_DROPPED')
        if any(name not in metrics for name in required):
            raise ValueError('Positive scenario metrics are incomplete')
        if min(metric_positions) <= entered[-1][0] or metrics['TICKS'] < 1:
            raise ValueError('Positive scenario metrics precede task execution or contain no ticks')
        if scenario is not None and metrics['SCENARIO'] != scenario:
            raise ValueError('Recorded scenario differs from requested scenario')
        if ticks is not None and metrics['TICKS'] != ticks:
            raise ValueError('Recorded ticks differ from requested ticks')
        scenario = metrics['SCENARIO']
        if set(task_ids) != set(range(tasks_ready)):
            raise ValueError('Some created tasks never entered')
    elif exit_code == 0 or terminal_kind != 'PANIC' or panic != expected_panic:
        raise ValueError('Guard case did not reject with its one expected panic')
    if expected_panic is None:
        expected = SELECT_EVENTS if scenario == 6 else ()
        if tuple(line for _, line in selections) != expected:
            raise ValueError('Queue selection events differ from the expected tick, source or value')
        if selections and (selections[0][0] <= entered[0][0] or selections[-1][0] >= min(metric_positions)):
            raise ValueError('Queue selection events must occur between task entry and completion metrics')
    if scenario is not None:
        task_counts = {1: 5, 2: 4, 3: 4, 4: 3, 5: 4, 6: 3}
        first_tasks = {1: 2, 2: 3, 3: 1, 4: 1, 5: 1, 6: 1}
        if scenario not in task_counts or tasks_ready != task_counts[scenario] or first_task != first_tasks[scenario]:
            raise ValueError('Startup task configuration differs from requested scenario')
    return {'status': 'passed' if expected_panic is None else 'guard_rejected',
            'reset_to_task_verified': True, 'boot_sequence': [lines[i] for i in positions],
            'tasks_ready': tasks_ready, 'first_task': first_task,
            'entered_tasks': task_ids, 'metrics': metrics}

def tool(name, env):
    found = os.environ.get(env) or shutil.which(name)
    if not found and os.name == 'nt':
        found = next(Path('D:/Codex/tools/rtos').rglob(name + '.exe'), None)
    if not found:
        raise SystemExit(f'Set {env} or add {name} to PATH')
    return str(found)

def qemu_command(qemu: str, elf: str | Path) -> list[str]:
    """Shared target settings for fresh builds and independent ELF replay."""
    return [str(qemu),'-M','mps2-an385','-nographic','-semihosting','-icount',
            'shift=10,align=off,sleep=off','-kernel',str(elf)]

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
    BUILD_LOG = None
    started_at = datetime.now(timezone.utc).isoformat()
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--scenario', type=int, choices=range(1, 7), default=1)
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
    home = Path(os.environ.get('MOON_HOME', 'D:/Codex/toolchains/moon-1.0.0-rc3' if os.name == 'nt' else str(Path.home()/'.moon'))).resolve()
    moonc = home / 'bin' / ('moonc.exe' if os.name == 'nt' else 'moonc')
    compiler = run([moonc, '-v'], capture_output=True).stdout.strip()
    if compiler.split()[0] != 'v'+VERSION:
        raise SystemExit(f'Requires MoonBit {VERSION}; got {compiler}')
    core_mod = home/'lib/core/moon.mod'
    core_version = tomllib.loads(core_mod.read_text(encoding='utf-8'))['version']
    if core_version != VERSION:
        raise SystemExit(f'Requires matching core {VERSION}; got {core_version}')
    for filename in ('LICENSE', 'NOTICE'):
        upstream = (home/'lib/core'/filename).read_bytes().replace(b'\r\n', b'\n')
        shipped = (ROOT/'licenses/moonbit-core'/filename).read_bytes().replace(b'\r\n', b'\n')
        if upstream != shipped:
            raise SystemExit(f'Bundled core {filename} differs from the installed SDK')
    gcc, qemu = tool('arm-none-eabi-gcc', 'ARM_GCC'), tool('qemu-system-arm', 'QEMU_ARM')
    bundle = home / 'lib/core/_build/native/release/bundle'
    # RC3 takes explicit builtin and prelude interfaces at compile time.
    core_inputs = [bundle/name/(name+'.core') for name in ('abort','builtin','prelude')]
    interfaces = [bundle/'builtin/builtin.mi', bundle/'prelude/prelude.mi']
    headers = [home/'include'/name for name in ABI_HEADERS]
    for path in [*core_inputs, *interfaces, *headers]:
        if not path.is_file():
            raise SystemExit(f'Missing {path}; run moon -C "{home/"lib/core"}" bundle --target native')
    gcc_version = run([gcc,'--version'],capture_output=True).stdout.splitlines()[0]
    qemu_version = run([qemu,'--version'],capture_output=True).stdout.splitlines()[0]
    # Reject unavailable/mismatched tools before replacing previous evidence.
    out.mkdir(parents=True, exist_ok=True)
    for filename in ('result.json', 'uart.log', 'firmware.elf', 'firmware.map', 'moonbit.c'):
        (out/filename).unlink(missing_ok=True)
    BUILD_LOG = out/'build.log'
    BUILD_LOG.write_text('TOOLCHAIN_PREFLIGHT '+json.dumps({'moonc':compiler,'core':core_version,'gcc':gcc_version,'qemu':qemu_version})+'\n', encoding='utf-8')
    common = ['-i', str(interfaces[0])+':moonbitlang/core/builtin',
              '-i', str(interfaces[1])+':prelude', '-target', 'native']
    kernel_sources = [ROOT/'rtos'/f for f in ('kernel.mbt','sync.mbt','queue.mbt')]
    run([moonc, 'build-package', *kernel_sources, '-o', out/'rtos.core', '-pkg', 'btlqql/moon_deadline/rtos', *common])
    run([moonc, 'build-package', ROOT/'firmware/bridge.mbt', ROOT/'firmware/application.mbt', '-o', out/'bare.core', '-pkg', 'btlqql/moon_deadline_firmware', '-pkg-type', 'foreign_library', '-i', str(out/'rtos.mi')+':rt', *common])
    generated = out/'moonbit.c'
    run([moonc, 'link-core', *core_inputs, out/'rtos.core', out/'bare.core', '-main', 'btlqql/moon_deadline_firmware', '-o', generated, '-target', 'native'])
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
    manifest = {'status':'built', 'started_at_utc':started_at, 'source_head':source_head, 'scenario':a.scenario, 'ticks':ticks, 'elf_sha256':digest(elf), 'generated_c_sha256':digest(generated), 'gcc':gcc_version, 'moonc':compiler, 'core_version':core_version, 'qemu':qemu_version, 'platform':'QEMU mps2-an385 Cortex-M3; not a physical board',
                'source_sha256':{str(path.relative_to(ROOT)).replace('\\','/'):digest(path) for path in sources},
                'link_map_sha256':digest(out/'firmware.map'),
                'toolchain_sha256':{path.relative_to(home).as_posix():digest(path) for path in [core_mod,*core_inputs,*interfaces,*headers]}}
    (out/'result.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    if not a.build_only:
        start=time.monotonic()
        command=qemu_command(qemu,elf)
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
        manifest.update(status='failed',reset_to_task_verified=False)
        try:
            manifest.update(validate_uart(output,result.returncode,manifest['expected_panic'],scenario=a.scenario,ticks=ticks))
        except ValueError as error:
            manifest['verification_error']=str(error)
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
