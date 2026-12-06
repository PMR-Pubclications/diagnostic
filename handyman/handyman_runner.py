"""Executable runner for Handyman in PMR-Pubclications/diagnostic/tree/main/handyman."""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Import HandymanDefenseGuard, HandymanPolicy, and LearnedRepoModel from Trust-Main
# (or your shared defense package).
from handyman_defense import HandymanDefenseGuard, HandymanPolicy


@dataclass(frozen=True)
class SelfRepairSpec:
    """Known-good baseline definition for a file Handyman can self-repair."""

    path: Path
    expected_sha256: str
    baseline_content: str


@dataclass(frozen=True)
class RepoMaintenanceTarget:
    """Configuration for a single repository pass executed by Handyman."""

    repo_name: str
    repo_root: Path
    required_templates: dict[str, str] = field(default_factory=dict)
    referenced_relative_paths: set[str] = field(default_factory=set)
    explicit_fragment_relative_paths: set[str] = field(default_factory=set)
    repair_commands: tuple[tuple[str, ...], ...] = ()


class HandymanMaintenanceRunner:
    """Executes self-repair, scanning, learning, regeneration, and cleanup for Handyman."""

    def __init__(
        self,
        guard: HandymanDefenseGuard,
        *,
        handyman_home: Path,
        quarantine_root: Path,
        self_repair_specs: tuple[SelfRepairSpec, ...] = (),
    ) -> None:
        self.guard = guard
        self.handyman_home = handyman_home.resolve(strict=False)
        self.quarantine_root = quarantine_root.resolve(strict=False)
        self.self_repair_specs = self_repair_specs

    @staticmethod
    def sha256_text(content: str) -> str:
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def _quarantine_file(self, source: Path, tag: str) -> Path:
        """Moves a damaged or fragment file into quarantine instead of immediate loss."""
        safe_source = self.guard.resolve_safe_path(source, allow_write=True)
        self.guard.resolve_safe_path(self.quarantine_root, allow_write=True)

        stamp = int(self.guard.audit.events[-1]["ts"]) if self.guard.audit.events else 0
        rel_name = f"{tag}_{stamp}_{safe_source.name}"
        dest = (self.quarantine_root / rel_name).resolve(strict=False)
        self.guard.resolve_safe_path(dest, allow_write=True)

        if not self.guard.policy.dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(safe_source), str(dest))

        self.guard.audit.record("quarantine", "dry_run" if self.guard.policy.dry_run else "moved", f"{safe_source} -> {dest}")
        return dest

    def self_repair_files(self) -> dict[str, Any]:
        """Verifies and repairs Handyman's own baseline files using pinned hashes and templates."""
        self.guard.verify_protected_integrity()
        repaired: list[str] = []
        unchanged: list[str] = []

        for spec in self_repair_specs_iter(self.self_repair_specs):
            self.guard.check_budget()
            target = self.guard.resolve_safe_path(spec.path, allow_write=True)
            baseline_hash = spec.expected_sha256.strip().lower()
            actual_baseline_hash = self.sha256_text(spec.baseline_content).lower()

            # Baseline template itself must match its pinned SHA-256 before Handyman trusts it.
            if baseline_hash != actual_baseline_hash:
                self.guard.audit.record("self_repair", "deny", f"unverified baseline for {target}")
                raise PermissionError(f"Baseline template hash mismatch for {target}; failing closed")

            needs_repair = False
            if not target.exists():
                needs_repair = True
            else:
                current_hash = self.guard.sha256_file(target).lower()
                if current_hash != baseline_hash:
                    needs_repair = True
                    self._quarantine_file(target, "self_corrupt")
                else:
                    unchanged.append(str(target))

            if needs_repair:
                clean_content = self.guard.scrub_text(spec.baseline_content)
                if not self.guard.policy.dry_run:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(clean_content, encoding="utf-8")
                repaired.append(str(target))
                self.guard.audit.record(
                    "self_repair",
                    "dry_run" if self.guard.policy.dry_run else "repaired",
                    f"restored {target}",
                )

        return {"repaired": repaired, "unchanged": unchanged}

    def run_maintenance_pass(self, target: RepoMaintenanceTarget) -> dict[str, Any]:
        """Scans a repository, learns conventions, regenerates missing files, and cleans fragments."""
        self.guard.verify_protected_integrity()
        safe_repo_root = self.guard.resolve_safe_path(target.repo_root)

        if not safe_repo_root.exists() or not safe_repo_root.is_dir():
            self.guard.audit.record("repo_scan", "deny", f"invalid repo root: {safe_repo_root}")
            raise FileNotFoundError(f"Repository directory not found: {safe_repo_root}")

        discovered_rel_files: list[str] = []
        extensions: set[str] = set()
        pipelines: list[str] = []

        for entry in sorted(safe_repo_root.rglob("*")):
            self.guard.check_budget()
            if entry.is_symlink() or not entry.is_file():
                continue
            resolved_entry = self.guard.resolve_safe_path(entry)
            rel_posix = resolved_entry.relative_to(safe_repo_root).as_posix()
            discovered_rel_files.append(rel_posix)
            if resolved_entry.suffix:
                extensions.add(resolved_entry.suffix.lower())
            if rel_posix.startswith(".github/workflows/") and rel_posix.endswith((".yml", ".yaml")):
                pipelines.append(rel_posix)

        # 1. Learn repository layout dynamically inside isolated model
        learned = self.guard.learn_repository_conventions(
            repo_name=target.repo_name,
            pipelines=pipelines,
            required_files=list(target.required_templates.keys()),
            extensions=sorted(extensions),
        )

        # 2. Regenerate missing required files from verified templates
        regenerated: list[str] = []
        for rel_path, template_content in target.required_templates.items():
            candidate_path = (safe_repo_root / rel_path).resolve(strict=False)
            self.guard.resolve_safe_path(candidate_path, allow_write=True)
            if not candidate_path.exists():
                self.guard.regenerate_missing_file(candidate_path, template_content)
                regenerated.append(rel_path)

        # 3. Evaluate and quarantine/remove unlinked fragments
        cleaned: list[str] = []
        held_for_review: list[str] = []
        discovered_set = set(discovered_rel_files)

        for rel_path in sorted(discovered_set):
            candidate_path = (safe_repo_root / rel_path).resolve(strict=False)
            is_referenced = rel_path in target.referenced_relative_paths or rel_path in target.required_templates
            is_fragment = rel_path in target.explicit_fragment_relative_paths

            decision = self.guard.evaluate_orphan_candidate(
                candidate_path,
                referenced_in_repo=is_referenced,
                is_random_fragment=is_fragment,
            )
            if decision in {"quarantine", "delete", "dry_run_remove"}:
                if decision == "quarantine":
                    self._quarantine_file(candidate_path, f"{target.repo_name}_orphan")
                elif decision == "delete" and not self.guard.policy.dry_run:
                    candidate_path.unlink()
                    self.guard.audit.record("orphan_cleanup", "deleted", f"removed {candidate_path}")
                cleaned.append(f"{rel_path} ({decision})")
            elif decision == "hold_for_review":
                held_for_review.append(rel_path)

        # 4. Run allowlisted pipeline/conflict repair or validation commands
        command_results: list[dict[str, Any]] = []
        for cmd in target.repair_commands:
            proc = self.guard.run_guarded_command(list(cmd), safe_repo_root)
            command_results.append(
                {
                    "command": " ".join(cmd),
                    "returncode": proc.returncode,
                    "stdout": self.guard.scrub_text(proc.stdout.strip()),
                    "stderr": self.guard.scrub_text(proc.stderr.strip()),
                }
            )

        return {
            "repo": learned.repo_name,
            "learned_pipelines": sorted(learned.known_pipelines),
            "regenerated_files": regenerated,
            "cleaned_items": cleaned,
            "held_for_review": held_for_review,
            "command_results": command_results,
        }


def self_repair_specs_iter(specs: tuple[SelfRepairSpec, ...]) -> tuple[SelfRepairSpec, ...]:
    return specs


def execute_handyman_suite(
    guard: HandymanDefenseGuard,
    runner: HandymanMaintenanceRunner,
    targets: list[RepoMaintenanceTarget],
) -> dict[str, Any]:
    """Top-level fail-closed entrypoint for running Handyman across targets."""
    try:
        self_repair_summary = runner.self_repair_files()
        target_summaries = [runner.run_maintenance_pass(t) for t in targets]
        return {
            "status": "completed",
            "self_repair": self_repair_summary,
            "repositories": target_summaries,
            "audit": json.loads(guard.export_audit_json()),
        }
    except Exception as exc:
        guard.audit.record("handyman_runner", "fail_closed_halt", guard.scrub_text(str(exc)))
        if guard.policy.fail_closed:
            return {
                "status": "halted_fail_closed",
                "reason": guard.scrub_text(str(exc)),
                "audit": json.loads(guard.export_audit_json()),
            }
        raise
