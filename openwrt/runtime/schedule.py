#!/usr/bin/env python3
"""Install just the two managed OpenClash tasks in the OpenWrt root crontab."""

import argparse
import os
from pathlib import Path
import subprocess

from runtime_settings import read_detection


POOL = Path("/etc/openclash/gpt-pool")
CRONTAB = Path("/etc/crontabs/root")
PYTHON = b"/bin/nice -n 10 /usr/bin/python3 -B "
PROBE = PYTHON + os.fsencode(POOL / "probe.py") + b" >/dev/null 2>&1"
SAMPLE = PYTHON + os.fsencode(POOL / "services.py") + b" sample >/dev/null 2>&1"


def entries(minute):
    return f"{minute} * * * * ".encode() + PROBE + b"\n* * * * * " + SAMPLE + b"\n"


def merge(current, managed):
    def is_managed(row):
        fields = row.strip().split(maxsplit=5)
        return len(fields) == 6 and not row.lstrip().startswith(b"#") and fields[5] in (PROBE, SAMPLE)

    kept = b"".join(row for row in current.splitlines(keepends=True) if not is_managed(row))
    if kept and not kept.endswith(b"\n"):
        kept += b"\n"
    return kept + managed


def read_root_crontab():
    try:
        return CRONTAB.read_bytes()
    except FileNotFoundError:
        return b""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--print", action="store_true", help="show the two entries without installing them")
    args = parser.parse_args()
    managed = entries(read_detection()["hourly_minute"])
    if args.print:
        print(managed.decode(), end="")
        return
    if os.geteuid() != 0:
        parser.error("run as root to install the OpenWrt root schedule")
    if Path(__file__).resolve().parent != POOL:
        parser.error("install the manager in /etc/openclash/gpt-pool first")
    if not all((POOL / script).is_file() for script in ("probe.py", "services.py")):
        parser.error("the managed probe and service programs must be installed first")

    current = read_root_crontab()
    desired = merge(current, managed)
    if desired == current:
        print("The managed schedule is already current.")
        return
    if read_root_crontab() != current:
        parser.error("root crontab changed; rerun the command")
    subprocess.run(["crontab", "-"], input=desired, check=True)
    if read_root_crontab() != desired:
        parser.exit(1, "The resulting root crontab differs from the planned schedule. Check it before retrying.\n")
    print("Installed the hourly probe and one-minute sampling jobs.")


if __name__ == "__main__":
    main()
