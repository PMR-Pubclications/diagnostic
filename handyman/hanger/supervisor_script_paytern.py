import hashlib
import json
import subprocess
import time
from pathlib import Path

GOLDEN_IMAGE = "ghcr.io/example/research-bot@sha256:REPLACE_WITH_REAL_DIGEST"
MANIFEST_PATH = Path("/etc/bot-supervisor/golden-manifest.json")


def verify_manifest(manifest_path: Path) -> dict:
    """Load and verify a local integrity manifest for the golden image."""
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_digest = data["sha256"]
    if not GOLDEN_IMAGE.endswith(expected_digest):
        raise RuntimeError("Golden image digest does not match verified manifest.")
    return data


def launch_isolated_bot(name: str, env_file: Path) -> None:
    """Start a fresh, read-only, isolated bot from the golden baseline."""
    cmd = [
        "docker", "run", "-d",
        "--name", name,
        "--read-only",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges:true",
        "--pids-limit", "128",
        "--memory", "512m",
        "--network", f"net_{name}",          # dedicated per-bot network
        "--env-file", str(env_file),        # narrow, per-bot secrets only
        GOLDEN_IMAGE,
    ]
    subprocess.run(cmd, check=True)


def quarantine_and_replace(name: str, env_file: Path) -> None:
    """Stop/isolate a failed bot without reusing its filesystem, then respawn."""
    quarantine_name = f"{name}_quarantine_{int(time.time())}"
    subprocess.run(["docker", "rename", name, quarantine_name], check=False)
    subprocess.run(["docker", "network", "disconnect", f"net_{name}", quarantine_name], check=False)
    subprocess.run(["docker", "pause", quarantine_name], check=False)
    # Optional: export logs/metadata to an inert audit folder, then rm -f if not needed.
    launch_isolated_bot(name, env_file)


def supervise(bot_name: str, env_file: Path, poll_seconds: int = 10) -> None:
    verify_manifest(MANIFEST_PATH)
    while True:
        inspected = subprocess.run(
            ["docker", "inspect", "-f", "{{.State.Running}} {{.State.Health.Status}}", bot_name],
            capture_output=True,
            text=True,
        )
        state = inspected.stdout.strip()
        if inspected.returncode != 0 or not state.startswith("true"):
            quarantine_and_replace(bot_name, env_file)
        time.sleep(poll_seconds)
