#!/usr/bin/env python3
"""Publish declarative groups and watch sources through the existing node manager."""

import fcntl
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.parse

PROJECT = Path(__file__).resolve().parent
POOL = PROJECT.parent
ROOT = POOL.parent
CONFIG = PROJECT / "config.yaml"
ACTIVE = ROOT / "config/GPT-Merged.yaml"
RUNTIME = ROOT / "GPT-Merged.yaml"


def command(*args, timeout=100, **options):
    return subprocess.run(args, timeout=timeout, check=True, **options)


def ruby(code, *args):
    return command(
        "ruby", "-E", "UTF-8", "-e", code, *map(str, args),
        capture_output=True, text=True,
    ).stdout


def active():
    return command(
        "uci", "-q", "get", "openclash.config.config_path", capture_output=True, text=True,
    ).stdout.strip() == str(ACTIVE)


def source_paths():
    plan = ruby(
        """require_relative 'live_config'
        cfg = LiveConfig.new(ARGV[0])
        puts cfg.scan_seconds
        cfg.directory_paths.each { |path| puts path }
        cfg.url_sources.each_key { |name| puts File.join(ARGV[1], name + '.yaml') }""",
        CONFIG, ACTIVE.parent,
    ).splitlines()
    return int(plan[0]), [Path(path) for path in plan[1:]]


def stat(path):
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    return info.st_ino, info.st_size, info.st_mtime_ns


def runtime_env():
    for path in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            argv = path.read_bytes().strip(b"\0").split(b"\0")
            if os.fsencode(RUNTIME) not in argv or not argv[0].endswith(b"/clash"):
                continue
            entries = (path.parent / "environ").read_bytes().split(b"\0")
        except OSError:
            continue
        env = os.environ.copy()
        for value in entries:
            if value.startswith(b"SAFE_PATHS="):
                env["SAFE_PATHS"] = os.fsdecode(value.split(b"=", 1)[1])
        return env
    raise RuntimeError("active Mihomo process missing")


def rule_signature(api):
    return [(row["type"], row["payload"], row["proxy"], row.get("size"),
             (row.get("extra") or {}).get("disabled", False)) for row in api("/rules")["rules"]]


def publish(*, parity=False, force=False):
    import services

    if not active():
        raise RuntimeError("active profile changed")
    with (POOL / "policy.lock").open("a") as policy, (POOL / "writer.lock").open("a") as writer:
        fcntl.flock(policy, fcntl.LOCK_EX)
        fcntl.flock(writer, fcntl.LOCK_EX)
        if (POOL / "refresh-needed").exists():
            raise RuntimeError("node provider refresh pending")
        source = RUNTIME.read_bytes()
        config_before = CONFIG.read_bytes()
        with tempfile.TemporaryDirectory(prefix="live-layout-", dir=PROJECT) as tmp:
            candidate = Path(tmp) / RUNTIME.name
            candidate.write_bytes(source)
            command("ruby", "-E", "UTF-8", str(POOL / "policy.rb"), "layout", str(candidate),
                    stdout=subprocess.DEVNULL)
            comparison = ruby(
                """require 'yaml'
                a,b=ARGV.map{|path|YAML.safe_load_file(path,aliases:true)}
                fields=%w[rules proxy-groups]
                abort unless a.reject{|k,_|fields.include?(k)}==b.reject{|k,_|fields.include?(k)}
                puts(a==b ? 'identical' : 'different')
                puts(a['rules']==b['rules'] ? 'same_rules' : 'different_rules')""",
                RUNTIME, candidate,
            ).splitlines()
            if parity and comparison != ["identical", "same_rules"]:
                raise RuntimeError("migration would change the existing rules or group settings")
            if comparison[0] == "identical" and not force:
                return
            command(str(ROOT / "clash"), "-t", "-d", str(ROOT), "-f", str(candidate),
                    capture_output=True, env=runtime_env(), timeout=65)
            if CONFIG.read_bytes() != config_before or RUNTIME.read_bytes() != source:
                raise RuntimeError("configuration changed during validation")

            api = services.controller()
            before = api("/proxies")["proxies"]
            selectors = {name: item["now"] for name, item in before.items() if item.get("type") == "Selector"}
            early_rules = rule_signature(api)
            # Validate explicit selections for changed groups before any reload.
            affected = ruby(
                """require 'yaml'
                a,b=ARGV.map{|path|YAML.safe_load_file(path,aliases:true)['proxy-groups'].to_h{|g|[g['name'],g]}}
                b.each{|name,g| if a[name]!=g && g['type']=='select'; puts name; puts Array(g['proxies']).join("\t"); end}""",
                RUNTIME, candidate,
            ).splitlines()
            for name, line in zip(affected[::2], affected[1::2]):
                if name in selectors and selectors[name] not in line.split("\t"):
                    raise RuntimeError("an existing manual selection would disappear")
            early_conn = {r["id"] for r in api("/connections").get("connections") or []}

            def reload(content):
                services.write(RUNTIME, content)
                api("/configs?force=false", "PUT", {"path": str(RUNTIME)})
                for name, selected in selectors.items():
                    path = "/proxies/" + urllib.parse.quote(name, safe="")
                    state = api(path)
                    if state["now"] != selected:
                        if selected not in state["all"]:
                            raise RuntimeError("previous selection missing after load")
                        api(path, "PUT", {"name": selected})
                        if api(path)["now"] != selected:
                            raise RuntimeError("selection did not restore")

            try:
                reload(candidate.read_bytes())
                if comparison[1] == "same_rules" and rule_signature(api) != early_rules:
                    raise RuntimeError("live rule signature changed")
                connections = {r["id"] for r in api("/connections").get("connections") or []}
                print("live rules", len(rule_signature(api)), "connections observed before/after",
                      len(early_conn), len(early_conn & connections), flush=True)
            except Exception:
                reload(source)
                print("previous runtime layout restored", file=sys.stderr, flush=True)
                raise


def watch():
    last_sources = None
    last_config = None
    configured = None
    previous_publish = 0
    seconds = 5
    while True:
        try:
            if active():
                configuration = stat(CONFIG)
                if configuration != last_config:
                    if configuration != configured:
                        ruby("require_relative 'live_config'; LiveConfig.new(ARGV[0]).reconcile_subscriptions", CONFIG)
                        configured = configuration
                    if time.monotonic() - previous_publish >= 25:
                        previous_publish = time.monotonic()
                        try:
                            publish()
                            last_config = configuration
                        except RuntimeError as error:
                            if str(error) != "node provider refresh pending":
                                raise
                seconds, files = source_paths()
                inputs = (configuration, tuple((str(path), stat(path)) for path in files))
                if inputs != last_sources or ((POOL / "refresh-needed").exists() and time.monotonic() - previous_publish >= 25):
                    result = command("/bin/nice", "-n", "10", "ruby", "-E", "UTF-8",
                                     str(POOL / "profile.rb"), "sync",
                                     timeout=250, capture_output=True, text=True)
                    for line in result.stdout.splitlines():
                        if line.startswith(("total=", "changed=", "catalog ")):
                            command("logger", "-t", "gpt-profile-builder", line, timeout=10)
                    # A concurrent download can arrive while the old batch is merging.
                    # Track the pre-merge snapshot so the next scan sees that change.
                    last_sources = inputs
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            print("live generation pending:", str(error) if type(error) is RuntimeError else type(error).__name__,
                  file=sys.stderr, flush=True)
        time.sleep(max(seconds, 5))


if __name__ == "__main__":
    os.umask(0o077)
    os.chdir(PROJECT)
    sys.path.insert(0, str(POOL))
    if sys.argv[1:] == ["--verify-and-apply"]:
        publish(parity=True, force=True)
    elif sys.argv[1:] == ["--watch"]:
        watch()
    else:
        sys.exit("usage: watch_live.py --watch | --verify-and-apply")
