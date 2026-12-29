#!/usr/bin/env python3
"""Install and verify a first managed profile on an idle OpenClash device."""

import fcntl
import http.client
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

from stage_managed import PACKAGE, prepare

ROOT = Path("/etc/openclash")
POOL = ROOT / "gpt-pool"
CANONICAL = ROOT / "config/GPT-Merged.yaml"
RUNTIME = ROOT / CANONICAL.name
HOOK = ROOT / "custom/openclash_custom_overwrite.sh"
UCI_CONFIG = Path("/etc/config/openclash")
CRONTAB = Path("/etc/crontabs/root")
INIT = Path("/etc/init.d")
OPENCLASH = INIT / "openclash"
JOBS = ("gpt-profile-builder", "gpt-google-refill", "gpt-media-refill")


def call(*args, input=None, timeout=40):
    return subprocess.run(args, input=input, capture_output=True, check=True, timeout=timeout).stdout


def service(name, action):
    call(str(INIT / name), action)


def instances(name):
    result = call("ubus", "call", "service", "list", json.dumps({"name": name}))
    return json.loads(result).get(name, {}).get("instances", {}).values()


def openclash_ready(port, secret):
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        try:
            connection.request("GET", "/providers/proxies", headers={"Authorization": "Bearer " + secret})
            reply = connection.getresponse()
            if reply.status == 200:
                providers = json.load(reply)["providers"]
                if {"Priority", "Merged", "GPT-Hot", "Video-Hot", "Google-Hot"} <= providers.keys():
                    return
        except (OSError, http.client.HTTPException):
            pass
        finally:
            connection.close()
        time.sleep(2)
    raise RuntimeError("Mihomo did not expose all five managed providers. See /tmp/openclash.log.")


def install(staging):
    files = [(staging / "config" / CANONICAL.name, CANONICAL)]
    files.extend((path, ROOT / "proxy_provider" / path.name) for path in (staging / "proxy_provider").iterdir())
    files.extend((staging / "init.d" / name, INIT / name) for name in JOBS)
    reserved = [POOL, RUNTIME] + [dest for _, dest in files]
    if any(path.exists() or path.is_symlink() for path in reserved):
        raise RuntimeError("Managed paths already exist. Follow the migration instructions.")
    if call("uci", "-q", "changes", "openclash").strip() or any(
        item.get("running") for item in instances("openclash")
    ):
        raise RuntimeError("Finish pending OpenClash edits and stop the existing instance first.")
    hook_content = HOOK.read_bytes()
    exits = list(re.finditer(rb"(?m)^[ \t]*exit[ \t]+0[ \t]*$", hook_content))
    if not exits or hook_content[exits[-1].end():].strip():
        raise RuntimeError("Could not find the final exit in the OpenClash custom overwrite script.")
    hook_offset = exits[-1].start()
    layout = (staging / "layout-hook.sh").read_bytes().rstrip() + b"\n"
    old_uci = UCI_CONFIG.read_bytes()
    cron_before = CRONTAB.read_bytes() if CRONTAB.exists() else b""
    enabled_before = subprocess.run([OPENCLASH, "enabled"], capture_output=True).returncode == 0
    cron_running = any(item.get("running") for item in instances("cron"))
    cron_enabled = subprocess.run([INIT / "cron", "enabled"], capture_output=True).returncode == 0
    created = []
    services = []
    openclash_started = False
    hook_changed = False
    try:
        (staging / "gpt-pool").rename(POOL)
        created.append(POOL)
        for source, target in files:
            target.parent.mkdir(exist_ok=True)
            shutil.copy2(source, target)
            created.append(target)
        HOOK.write_bytes(hook_content[:hook_offset] + layout + hook_content[hook_offset:])
        hook_changed = True
        config = POOL / "profile-builder/config.yaml"
        adapter = config.with_name("live_config.rb")
        controller = (
            "cfg=YAML.safe_load_file(ARGV[0]).fetch('mihomo'); "
            "secret=cfg.fetch('secret'); "
            "abort unless secret.is_a?(String) && !secret.empty? && !secret.match?(/[\\r\\n\\x00]/); "
            "puts cfg.fetch('external-controller').split(':').last, secret"
        )
        controller_port, secret = call("ruby", "-ryaml", "-e", controller, config).decode().splitlines()
        port = int(controller_port)
        call("ruby", "-r", str(adapter), "-e",
             "LiveConfig.new(ARGV.fetch(0)).reconcile_subscriptions", config)
        options = {
            "config_path": str(CANONICAL),
            "enable": "1",
            "dashboard_password": secret,
            "cn_port": str(port),
            "auto_update": "1",
            "config_auto_update_mode": "1",
            "router_self_proxy": "0",
        }
        batch = "".join(f"set openclash.config.{key}={shlex.quote(value)}\n" for key, value in options.items())
        call("uci", "-q", "batch", input=batch.encode())
        call("uci", "commit", "openclash")
        openclash_started = True
        service("openclash", "start")
        openclash_ready(port, secret)
        RUNTIME.chmod(0o600)
        call("/usr/bin/python3", "-B", str(POOL / "schedule.py"))
        if not cron_running:
            service("cron", "start")
        if not any(item.get("running") for item in instances("cron")):
            raise RuntimeError("Cron failed to start.")
        if not cron_enabled:
            service("cron", "enable")
        for name in JOBS:
            services.append(name)
            service(name, "enable")
            service(name, "start")
            if not any(item.get("running") for item in instances(name)):
                raise RuntimeError(f"Service failed to start: {name}.")
        service("openclash", "enable")
        UCI_CONFIG.chmod(0o600)
    except Exception:
        for name in reversed(services):
            service(name, "stop")
            service(name, "disable")
        if openclash_started:
            service("openclash", "stop")
            if not enabled_before:
                service("openclash", "disable")
            RUNTIME.unlink(missing_ok=True)
        if hook_changed:
            HOOK.write_bytes(hook_content)
        UCI_CONFIG.write_bytes(old_uci)
        if call("uci", "-q", "changes", "openclash").strip():
            call("uci", "-q", "revert", "openclash")
        if CRONTAB.exists() and CRONTAB.read_bytes() != cron_before:
            call("crontab", "-", input=cron_before)
        if not cron_running and any(item.get("running") for item in instances("cron")):
            service("cron", "stop")
        if not cron_enabled:
            service("cron", "disable")
        for path in reversed(created):
            if path == POOL:
                shutil.rmtree(path)
            else:
                path.unlink(missing_ok=True)
        raise


def main():
    os.umask(0o077)
    if os.geteuid() != 0 or not Path("/etc/openwrt_release").is_file():
        sys.exit("Run as root on OpenWrt.")
    config = Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else PACKAGE / "config.example.yaml"
    if len(sys.argv) > 2 or not config.is_file():
        sys.exit("Usage: install_managed.py [existing config.yaml]")
    with Path("/var/lock/openclash-manager-install.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if POOL.exists():
            sys.exit("Managed pool already exists. Follow the migration instructions.")
        (ROOT / "inputs").mkdir(mode=0o700, exist_ok=True)
        # Keep staging on the destination filesystem for the managed-directory rename.
        with tempfile.TemporaryDirectory(prefix=".manager-install-", dir=ROOT) as temporary:
            staging = Path(temporary)
            prepare(staging, config, ROOT)
            install(staging)
    print("Installed OpenClash managed profile. Configuration: " + str(POOL / "profile-builder/config.yaml"))


if __name__ == "__main__":
    try:
        main()
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        # Never include child output or arguments, which may contain subscription details.
        sys.exit(f"Installation failed while running {Path(error.cmd[0]).name}: {type(error).__name__}")
    except (RuntimeError, OSError) as error:
        sys.exit(f"Installation failed: {error}")
