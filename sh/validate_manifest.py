#!/usr/bin/env python3
import argparse
import ipaddress
import json
import re
import sys
from pathlib import Path

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
REQUIRED_KEYS = ("ts_utc", "iface", "src_ip", "dst_ip", "protocol", "event_type", "frame_sha256")


def validate_record(rec: dict, line_no: int) -> list[str]:
    errors = []
    for k in REQUIRED_KEYS:
        if not rec.get(k):
            errors.append(f"line {line_no}: missing {k}")
    for ip_key in ("src_ip", "dst_ip"):
        val = rec.get(ip_key, "")
        try:
            ipaddress.ip_address(val)
        except ValueError:
            errors.append(f"line {line_no}: invalid {ip_key}={val!r}")
    digest = rec.get("frame_sha256", "")
    if not SHA256_RE.match(digest):
        errors.append(f"line {line_no}: invalid frame_sha256")
    for port_key in ("src_port", "dst_port"):
        p = rec.get(port_key)
        if p is not None and (not isinstance(p, int) or not (0 <= p <= 65535)):
            errors.append(f"line {line_no}: invalid {port_key}={p!r}")
    rep = rec.get("repeat_count", 1)
    if not isinstance(rep, int) or rep < 1:
        errors.append(f"line {line_no}: invalid repeat_count={rep!r}")
    return errors


def main() -> None:
    ap = argparse.ArgumentParser(description="Validate TFML JSONL frame manifest.")
    ap.add_argument("--manifest", required=True)
    args = ap.parse_args()

    path = Path(args.manifest)
    all_errors = []
    count = 0

    with path.open("r", encoding="utf-8") as fh:
        for idx, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line:
                continue
            count += 1
            try:
                rec = json.loads(line)
            except json.JSONDecodeError as exc:
                all_errors.append(f"line {idx}: json decode error: {exc}")
                continue
            if not isinstance(rec, dict):
                all_errors.append(f"line {idx}: record must be JSON object")
                continue
            all_errors.extend(validate_record(rec, idx))

    if all_errors:
        for err in all_errors:
            print(err, file=sys.stderr)
        sys.exit(1)

    print(f"OK: {count} records validated.")


if __name__ == "__main__":
    main()
