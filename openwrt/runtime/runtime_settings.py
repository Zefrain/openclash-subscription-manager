"""Read the detection options from the same private YAML as the live manager."""

from pathlib import Path
import subprocess


def read_detection():
    project = Path(__file__).resolve().parent / "profile-builder"
    names = (
        "batch_size", "workers", "hours_before_retirement",
        "definite_failures", "hot_pool_size", "hourly_minute",
        "video_stall_mbps", "video_switch_cooldown_seconds",
    )
    ruby = (
        "require ARGV.shift; "
        "values=LiveConfig.new(ARGV.shift).detection; "
        "ARGV.each { |key| puts values.fetch(key) }"
    )
    result = subprocess.run(
        ["ruby", "-e", ruby, str(project / "live_config.rb"), str(project / "config.yaml"), *names],
        capture_output=True, check=True, text=True, timeout=10,
    )
    return dict(zip(names, map(int, result.stdout.splitlines()), strict=True))
