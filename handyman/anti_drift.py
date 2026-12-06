"""Anti-drift check and safe reconciliation snippet for Handyman."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from handyman_defense import HandymanDefenseGuard


@dataclass(frozen=True)
class DriftBaselineItem:
    """Expected baseline state for a file inside a target repository."""

    relative_path: str
    expected_sha256: str | None = None
    required_substrings: tuple[str, ...] = ()
    repair_template: str | None = None


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().lower()


def detect_and_reconcile_drift(
    guard: HandymanDefenseGuard,
    repo_root: Path,
    baselines: tuple[DriftBaselineItem, ...],
    *,
    apply_fixes: bool = False,
) -> dict[str, Any]:
    """Detects drift against baseline hashes/markers and optionally restores template-backed files."""
    guard.verify_protected_integrity()
    safe_root = guard.resolve_safe_path(repo_root)
    if not safe_root.exists() or not safe_root.is_dir():
        guard.audit.record("drift_check", "deny", f"missing repo root: {safe_root}")
        raise FileNotFoundError(f"Repository root not found: {safe_root}")

    drifted: list[dict[str, str]] = []
    reconciled: list[str] = []
    aligned: list[str] = []

    for item in baselines:
        guard.check_budget()
        target = (safe_root / item.relative_path).resolve(strict=False)
        guard.resolve_safe_path(target, allow_write=apply_fixes)

        reasons: list[str] = []
        if target.is_symlink():
            reasons.append("symlink_detected")
        elif not target.exists() or not target.is_file():
            reasons.append("missing_file")
        else:
            raw_bytes = target.read_bytes()
            text_content = raw_bytes.decode("utf-8", errors="replace")

            if item.expected_sha256:
                actual_hash = _sha256_bytes(raw_bytes)
                if actual_hash != item.expected_sha256.strip().lower():
                    reasons.append("sha256_mismatch")

            for marker in item.required_substrings:
                if marker not in text_content:
                    reasons.append(f"missing_marker:{marker}")

        if not reasons:
            aligned.append(item.relative_path)
            guard.audit.record("drift_check", "aligned", item.relative_path)
            continue

        reason_summary = ",".join(reasons)
        drifted.append({"path": item.relative_path, "reasons": reason_summary})
        guard.audit.record("drift_check", "drift_detected", f"{item.relative_path} [{reason_summary}]")

        # Reconcile only when explicitly requested and a verified repair template is provided.
        if apply_fixes and item.repair_template is not None and not target.is_symlink():
            cleaned_template = guard.scrub_text(item.repair_template)
            if item.expected_sha256 and _sha256_bytes(cleaned_template.encode("utf-8")) != item.expected_sha256.strip().lower():
                guard.audit.record("drift_reconcile", "deny", f"template hash mismatch for {item.relative_path}")
                raise PermissionError(f"Repair template does not match expected SHA-256 for {item.relative_path}")

            if not guard.policy.dry_run:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(cleaned_template, encoding="utf-8")
            reconciled.append(item.relative_path)
            guard.audit.record(
                "drift_reconcile",
                "dry_run" if guard.policy.dry_run else "restored",
                item.relative_path,
            )

    return {
        "repo_root": str(safe_root),
        "aligned": aligned,
        "drifted": drifted,
        "reconciled": reconciled,
    }
