"""Collect previously executed QEMU results; does not manufacture test outcomes."""
from pathlib import Path
import argparse,hashlib,json,shutil,subprocess
from rtos import VERSION
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(__doc__)
parser.add_argument('--source',type=Path,default=ROOT/'_build/rtos')
parser.add_argument('--dest',type=Path,default=ROOT/'docs/evidence/rtos-20261207')
args=parser.parse_args()
source=args.source.resolve()
dest=args.dest.resolve()
dest.mkdir(parents=True,exist_ok=True)
results=[]
for name in [*(f'scenario-{i}' for i in range(1,6)),'scenario-1-stack','scenario-1-allocation','scenario-1-initialization']:
    item=json.loads((source/name/'result.json').read_text())
    log=(source/name/'uart.log').read_text()
    elf=source/name/'firmware.elf'
    assert item['elf_sha256']==hashlib.sha256(elf.read_bytes()).hexdigest()
    assert item['moonc'].split()[0]=='v'+VERSION and item['core_version']==VERSION
    assert item['reset_to_task_verified']
    for path,digest in item['source_sha256'].items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,path
    if item['expected_panic'] is None:
        assert item['status']=='passed' and item['exit_code']==0 and 'RTOS_PASS\n' in log
    else:
        assert item['status']=='guard_rejected' and item['exit_code']!=0 and f"PANIC {item['expected_panic']}\n" in log and 'RTOS_PASS' not in log
    for filename in ('result.json','uart.log','build.log'):
        shutil.copyfile(source/name/filename,dest/(name+'-'+filename))
    item['name']=name
    item['metrics']={line.split()[0]:int(line.split()[1]) for line in log.splitlines() if len(line.split())==2 and line.split()[1].isdigit()}
    results.append(item)
report={'source_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
    'platform':'QEMU MPS2 AN385 Cortex-M3; no physical-board validation',
    'positive_cases':5,'expected_guard_rejections':3,'results':results}
(dest/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
baseline=ROOT/'_build/rc1-baseline'
baseline_data=json.loads((baseline/'baseline.json').read_text(encoding='utf-8'))
assert baseline_data['status']=='both_failures_reproduced'
for name in ('baseline.json','build-failure.log','layout-adaptation.log','arm-link-failure.log'):
    shutil.copyfile(baseline/name,dest/('baseline-'+name))
print('Collected 5 executed passes and 3 expected guard rejections with matching ELF and source hashes, plus both baseline failures')
