from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
import urllib.request
from pathlib import Path


def build_purge_job(
    repo: str,
    branch: str,
    target_path: str,
    archive_dir: str | None,
    execute: bool,
) -> dict:
    payload = {
        "worker": "handyman",
        "action": "isolate_and_purge",
        "repo": repo,
        "branch": branch,
        "target_path": target_path,
        "archive_dir": archive_dir,
        "execute": execute,
        "requested_at": int(time.time()),
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    payload["job_id"] = digest[:16]
    return payload


def dispatch_to_handyman(endpoint_url: str, token_env: str, job: dict, dry_run: bool) -> None:
    if dry_run:
        print("[DRY-RUN] Would dispatch Handyman job:")
        print(json.dumps(job, indent=2))
        return

    token = os.environ.get(token_env, "").strip()
    if not token:
        raise RuntimeError(f"Missing required auth token in env var: {token_env}")

    body = json.dumps(job).encode("utf-8")
    req = urllib.request.Request(
        url=endpoint_url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "X-Target-Agent": "handyman",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        print(f"[DISPATCHED] job_id={job['job_id']} status={resp.status}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Direct a purge job request to Handyman.")
    parser.add_argument("--endpoint", required=True, help="Handyman runner/webhook URL")
    parser.add_argument("--token-env", default="HANDYMAN_TOKEN", help="Env var holding auth token")
    parser.add_argument("--repo", default="PMR-Pubclications/diagnostic")
    parser.add_argument("--branch", default="main")
    parser.add_argument("--path", default="handyman/quarantine")
    parser.add_argument("--archive-dir", default=None)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--apply", action="store_true", help="Actually send request (default is dry-run)")
    args = parser.parse_args()

    job = build_purge_job(
        repo=args.repo,
        branch=args.branch,
        target_path=args.path,
        archive_dir=args.archive_dir,
        execute=args.execute,
    )
    dispatch_to_handyman(
        endpoint_url=args.endpoint,
        token_env=args.token_env,
        job=job,
        dry_run=not args.apply,
    )


if __name__ == "__main__":
    main()
