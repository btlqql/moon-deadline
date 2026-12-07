"""Replay the Cortex-M3 acceptance suite or verify a downloaded CI artifact."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from rtos import ROOT, VERSION, qemu_command, tool, validate_uart


FAULTS = (("stack", 72), ("allocation", 81), ("initialization", 88))
SCENARIOS = tuple((scenario, None, None) for scenario in range(1, 6))
CASES = SCENARIOS + tuple((1, name, panic) for name, panic in FAULTS)


def case_path(scenario, fault):
    return f"scenario-{scenario}" + (f"-{fault}" if fault else "")


def audit_records(read, requested_commit, rerun):
    common = None
    for scenario, fault, panic in CASES:
        directory = case_path(scenario, fault)
        record = json.loads(read(f"{directory}/result.json"))
        elf = read(f"{directory}/firmware.elf")
        uart = read(f"{directory}/uart.log").decode("utf-8")
        try:
            if record["scenario"] != scenario or record["expected_panic"] != panic:
                raise ValueError("scenario or expected panic differs from the suite")
            if record["ticks"] != (150010 if scenario == 5 else 100):
                raise ValueError("unexpected number of configured ticks")
            if record["core_version"] != VERSION or record["moonc"].split()[0] != f"v{VERSION}":
                raise ValueError(f"expected compiler and core {VERSION}")
            if requested_commit is not None and record["source_head"] != requested_commit:
                raise ValueError("source commit does not match")
            shared_inputs = (record["source_head"], record["source_sha256"], record["toolchain_sha256"])
            if common is not None and shared_inputs != common:
                raise ValueError("source or toolchain inputs differ across cases")
            common = shared_inputs
            if elf[:6] != b"\x7fELF\x01\x01" or elf[18:20] != b"\x28\x00":
                raise ValueError("expected a 32-bit little-endian ARM ELF")
            if sha256(elf).hexdigest() != record["elf_sha256"]:
                raise ValueError("ELF SHA-256 does not match result.json")
            outcome = validate_uart(uart, record["exit_code"], panic, scenario=scenario, ticks=record["ticks"])
            if outcome["status"] != record["status"] or outcome["status"] not in ("passed", "guard_rejected"):
                raise ValueError("UART outcome does not match a successful result")
            for field in ("reset_to_task_verified", "boot_sequence"):
                if outcome[field] != record[field]:
                    raise ValueError(f"UART proof disagrees with {field} in result.json")
            if rerun is not None:
                rerun(elf, scenario, record["ticks"], panic)
        except (IndexError, KeyError, TypeError, ValueError) as error:
            raise ValueError(f"{directory}: {error}") from error
        detail = "; QEMU replay verified" if rerun is not None else ""
        print(f"{directory}: {outcome['status']}, ARM ELF SHA-256 and reset-to-task UART verified{detail}")


def audit_artifact(source, commit, rerun=None):
    if source.is_dir():
        audit_records(lambda name: (source / name).read_bytes(), commit, rerun)
    else:
        with ZipFile(source) as archive:
            members = archive.namelist()
            if len(members) != len(set(members)):
                raise ValueError("artifact ZIP contains duplicate member names")
            audit_records(archive.read, commit, rerun)


def replay_artifact(source, commit):
    qemu = tool("qemu-system-arm", "QEMU_ARM")
    builds = ROOT / "_build"
    builds.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="released-elf-", dir=builds) as work:
        path = Path(work) / "firmware.elf"

        def rerun(elf, scenario, ticks, panic):
            path.write_bytes(elf)
            process = subprocess.run(
                qemu_command(qemu, path), capture_output=True, timeout=180,
                text=True, encoding="utf-8", errors="replace",
            )
            validate_uart(process.stdout + process.stderr, process.returncode, panic, scenario=scenario, ticks=ticks)

        audit_artifact(source, commit, rerun)


def replay(output):
    for scenario, fault, _ in CASES:
        arguments = ["--scenario", str(scenario), "--output", str(output)]
        if fault:
            arguments += ["--fault", fault]
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts" / "rtos.py"), *arguments],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if result.returncode:
            raise ValueError(result.stdout + result.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--artifact", type=Path, help="verify an existing CI ZIP or directory without QEMU")
    source.add_argument("--output", type=Path, default=ROOT / "_build" / "rtos", help="directory for a full replay")
    parser.add_argument("--commit", help="require this source commit in every manifest")
    parser.add_argument("--replay-elf", action="store_true", help="run the verified ELF files with QEMU")
    args = parser.parse_args()
    if args.replay_elf and args.artifact is None:
        parser.error("--replay-elf requires --artifact")
    try:
        if args.replay_elf:
            replay_artifact(args.artifact, args.commit)
        else:
            if args.artifact is None:
                replay(args.output.resolve())
            audit_artifact(args.artifact or args.output, args.commit)
    except (BadZipFile, KeyError, OSError, TypeError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"Firmware verification failed: {error}", file=sys.stderr)
        return 1
    print("Verified five completed scenarios and three expected guard rejections.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
