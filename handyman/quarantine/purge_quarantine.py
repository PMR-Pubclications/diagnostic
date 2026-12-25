from __future__ import annotations

import argparse
import shutil
import tarfile
import time
from pathlib import Path


def resolve_quarantine_dir(repo_root: Path, rel_path: str = "handyman/quarantine") -> Path:
    """Resolve and verify the target directory stays inside repo_root."""
    root = repo_root.resolve()
    target = (root / Path(rel_path)).resolve()
    if target == root or not target.is_relative_to(root):
        raise ValueError(f"Refusing path outside repository root: {target}")
    return target


def isolate_archive(target: Path, archive_dir: Path) -> Path:
    """Create a compressed snapshot outside the repo before purging."""
    archive_dir.mkdir(parents=True, exist_ok=True)
    stamp = int(time.time())
    archive_path = archive_dir / f"quarantine_snapshot_{stamp}.tar.gz"
    with tarfile.open(archive_path, "w:gz") as tf:
        for entry in sorted(target.iterdir()):
            tf.add(entry, arcname=entry.name, recursive=True)
    return archive_path


def clear_quarantine(
    repo_root: Path,
    rel_path: str = "handyman/quarantine",
    archive_dir: Path | None = None,
    execute: bool = False,
) -> None:
    target = resolve_quarantine_dir(repo_root, rel_path)
    if not target.exists() or not target.is_dir():
        raise FileNotFoundError(f"Quarantine directory not found: {target}")

    entries = list(target.iterdir())
    if not entries:
        print(f"Nothing to remove in {target}.")
        return

    if archive_dir is not None and execute:
        snap = isolate_archive(target, archive_dir)
        print(f"[ISOLATED] Wrote snapshot -> {snap}")

    for entry in entries:
        # Guard against symlinked directories escaping the quarantine folder.
        resolved = entry.resolve()
        if not entry.is_symlink() and not resolved.is_relative_to(target):
            raise RuntimeError(f"Unsafe entry detected: {entry}")

        if not execute:
            print(f"[DRY-RUN] Would remove: {entry}")
            continue

        if entry.is_symlink() or entry.is_file():
            entry.unlink()
        elif entry.is_dir():
            shutil.rmtree(entry)
        print(f"[DELETED] {entry}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Isolate and purge handyman/quarantine.")
    parser.add_argument("--repo", type=Path, required=True, help="Path to local diagnostic repo")
    parser.add_argument(
        "--archive-dir",
        type=Path,
        default=None,
        help="Optional directory outside the repo to store a .tar.gz snapshot first",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Actually delete entries (default is dry-run)",
    )
    args = parser.parse_args()

    clear_quarantine(
        repo_root=args.repo,
        rel_path="handyman/quarantine",
        archive_dir=args.archive_dir,
        execute=args.execute,
    )


if __name__ == "__main__":
    main()
