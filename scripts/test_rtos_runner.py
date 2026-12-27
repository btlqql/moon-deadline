"""Regression checks for genuine UART evidence and failed-preflight preservation."""
from pathlib import Path
import json
import os
import subprocess
import sys
import unittest
import uuid
from zipfile import ZipFile
from rtos import ROOT, VERSION, validate_uart
from verify_firmware import (ARTIFACT_NAMES, RC1_VERSION, audit_artifact,
                             check_link_map, check_toolchain, license_files)

EVIDENCE = ROOT / 'docs/evidence/rtos-20261207'


class RunnerChecks(unittest.TestCase):
    def setUp(self):
        self.good = (EVIDENCE/'scenario-1-uart.log').read_text(encoding='utf-8')
        self.guard = (EVIDENCE/'scenario-1-stack-uart.log').read_text(encoding='utf-8')

    def check_rejected(self, text, *, exit_code=0, panic=None, scenario=1, ticks=100):
        with self.assertRaises(ValueError):
            validate_uart(text, exit_code, panic, scenario=scenario, ticks=ticks)

    def test_all_eight_archived_executions(self):
        names = [*(f'scenario-{i}' for i in range(1,6)),
                 'scenario-1-stack', 'scenario-1-allocation', 'scenario-1-initialization']
        for name in names:
            with self.subTest(name=name):
                item = json.loads((EVIDENCE/(name+'-result.json')).read_text(encoding='utf-8'))
                proof = validate_uart((EVIDENCE/(name+'-uart.log')).read_text(encoding='utf-8'),
                                      item['exit_code'], item['expected_panic'],
                                      scenario=item['scenario'], ticks=item['ticks'])
                self.assertEqual(proof['status'], item['status'])
                self.assertEqual(proof['first_task'], proof['entered_tasks'][0])

    def test_duplicate_or_restarted_startup(self):
        for marker in ('MOONDEADLINE_BOOT', 'MOONBIT_INIT_OK', 'TASKS_READY 5', 'FIRST_TASK 2'):
            with self.subTest(marker=marker):
                self.check_rejected(self.good + marker + '\n')

    def test_startup_order(self):
        self.check_rejected(self.good.replace('MOONDEADLINE_BOOT\nMOONBIT_INIT_OK',
                                             'MOONBIT_INIT_OK\nMOONDEADLINE_BOOT'))

    def test_first_selected_task_must_be_first_actual_task(self):
        self.check_rejected(self.good.replace('FIRST_TASK 2', 'FIRST_TASK 1'))

    def test_exact_numeric_records(self):
        for record in ('FIRST_TASK 2', 'TASK_ENTER 2', 'TASKS_READY 5'):
            with self.subTest(record=record):
                self.check_rejected(self.good.replace(record, record+' extra', 1))
                self.check_rejected(self.good.replace(record, record.replace(' ', '\t'), 1))

    def test_out_of_range_and_duplicate_task_entries(self):
        self.check_rejected(self.good.replace('TASK_ENTER 2', 'TASK_ENTER 16', 1))
        self.check_rejected(self.good.replace('TASK_ENTER 2', 'TASK_ENTER 2\nTASK_ENTER 2', 1))

    def test_positive_completion_requires_every_created_task(self):
        self.check_rejected(self.good.replace('TASK_ENTER 0\n', '', 1))

    def test_guard_must_have_one_exclusive_expected_failure(self):
        self.check_rejected(self.guard+'PANIC 81\n', exit_code=1, panic=72)
        self.check_rejected(self.guard+'FAULT CFSR 1\n', exit_code=1, panic=72)
        self.check_rejected(self.guard+'RTOS_PASS\n', exit_code=1, panic=72)
        self.check_rejected(self.guard, exit_code=0, panic=72)
        self.check_rejected(self.guard, exit_code=1, panic=81)

    def test_terminal_record_must_follow_all_target_activity(self):
        self.check_rejected(self.good+'TRACE 101 1 0 0\n')
        self.check_rejected(self.good+'TASK_RUNS 0 1\n')

    def test_recorded_scenario_and_ticks_match_request(self):
        self.check_rejected(self.good, scenario=2)
        self.check_rejected(self.good, ticks=101)
        self.check_rejected(self.good.replace('TASKS_READY 5', 'TASKS_READY 4'))

    def test_select_proof_rejects_wrong_source_duplicate_and_missing_timeout(self):
        uart = (
            "MOONDEADLINE_BOOT\nMOONBIT_INIT_OK\nTASKS_READY 3\nFIRST_TASK 1\n"
            "TASK_ENTER 1\nTASK_ENTER 2\nTASK_ENTER 0\n"
            "SELECT 2 1 201\nSELECT 2 0 101\nSELECT_TIMEOUT 4\nSELECT 4 0 102\n"
            "SELECT 5 1 202\nSELECT 7 0 103\nSELECT 7 0 104\n"
            "SCENARIO 6\nTICKS 100\nSWITCHES 14\nCHECKS 26\nHEAP_BYTES 1560\n"
            "BOOT_ALLOCS 20\nTRACE_STORED 245\nTRACE_DROPPED 0\nRTOS_PASS\n"
        )
        validate_uart(uart, 0, None, scenario=6, ticks=100)
        self.check_rejected(uart.replace('SELECT 2 1 201', 'SELECT 2 0 201'), scenario=6)
        self.check_rejected(uart.replace('SELECT 7 0 104', 'SELECT 7 0 103'), scenario=6)
        self.check_rejected(uart.replace('SELECT_TIMEOUT 4\n', ''), scenario=6)

    def test_metrics_must_be_complete_unique_and_after_tasks(self):
        self.check_rejected(self.good.replace('CHECKS 8\n', '', 1))
        self.check_rejected(self.good.replace('CHECKS 8\n', 'CHECKS 8\nCHECKS 8\n', 1))
        self.check_rejected('TICKS 100\n'+self.good.replace('TICKS 100\n', '', 1))

    def test_failed_dependency_preflight_preserves_previous_outputs(self):
        # Keep the isolated test directory under the workspace for inspection.
        work = ROOT / '_build' / ('preflight-check-' + uuid.uuid4().hex)
        case = work / 'scenario-1'
        case.mkdir(parents=True)
        names = ('result.json', 'uart.log', 'firmware.elf', 'firmware.map', 'moonbit.c', 'build.log')
        before = {name: ('previous validated '+name).encode() for name in names}
        for name, data in before.items():
            (case/name).write_bytes(data)
        env = dict(os.environ, MOON_HOME=str(work/'missing-sdk'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-B', str(ROOT/'scripts/rtos.py'), '--output', str(work)],
                                cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual({name: (case/name).read_bytes() for name in names}, before)


class DistributionChecks(unittest.TestCase):
    def test_only_released_rc1_heads_can_use_the_old_toolchain(self):
        previous = "975a6f0beed232799d0d6279f7eafed0da7f1805"
        old = dict(source_head=previous, core_version=RC1_VERSION, moonc="v"+RC1_VERSION)
        check_toolchain(old)
        for head in (None, "f"*40):
            with self.assertRaisesRegex(ValueError, "compiler and core"):
                check_toolchain(dict(old, source_head=head))
            with self.assertRaisesRegex(ValueError, "compiler and core"):
                check_toolchain(dict(old, source_head=head, moonc="v"+VERSION))

    def test_rc3_requires_both_imported_interfaces(self):
        prefix = "lib/core/_build/native/release/bundle/"
        record = dict(source_head=None, core_version=VERSION, moonc="v"+VERSION,
                      toolchain_sha256={})
        for pkg in ("builtin", "prelude"):
            with self.assertRaisesRegex(ValueError, "interface digest for "+pkg):
                check_toolchain(record)
            record["toolchain_sha256"][prefix+pkg+"/"+pkg+".mi"] = "a"*64
        check_toolchain(record)

    def test_licenses_must_be_complete_and_match_the_upstream_copies(self):
        work = ROOT / '_build' / ('distribution-check-' + uuid.uuid4().hex)
        work.mkdir(parents=True)
        archive = work / 'firmware.zip'
        licenses = license_files()
        for name in ("licenses/moonbit-native-runtime/LICENSE", "licenses/moonbit-core/NOTICE"):
            with self.subTest(name=name):
                with ZipFile(archive, 'w') as writer:
                    for member in ARTIFACT_NAMES:
                        writer.writestr(member, b"")
                    for license_name, content in licenses.items():
                        if license_name != name:
                            writer.writestr(license_name, content)
                with self.assertRaisesRegex(ValueError, 'unexpected firmware ZIP contents'):
                    audit_artifact(archive, None, distribution=True)
                with ZipFile(archive, 'a') as writer:
                    writer.writestr(name, b"SPDX-License-Identifier: Apache-2.0")
                with self.assertRaisesRegex(ValueError, 'license or notice differs'):
                    audit_artifact(archive, None, distribution=True)

    def test_link_map_ignores_discarded_libgcc_but_rejects_retained_members(self):
        unlinked = b"Discarded input sections\n.text 0 4 libgcc.a(example.o)\n"
        linked = b"Linker script and memory map\nLOAD /toolchain/libgcc.a\n"
        check_link_map(unlinked + linked)
        with self.assertRaisesRegex(ValueError, 'active link map'):
            check_link_map(unlinked + linked + b" .text 0x1000 4 libgcc.a(example.o)\n")
        with self.assertRaisesRegex(ValueError, 'expected GNU linker map'):
            check_link_map(unlinked)


if __name__ == '__main__':
    unittest.main()
