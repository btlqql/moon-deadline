"""Replay the Cortex-M3 acceptance suite or verify a downloaded CI artifact."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from rtos import ROOT, VERSION, qemu_command, tool, validate_uart


FAULTS = (("stack", 72), ("allocation", 81), ("initialization", 88))
SCENARIOS = tuple((scenario, None, None) for scenario in range(1, 6))
CASES = SCENARIOS + tuple((1, name, panic) for name, panic in FAULTS)


def case_path(scenario, fault):
    return f"scenario-{scenario}" + (f"-{fault}" if fault else "")


UPSTREAM_LICENSE_DIGESTS = {
    "licenses/moonbit-native-runtime/LICENSE": "c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4",
    "licenses/moonbit-core/LICENSE": "86460c45017ffacb9aa9e18850fa9fdb036339dc8851125465f4a3f3442fc894",
    "licenses/moonbit-core/NOTICE": "a20a618afc132a32e340f567fc2fb4296cfbefda7284422b6085afcd394e478d",
}
LICENSE_PATHS = ("LICENSE", "NOTICE", *UPSTREAM_LICENSE_DIGESTS)
ARTIFACT_NAMES = tuple(
    f"{case_path(scenario, fault)}/{name}"
    for scenario, fault, _ in CASES
    for name in ("build.log", "firmware.elf", "firmware.map", "result.json", "uart.log")
)


def license_files():
    # Keep the distribution bytes independent of checkout line-ending settings.
    files = {name: (ROOT / name).read_bytes().replace(b"\r\n", b"\n") for name in LICENSE_PATHS}
    for name, expected in UPSTREAM_LICENSE_DIGESTS.items():
        if sha256(files[name]).hexdigest() != expected:
            raise ValueError(f"licensed reference differs from the pinned upstream copy: {name}")
    return files


def check_link_map(data):
    _, marker, entries = data.partition(b"Linker script and memory map")
    lines = entries.splitlines()
    if not marker or not any(line.lstrip().startswith(b"LOAD ") for line in lines):
        raise ValueError("expected GNU linker map with an active link section")
    # The discarded inputs above this section and LOAD records do not retain code.
    if any(b"libgcc.a(" in line for line in lines):
        raise ValueError("libgcc member appears in the active link map; review distribution scope")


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
            if "link_map_sha256" in record:
                if sha256(read(f"{directory}/firmware.map")).hexdigest() != record["link_map_sha256"]:
                    raise ValueError("link map SHA-256 does not match result.json")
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


@contextmanager
def open_artifact(source, required_members=None):
    if source.is_dir():
        yield lambda name: (source / name).read_bytes()
    else:
        with ZipFile(source) as archive:
            members = archive.namelist()
            if len(members) != len(set(members)):
                raise ValueError("artifact ZIP contains duplicate member names")
            if required_members is not None and set(members) != set(required_members):
                missing = sorted(set(required_members) - set(members))
                unexpected = sorted(set(members) - set(required_members))
                raise ValueError(f"unexpected firmware ZIP contents: missing {missing}; extra {unexpected}")
            yield archive.read


def audit_artifact(source, commit, rerun=None, *, distribution=False):
    members = ARTIFACT_NAMES + LICENSE_PATHS if distribution else None
    with open_artifact(source, members) as read:
        if distribution:
            for name, expected in license_files().items():
                if read(name) != expected:
                    raise ValueError(f"distribution license or notice differs: {name}")
            for name in ARTIFACT_NAMES:
                if name.endswith("/firmware.map"):
                    check_link_map(read(name))
            print("Verified project and upstream license copies, notices, and eight link maps.")
        audit_records(read, commit, rerun)


def package_artifact(source, destination, commit):
    if source.resolve() == destination.resolve():
        raise ValueError("use different input and output paths when packaging firmware")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, suffix=".zip", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with open_artifact(source) as read, ZipFile(temporary, "w", compression=ZIP_DEFLATED) as archive:
            for name in ARTIFACT_NAMES:
                archive.writestr(name, read(name))
            for name, contents in license_files().items():
                archive.writestr(name, contents)
        audit_artifact(temporary, commit, distribution=True)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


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

        audit_artifact(source, commit, rerun, distribution=True)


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
    parser.add_argument("--package", type=Path, help="write an audited release ZIP with licenses and notices")
    args = parser.parse_args()
    if args.replay_elf and args.artifact is None:
        parser.error("--replay-elf requires --artifact")
    if args.replay_elf and args.package:
        parser.error("--replay-elf cannot be combined with --package")
    try:
        if args.replay_elf:
            replay_artifact(args.artifact, args.commit)
        else:
            if args.artifact is None:
                replay(args.output.resolve())
            if args.package:
                package_artifact(args.artifact or args.output, args.package, args.commit)
            else:
                audit_artifact(args.artifact or args.output, args.commit, distribution=args.artifact is not None)
    except (BadZipFile, KeyError, OSError, TypeError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"Firmware verification failed: {error}", file=sys.stderr)
        return 1
    print("Verified five completed scenarios and three expected guard rejections.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
