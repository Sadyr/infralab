#!/usr/bin/python3 -I
"""Write RAID and self-service state as a textfile for the node exporter."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from calendar import timegm
from pathlib import Path
from typing import NamedTuple, NoReturn

# `perccli /c0 show all J`; the keys are those of perccli 007.0318. `J` stays last: that version
# prints no JSON when `nolog` follows it.
CONTROLLERS = "Controllers"
COMMAND_STATUS = "Command Status"
COMMAND_RESULT = "Status"
SUCCESS = "Success"
RESPONSE = "Response Data"
CONTROLLER_SECTION = "Status"
CONTROLLER_STATE = "Controller Status"
# (kind, list key, id key)
RAID_LISTS = (
    ("virtual_drive", "VD LIST", "DG/VD"),
    ("physical_drive", "PD LIST", "EID:Slt"),
)
ITEM_STATE = "State"
HEALTHY_STATES = {
    "controller": frozenset({"Optimal"}),
    "virtual_drive": frozenset({"Optl"}),
    "physical_drive": frozenset({"Onln", "UGood", "GHS", "DHS"}),
}
BATTERY_STATE = "BBU Status"
# The bits of the battery state, lowest first: MFI_BBU_STATE_* in sys/dev/ic/mfireg.h of OpenBSD.
BATTERY_BITS = (
    "pack missing",
    "voltage low",
    "temperature high",
    "charging",
    "discharging",
    "learn cycle requested",
    "learn cycle active",
    "learn cycle failed",
    "learn cycle timeout",
    "I2C error",
    "replace pack",
    "low capacity",
    "periodic learn required",
)
# The controller itself discharges and charges the battery in every learn cycle.
BATTERY_ROUTINE = frozenset(
    {
        "charging",
        "discharging",
        "learn cycle requested",
        "learn cycle active",
        "periodic learn required",
    }
)

COMMAND_TIMEOUT = 60.0
COMMAND_ENVIRONMENT = {"PATH": "/usr/sbin:/usr/bin", "LC_ALL": "C"}
BACKUP_NAME = re.compile(r"[0-9]{8}T[0-9]{6}Z")
# The backup command writes this file last; a directory without it is unfinished.
BACKUP_COMPLETE = "SHA256SUMS"


class CollectError(RuntimeError):
    pass


class RaidPart(NamedTuple):
    kind: str
    id: str
    state: str
    healthy: bool


class ServiceStatus(NamedTuple):
    admission: bool
    unresolved: int


def _document(text: str, source: str) -> object:
    try:
        value: object = json.loads(text)
    except json.JSONDecodeError as exc:
        raise CollectError(f"parse {source}: output is not JSON: {exc}") from exc
    return value


def _object(value: object, where: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise CollectError(f"parse {where}: not a JSON object")
    return {str(key): item for key, item in value.items()}


def _member(parent: dict[str, object], key: str, where: str) -> object:
    if key not in parent:
        raise CollectError(f"parse {where}: key {key!r} is missing")
    return parent[key]


def _child(parent: dict[str, object], key: str, where: str) -> dict[str, object]:
    return _object(_member(parent, key, where), f"{where}: key {key!r}")


def _string(parent: dict[str, object], key: str, where: str) -> str:
    value = _member(parent, key, where)
    if not isinstance(value, str):
        raise CollectError(f"parse {where}: key {key!r} is not a string")
    return value


def _items(parent: dict[str, object], key: str, where: str) -> list[object]:
    value = _member(parent, key, where)
    if not isinstance(value, list) or not value:
        raise CollectError(f"parse {where}: key {key!r} is not a non-empty list")
    return list(value)


def _part(kind: str, identifier: str, state: str) -> RaidPart:
    return RaidPart(kind, identifier, state, state in HEALTHY_STATES[kind])


def _battery(section: dict[str, object], where: str) -> RaidPart:
    value = _member(section, BATTERY_STATE, where)
    if isinstance(value, str):
        # "NA": the controller sees no battery.
        return RaidPart("battery", "BBU", value, False)
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise CollectError(f"parse {where}: key {BATTERY_STATE!r} is not a set of bits: {value!r}")
    names = [
        BATTERY_BITS[bit] if bit < len(BATTERY_BITS) else f"bit {bit}"
        for bit in range(value.bit_length())
        if value >> bit & 1
    ]
    return RaidPart("battery", "BBU", ", ".join(names) or "OK", BATTERY_ROUTINE.issuperset(names))


def parse_raid(text: str) -> list[RaidPart]:
    where = "perccli output"
    top = _object(_document(text, where), where)
    controllers = _items(top, CONTROLLERS, where)
    if len(controllers) != 1:
        raise CollectError(
            f"parse {where}: key {CONTROLLERS!r} has {len(controllers)} entries, expected 1"
        )
    controller = _object(controllers[0], f"{where}: key {CONTROLLERS!r}")
    command = _child(controller, COMMAND_STATUS, where)
    result = _string(command, COMMAND_RESULT, f"{where}: {COMMAND_STATUS}")
    if result != SUCCESS:
        raise CollectError(f"parse {where}: the command reported {result!r}")
    response = _child(controller, RESPONSE, where)
    section = _child(response, CONTROLLER_SECTION, f"{where}: {RESPONSE}")
    state = _string(section, CONTROLLER_STATE, f"{where}: {CONTROLLER_SECTION}")
    parts = [_part("controller", "0", state)]
    seen: set[tuple[str, str]] = set()
    for kind, listing, id_key in RAID_LISTS:
        for entry in _items(response, listing, f"{where}: {RESPONSE}"):
            item = _object(entry, f"{where}: {listing}")
            identifier = _string(item, id_key, f"{where}: {listing}")
            # Two identical series would make the node exporter reject the whole textfile.
            if (kind, identifier) in seen:
                raise CollectError(f"parse {where}: duplicate {kind} id {identifier!r}")
            seen.add((kind, identifier))
            parts.append(_part(kind, identifier, _string(item, ITEM_STATE, f"{where}: {listing}")))
    parts.append(_battery(section, f"{where}: {CONTROLLER_SECTION}"))
    return parts


def parse_status(text: str) -> ServiceStatus:
    where = "admin status output"
    top = _object(_document(text, where), where)
    admission = _member(top, "admission", where)
    if not isinstance(admission, bool):
        raise CollectError(f"parse {where}: key 'admission' is not a boolean")
    counts = _child(top, "counts", where)
    unresolved = _member(counts, "unresolved", f"{where}: counts")
    if not isinstance(unresolved, int) or isinstance(unresolved, bool):
        raise CollectError(f"parse {where}: key 'counts.unresolved' is not an integer")
    return ServiceStatus(admission, unresolved)


def last_backup(directory: Path) -> int:
    """Time of the newest complete backup, 0 when there is none."""
    try:
        with os.scandir(directory) as entries:
            names = [
                entry.name
                for entry in entries
                if BACKUP_NAME.fullmatch(entry.name)
                and entry.is_dir(follow_symlinks=False)
                and (directory / entry.name / BACKUP_COMPLETE).is_file()
            ]
    except OSError as exc:
        raise CollectError(f"list backups in {directory}: {exc}") from exc
    newest = 0
    for name in names:
        try:
            parsed = time.strptime(name, "%Y%m%dT%H%M%SZ")
        except ValueError as exc:
            raise CollectError(
                f"list backups in {directory}: {name} is not a valid timestamp"
            ) from exc
        newest = max(newest, timegm(parsed))
    return newest


def _label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _metric(name: str, description: str, samples: list[tuple[str, int]]) -> list[str]:
    lines = [f"# HELP {name} {description}", f"# TYPE {name} gauge"]
    return lines + [f"{name}{labels} {value}" for labels, value in samples]


def render(status: ServiceStatus, backup: int, raid: list[RaidPart] | None, now: int) -> str:
    lines = [
        *_metric(
            "infralab_collector_timestamp_seconds",
            "Time of the last successful collector run.",
            [("", now)],
        ),
        *_metric(
            "infralab_selfservice_admission_open",
            "1 when the self-service accepts new requests.",
            [("", int(status.admission))],
        ),
        *_metric(
            "infralab_selfservice_unresolved_operations",
            "Self-service operations without a terminal result.",
            [("", status.unresolved)],
        ),
        *_metric(
            "infralab_selfservice_last_backup_timestamp_seconds",
            "Time of the newest self-service backup, 0 when there is none.",
            [("", backup)],
        ),
    ]
    if raid is not None:
        lines += _metric(
            "infralab_raid_timestamp_seconds",
            "Time of the last successful RAID query.",
            [("", now)],
        )
        lines += _metric(
            "infralab_raid_healthy",
            "1 when the RAID part is in a healthy state.",
            [
                (
                    f'{{kind="{_label(part.kind)}",id="{_label(part.id)}",'
                    f'state="{_label(part.state)}"}}',
                    int(part.healthy),
                )
                for part in raid
            ],
        )
    return "\n".join(lines) + "\n"


def _run(argv: list[str], timeout: float) -> str:
    command = " ".join(argv)
    try:
        done = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env=COMMAND_ENVIRONMENT,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise CollectError(f"run {command!r}: timed out after {timeout:g} s") from exc
    except OSError as exc:
        raise CollectError(f"run {command!r}: {exc}") from exc
    if done.returncode != 0:
        raise CollectError(f"run {command!r}: exit status {done.returncode}")
    try:
        return done.stdout.decode()
    except UnicodeDecodeError as exc:
        raise CollectError(f"run {command!r}: output is not UTF-8: {exc}") from exc


def _write(output: Path, text: str) -> None:
    try:
        data = text.encode()
        # The suffix keeps the node exporter, which reads *.prom, away from a partial file.
        descriptor, temporary = tempfile.mkstemp(
            dir=output.parent, prefix=f".{output.name}.", suffix=".tmp"
        )
        renamed = False
        try:
            with os.fdopen(descriptor, "wb") as handle:
                os.fchmod(handle.fileno(), 0o644)
                handle.write(data)
            os.replace(temporary, output)
            renamed = True
        finally:
            if not renamed:
                os.unlink(temporary)
    except (OSError, UnicodeEncodeError) as exc:
        raise CollectError(f"write {output}: {exc}") from exc


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise CollectError(f"parse arguments: {message}")


def _collect(argv: list[str] | None, timeout: float) -> None:
    parser = _Parser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, metavar="FILE")
    parser.add_argument("--admin", required=True, metavar="PATH")
    parser.add_argument("--backups", type=Path, required=True, metavar="DIR")
    parser.add_argument("--perccli", metavar="PATH")
    arguments = parser.parse_args(argv)
    output: Path = arguments.output
    admin: str = arguments.admin
    backups: Path = arguments.backups
    perccli: str | None = arguments.perccli

    status = parse_status(_run([admin, "status"], timeout))
    backup = last_backup(backups)
    raid = None
    if perccli is not None:
        raid = parse_raid(_run([perccli, "/c0", "show", "all", "J"], timeout))
    _write(output, render(status, backup, raid, int(time.time())))


def main(argv: list[str] | None = None, *, timeout: float = COMMAND_TIMEOUT) -> int:
    try:
        _collect(argv, timeout)
    except CollectError as exc:
        message = str(exc).replace("\n", " ")
        print(f"infralab-monitoring-collect: {message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
