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
SCENARIOS = tuple((scenario, None, None) for scenario in range(1, 7))
CASES = SCENARIOS + tuple((1, name, panic) for name, panic in FAULTS)
# The RC1 releases before queue selection had five passing scenarios.
FIRST_RC1_HEAD = "e5d325f85870a71ce8d0a49efd2f5352e1fc1015"
LEGACY_HEADS = {
    FIRST_RC1_HEAD,
    "bc01c2c387fa82c8521272f55e2d34e28088e975",
    "4ba142b10000169b6aa540b1c1264411e1394751",
}
# v0.5.0 ran all nine cases on RC1. Its NOTICE and compiler are historical,
# but its scenario count and link map checks must not be downgraded.
RC1_HEADS = LEGACY_HEADS | {"975a6f0beed232799d0d6279f7eafed0da7f1805"}
RC1_VERSION = "1.0.0-rc1+3c0520448"
RC1_NOTICE = "a20a618afc132a32e340f567fc2fb4296cfbefda7284422b6085afcd394e478d"


def case_path(scenario, fault):
    return f"scenario-{scenario}" + (f"-{fault}" if fault else "")


UPSTREAM_LICENSE_DIGESTS = {
    "licenses/moonbit-native-runtime/LICENSE": "c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4",
    "licenses/moonbit-core/LICENSE": "86460c45017ffacb9aa9e18850fa9fdb036339dc8851125465f4a3f3442fc894",
    "licenses/moonbit-core/NOTICE": "463e73022973b5209cbcd260b9b593abc7f326a39f05dd25f6adbef2e45b3956",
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


def check_toolchain(record):
    expected = RC1_VERSION if record["source_head"] in RC1_HEADS else VERSION
    if record["core_version"] != expected or record["moonc"].split()[0] != f"v{expected}":
        raise ValueError(f"expected compiler and core {expected}")
    if expected == VERSION:
        for pkg in ("builtin", "prelude"):
            path = f"lib/core/_build/native/release/bundle/{pkg}/{pkg}.mi"
            digest = record["toolchain_sha256"].get(path, "")
            if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
                raise ValueError(f"missing RC3 interface digest for {pkg}")


def audit_records(read, requested_commit, rerun, cases):
    common = None
    for scenario, fault, panic in cases:
        directory = case_path(scenario, fault)
        record = json.loads(read(f"{directory}/result.json"))
        elf = read(f"{directory}/firmware.elf")
        uart = read(f"{directory}/uart.log").decode("utf-8")
        try:
            if record["scenario"] != scenario or record["expected_panic"] != panic:
                raise ValueError("scenario or expected panic differs from the suite")
            if record["ticks"] != (150010 if scenario == 5 else 100):
                raise ValueError("unexpected number of configured ticks")
            check_toolchain(record)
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
            if "link_map_sha256" in record or record["source_head"] not in LEGACY_HEADS:
                if sha256(read(f"{directory}/firmware.map")).hexdigest() != record["link_map_sha256"]:
                    raise ValueError("link map SHA-256 does not match result.json")
            outcome = validate_uart(uart, record["exit_code"], panic, scenario=scenario, ticks=record["ticks"])
            if outcome["status"] != record["status"] or outcome["status"] not in ("passed", "guard_rejected"):
                raise ValueError("UART outcome does not match a successful result")
            fields = ("reset_to_task_verified", "boot_sequence")
            if record["source_head"] != FIRST_RC1_HEAD:
                fields += ("metrics", "entered_tasks", "first_task", "tasks_ready")
            for field in fields:
                if outcome[field] != record[field]:
                    raise ValueError(f"UART proof disagrees with {field} in result.json")
            if rerun is not None:
                rerun(elf, scenario, record["ticks"], panic)
        except (IndexError, KeyError, TypeError, ValueError) as error:
            raise ValueError(f"{directory}: {error}") from error
        detail = "; QEMU replay verified" if rerun is not None else ""
        print(f"{directory}: {outcome['status']}, ARM ELF SHA-256 and reset-to-task UART verified{detail}")


@contextmanager
def open_artifact(source):
    if source.is_dir():
        yield (lambda name: (source / name).read_bytes()), None
    else:
        with ZipFile(source) as archive:
            members = archive.namelist()
            if len(members) != len(set(members)):
                raise ValueError("artifact ZIP contains duplicate member names")
            yield archive.read, set(members)


def audit_artifact(source, commit, rerun=None, *, distribution=False):
    with open_artifact(source) as (read, members):
        cases = CASES
        if distribution:
            if members is not None and not set(LICENSE_PATHS).issubset(members):
                raise ValueError("unexpected firmware ZIP contents: missing license or notice")
            files = license_files()
            # Check fixed text before parsing untrusted result records.
            notice = "licenses/moonbit-core/NOTICE"
            actual = sha256(read(notice)).hexdigest()
            if actual not in (RC1_NOTICE, UPSTREAM_LICENSE_DIGESTS[notice]):
                raise ValueError(f"distribution license or notice differs: {notice}")
            for name, contents in files.items():
                if name != notice and read(name) != contents:
                    raise ValueError(f"distribution license or notice differs: {name}")
            head = json.loads(read("scenario-1/result.json"))["source_head"]
            expected_notice = RC1_NOTICE if head in RC1_HEADS else UPSTREAM_LICENSE_DIGESTS[notice]
            if actual != expected_notice:
                raise ValueError("distribution core NOTICE differs from the release toolchain")
            legacy = head in LEGACY_HEADS
            if legacy:
                cases = tuple(case for case in CASES if case[0] != 6)
            expected = {name for name in ARTIFACT_NAMES if not legacy or not name.startswith("scenario-6/")}
            if members is not None and members != expected.union(LICENSE_PATHS):
                raise ValueError("unexpected firmware ZIP contents: incomplete or extra evidence")
            for name in expected:
                if name.endswith("/firmware.map"):
                    check_link_map(read(name))
            print(f"Verified project and upstream license copies, notices, and {len(cases)} link maps.")
        audit_records(read, commit, rerun, cases)
        print(f"Verified {len(cases) - len(FAULTS)} completed scenarios and {len(FAULTS)} expected guard rejections.")


def package_artifact(source, destination, commit):
    if source.resolve() == destination.resolve():
        raise ValueError("use different input and output paths when packaging firmware")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, suffix=".zip", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with open_artifact(source) as (read, _), ZipFile(temporary, "w", compression=ZIP_DEFLATED) as archive:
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
