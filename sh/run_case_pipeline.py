#!/usr/bin/env python3
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd: list[str]) -> None:
    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        sys.exit(res.returncode)


def main() -> None:
    ap = argparse.ArgumentParser(description="Execute TFML validation, ingest, and bundle build.")
    ap.add_argument("--repo-root", default=".")
    ap.add_argument("--case-id", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--pcap", required=True)
    ap.add_argument("--src-ip", required=True)
    ap.add_argument("--start-utc", required=True)
    ap.add_argument("--end-utc", required=True)
    ap.add_argument("--legal-ref", required=True)
    ap.add_argument("--collector-id", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--repo-id", default="diagnostic")
    ap.add_argument("--events", default="/var/log/diagnostic/forensics/events.jsonl")
    ap.add_argument("--provider-return", default=None)
    ap.add_argument("--mmdb", default=None)
    args = ap.parse_args()

    sh_dir = Path(args.repo_root) / "sh"
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Step 1: Validate TFML manifest
    run([sys.executable, str(sh_dir / "validate_manifest.py"), "--manifest", args.manifest])

    # Step 2: Ingest into hash-chained audit log
    ingest_cmd = [
        sys.executable,
        str(sh_dir / "tfml_ingest.py"),
        "--manifest",
        args.manifest,
        "--pcap",
        args.pcap,
        "--repo-id",
        args.repo_id,
    ]
    if args.mmdb:
        ingest_cmd.extend(["--mmdb", args.mmdb])
    run(ingest_cmd)

    # Step 3: Build prosecution bundle + cross-reference summary
    bundle_cmd = [
        sys.executable,
        str(sh_dir / "build_prosecution_bundle.py"),
        "--case-id",
        args.case_id,
        "--src-ip",
        args.src_ip,
        "--start-utc",
        args.start_utc,
        "--end-utc",
        args.end_utc,
        "--events",
        args.events,
        "--pcap-file",
        args.pcap,
        "--legal-ref",
        args.legal_ref,
        "--collector-id",
        args.collector_id,
        "--out-dir",
        str(out_dir),
    ]
    if args.provider_return:
        bundle_cmd.extend(["--provider-return", args.provider_return])
    run(bundle_cmd)

    # Step 4: Emit SHA-256 exhibit manifest
    checksums = {}
    for p in sorted(out_dir.iterdir()):
        if p.is_file() and p.name != "SHA256SUMS.json":
            checksums[p.name] = sha256_file(p)
    (out_dir / "SHA256SUMS.json").write_text(json.dumps(checksums, indent=2) + "\n", encoding="utf-8")
    print(f"Bundle complete: {out_dir / 'SHA256SUMS.json'}")


if __name__ == "__main__":
    main()
