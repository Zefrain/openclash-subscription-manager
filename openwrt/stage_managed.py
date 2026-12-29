#!/usr/bin/env python3
"""Prepare and validate a cold-start OpenClash manager in a new directory."""

import argparse
import base64
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile

PACKAGE = Path(__file__).resolve().parent


def execute(*args, timeout=120):
    return subprocess.run(args, capture_output=True, text=True, check=True, timeout=timeout).stdout


def prepare(staging, config, assets):
    pool = staging / "gpt-pool"
    project = pool / "profile-builder"
    providers = staging / "proxy_provider"
    for directory in (project, providers, staging / "config", pool / "sources", staging / "init.d"):
        directory.mkdir(parents=True, mode=0o700)
    for path in (PACKAGE / "runtime").iterdir():
        if path.suffix in (".py", ".rb"):
            shutil.copyfile(path, pool / path.name)
    for name in ("build.rb", "live_config.rb", "watch_live.py"):
        shutil.copyfile(PACKAGE.parent / name, project / name)
    for name in ("gpt-profile-builder", "gpt-google-refill", "gpt-media-refill"):
        service = staging / "init.d" / name
        shutil.copyfile(PACKAGE / (name + ".init"), service)
        service.chmod(0o755)

    core = assets / "clash"
    if not core.is_file() or not os.access(core, os.X_OK) or not (assets / "GeoIP.dat").is_file():
        raise RuntimeError("the OpenClash core and GeoIP.dat are required")
    linked = []
    for name in ("clash", "GeoIP.dat", "GeoSite.dat", "Country.mmdb", "geoip.metadb"):
        if (assets / name).is_file():
            path = staging / name
            path.symlink_to(assets / name)
            linked.append(path)

    private = project / "config.yaml"
    setup = r"""
      src,dest,secret = ARGV
      cfg=YAML.safe_load_file(src,aliases:false)
      cfg.fetch('sources').each do |source|
        source['directory']=File.expand_path(source['directory'],File.dirname(src)) if source['directory']
      end
      global=(cfg['mihomo']||={})
      global['external-controller']||='127.0.0.1:9090'
      global['secret']||=secret
      global['geo-auto-update']=false
      File.write(dest,YAML.dump(cfg))
    """
    # Supply the generated controller credential through stdin, not arguments.
    subprocess.run(
        ["ruby", "-ryaml", "-e", "ARGV << STDIN.read;" + setup, str(config), str(private)],
        input=secrets.token_hex(32), text=True, check=True, capture_output=True, timeout=20,
    )
    private.chmod(0o600)
    execute("ruby", "-E", "UTF-8", str(pool / "seed.rb"), str(private), timeout=360)
    rows = execute("ruby", "-E", "UTF-8", str(pool / "policy.rb"), "catalog", str(providers))
    catalog = {}
    for line in rows.splitlines():
        good, failed, recent, encoded = line.split("\t")
        catalog[base64.b64decode(encoded).decode()] = [int(good), int(failed), recent]
    (pool / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False))
    pools = {"OpenAI": "GPT-Hot", "YouTube": "Video-Hot", "Google": "Google-Hot"}
    hot = {service: {"chosen": [], "stats": {}} for service in pools}
    (pool / "hot.json").write_text(json.dumps(hot))
    for name in pools.values():
        (providers / (name + ".yaml")).write_text("proxies: []\n")

    env = {**os.environ, "SAFE_PATHS": os.pathsep.join(map(str, (staging, assets)))}
    for profile in (staging / "config/GPT-Merged.yaml", staging / "GPT-Merged.yaml"):
        result = subprocess.run([str(core), "-t", "-d", str(staging), "-f", str(profile)],
                                capture_output=True, env=env, timeout=65)
        if result.returncode:
            raise RuntimeError("Mihomo rejected " + profile.name)
    minute = execute("ruby", "-r", str(project / "live_config.rb"), "-e",
                     "puts LiveConfig.new(ARGV[0]).detection.fetch('hourly_minute')", str(private)).strip()
    (staging / "crontab.managed").write_text(
        f"{minute} * * * * /bin/nice -n 10 /usr/bin/python3 -B /etc/openclash/gpt-pool/probe.py >/dev/null 2>&1\n"
        "* * * * * /bin/nice -n 10 /usr/bin/python3 -B /etc/openclash/gpt-pool/services.py sample >/dev/null 2>&1\n"
    )
    shutil.copyfile(PACKAGE / "layout-hook.sh", staging / "layout-hook.sh")
    # Installed OpenClash retains ownership of its existing core and datasets.
    for path in linked:
        path.unlink()
    print(f"validated canonical and runtime YAML with {len(catalog)} seed nodes", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--assets", type=Path, default=Path("/etc/openclash"))
    args = parser.parse_args()
    config, output, assets = args.config.resolve(), args.output.resolve(), args.assets.resolve()
    if output.exists() or output == assets or assets in output.parents:
        parser.error("output must be a new directory outside the running OpenClash installation")
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix=".managed-stage-", dir=output.parent) as directory:
        staging = Path(directory) / "bundle"
        staging.mkdir()
        try:
            prepare(staging, config, assets)
            staging.rename(output)
        except subprocess.CalledProcessError as error:
            # The child can print private source URLs or node data on failure.
            parser.exit(1, f"staging failed in {Path(error.cmd[0]).name}, exit {error.returncode}\n")
    print("validated bundle: " + str(output))


if __name__ == "__main__":
    main()
