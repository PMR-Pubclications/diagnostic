import hashlib
import json
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class BotSpec:
    name: str
    golden_image: str          # Must include @sha256:<digest>
    expected_sha256: str
    network_name: str
    env_file: Path
    quarantine_dir: Path
    dry_run: bool = True


def _run(cmd: list[str], dry_run: bool, check: bool = True) -> subprocess.CompletedProcess[str]:
    if dry_run:
        print(f"[DRY-RUN] {' '.join(cmd)}")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
    return subprocess.run(cmd, capture_output=True, text=True, check=check)


def verify_golden_image(spec: BotSpec) -> None:
    """Ensure the replacement image matches its pinned digest before cloning."""
    digest = spec.expected_sha256.lower().removeprefix("sha256:")
    if not spec.golden_image.endswith(f"@sha256:{digest}"):
        raise ValueError(f"Golden image digest mismatch for {spec.name}")


def inspect_agent(spec: BotSpec) -> tuple[bool, str]:
    """Return (is_healthy, reason)."""
    res = _run(
        [
            "docker",
            "inspect",
            "-f",
            "{{.State.Running}} {{.State.Health.Status}} {{.Config.Image}}",
            spec.name,
        ],
        dry_run=False,
        check=False,
    )
    if spec.dry_run and res.returncode != 0:
        return True, "dry-run-ok"
    if res.returncode != 0:
        return False, f"inspect_failed:{res.stderr.strip()}"

    parts = res.stdout.strip().split()
    running = parts[0] if len(parts) > 0 else "false"
    health = parts[1] if len(parts) > 1 else "none"
    image = parts[2] if len(parts) > 2 else ""

    if running != "true":
        return False, "not_running"
    if health == "unhealthy":
        return False, "healthcheck_failed"
    if image != spec.golden_image:
        return False, f"image_drift:{image}"
    return True, "healthy"


def quarantine_agent(spec: BotSpec, reason: str) -> Path:
    """Isolate the suspect agent and write an immutable quarantine receipt."""
    ts = int(time.time())
    q_name = f"{spec.name}_q_{ts}"
    q_bundle = spec.quarantine_dir / q_name
    q_bundle.mkdir(parents=True, exist_ok=True)

    # 1. Cut network first so a misbehaving or compromised agent cannot exfiltrate.
    _run(["docker", "network", "disconnect", "-f", spec.network_name, spec.name], spec.dry_run, check=False)
    # 2. Freeze execution and rename out of active scheduling.
    _run(["docker", "pause", spec.name], spec.dry_run, check=False)
    _run(["docker", "rename", spec.name, q_name], spec.dry_run, check=False)

    # 3. Export inert logs/metadata for offline inspection (never re-ingested into builds).
    logs = _run(["docker", "logs", q_name], spec.dry_run, check=False).stdout
    log_path = q_bundle / "container.log"
    log_path.write_text(logs, encoding="utf-8")

    receipt: dict[str, Any] = {
        "agent": spec.name,
        "quarantined_as": q_name,
        "timestamp": ts,
        "reason": reason,
        "golden_image": spec.golden_image,
        "log_sha256": hashlib.sha256(logs.encode("utf-8")).hexdigest(),
    }
    receipt_path = q_bundle / "receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    return q_bundle


def clone_fresh_agent(spec: BotSpec) -> None:
    """Spawn a clean replacement from the immutable golden image."""
    verify_golden_image(spec)
    cmd = [
        "docker",
        "run",
        "-d",
        "--name",
        spec.name,
        "--read-only",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=64m",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges:true",
        "--pids-limit",
        "128",
        "--memory",
        "512m",
        "--network",
        spec.network_name,
        "--env-file",
        str(spec.env_file),
        spec.golden_image,
    ]
    _run(cmd, spec.dry_run, check=True)


def handyman_sweep(specs: list[BotSpec]) -> None:
    """Single end-of-cycle sweep: check, quarantine if tainted, clone from baseline."""
    for spec in specs:
        ok, reason = inspect_agent(spec)
        if ok:
            continue
        bundle = quarantine_agent(spec, reason)
        clone_fresh_agent(spec)
        print(f"[HANDYMAN] Quarantined {spec.name} ({reason}) -> {bundle}; cloned fresh instance.")


if __name__ == "__main__":
    sample_specs = [
        BotSpec(
            name="research-bot-01",
            golden_image="ghcr.io/example/research-bot@sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
            expected_sha256="0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
            network_name="net_research_01",
            env_file=Path("/etc/bots/research-bot-01.env"),
            quarantine_dir=Path("/var/quarantine/bots"),
            dry_run=True,
        )
    ]
    handyman_sweep(sample_specs)
