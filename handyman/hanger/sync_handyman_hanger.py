from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import time
from pathlib import Path

DEFAULT_BOT_NAMES = {
    "engineer",
    "warden",
    "thequartermaster",
    "handyman",
    "banker-bot",
    "banker_bot",
}


def sha256_tree(root: Path) -> str:
    """Deterministic SHA-256 digest over all regular files in a directory."""
    h = hashlib.sha256()
    files = sorted(p for p in root.rglob("*") if p.is_file() and not p.is_symlink())
    for path in files:
        rel = path.relative_to(root).as_posix().encode("utf-8")
        h.update(rel + b"\0")
        with path.open("rb") as f:
            while chunk := f.read(65536):
                h.update(chunk)
        h.update(b"\0")
    return h.hexdigest()


def resolve_hanger_dir(diagnostic_repo: Path, rel_path: str = "handyman/hanger") -> Path:
    root = diagnostic_repo.resolve()
    target = (root / Path(rel_path)).resolve()
    if target == root or not target.is_relative_to(root):
        raise ValueError(f"Refusing hangar path outside repository: {target}")
    return target


def load_allowlist(manifest_path: Path | None) -> dict[str, str]:
    """Optional JSON map of {bot_name: expected_tree_sha256}."""
    if manifest_path is None:
        return {}
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Manifest must be a JSON object mapping bot names to SHA-256 digests.")
    return {k.lower(): v.lower() for k, v in data.items()}


def discover_bot_dirs(repo_roots: list[Path], bot_names: set[str]) -> list[tuple[Path, str]]:
    """Find candidate bot directories across local repository checkouts."""
    found: list[tuple[Path, str]] = []
    for repo in repo_roots:
        if not repo.is_dir():
            continue
        for candidate in sorted(repo.rglob("*")):
            if not candidate.is_dir() or candidate.is_symlink():
                continue
            if ".git" in candidate.parts or "handyman" in candidate.parts:
                continue
            key = candidate.name.lower()
            if key in bot_names:
                found.append((candidate, key))
    return found


def sync_hanger(
    repo_roots: list[Path],
    diagnostic_repo: Path,
    manifest_path: Path | None,
    execute: bool,
) -> None:
    hanger = resolve_hanger_dir(diagnostic_repo)
    allowlist = load_allowlist(manifest_path)
    candidates = discover_bot_dirs(repo_roots, DEFAULT_BOT_NAMES)

    receipts: list[dict[str, str]] = []
    for src_dir, bot_key in candidates:
        digest = sha256_tree(src_dir)
        expected = allowlist.get(bot_key)
        if expected and digest != expected:
            print(f"[SKIP/CONTAMINATED] {bot_key} at {src_dir} (digest mismatch)")
            continue

        dest_dir = hanger / bot_key
        if not execute:
            print(f"[DRY-RUN] Would stage {src_dir} -> {dest_dir} (sha256={digest[:12]}...)")
            continue

        hanger.mkdir(parents=True, exist_ok=True)
        stage_dir = hanger / f".stage_{bot_key}_{int(time.time())}"
        shutil.copytree(src_dir, stage_dir, symlinks=False)
        if dest_dir.exists():
            shutil.rmtree(dest_dir)
        stage_dir.rename(dest_dir)

        receipts.append({"bot": bot_key, "source": str(src_dir), "sha256": digest})
        print(f"[STAGED] {bot_key} -> {dest_dir} (sha256={digest[:12]}...)")

    if execute and receipts:
        manifest_out = hanger / "hanger_manifest.json"
        manifest_out.write_text(json.dumps(receipts, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify and stage clean bots into handyman/hanger.")
    parser.add_argument("--repos", nargs="+", type=Path, required=True, help="Local repo checkouts to scan")
    parser.add_argument("--diagnostic-repo", type=Path, required=True, help="Path to local diagnostic repo")
    parser.add_argument("--manifest", type=Path, default=None, help="Optional JSON allowlist of bot digests")
    parser.add_argument("--execute", action="store_true", help="Write verified copies (default is dry-run)")
    args = parser.parse_args()

    sync_hanger(
        repo_roots=args.repos,
        diagnostic_repo=args.diagnostic_repo,
        manifest_path=args.manifest,
        execute=args.execute,
    )


if __name__ == "__main__":
    main()

def sync_hanger(
    repo_roots: list[Path],
    diagnostic_repo: Path,
    manifest_path: Path | None,
    execute: bool,
) -> None:
    hanger = resolve_hanger_dir(diagnostic_repo)
    allowlist = load_allowlist(manifest_path)
    candidates = discover_bot_dirs(repo_roots, DEFAULT_BOT_NAMES)

    if execute:
        hanger.mkdir(parents=True, exist_ok=True)

    receipts: list[dict[str, str]] = []
    for src_dir, bot_key in candidates:
        digest = sha256_tree(src_dir)
        expected = allowlist.get(bot_key)
        if expected and digest != expected:
            print(f"[SKIP/CONTAMINATED] {bot_key} at {src_dir} (digest mismatch)")
            continue

        bot_dir = ensure_bot_hanger_dir(hanger, bot_key, dry_run=not execute)
        dest_source = bot_dir / "source"

        if not execute:
            print(f"[DRY-RUN] Would stage {src_dir} -> {dest_source} (sha256={digest[:12]}...)")
            continue

        stage_source = bot_dir / f".stage_source_{int(time.time())}"
        shutil.copytree(src_dir, stage_source, symlinks=False)
        if dest_source.exists():
            shutil.rmtree(dest_source)
        stage_source.rename(dest_source)

        receipt = {
            "bot": bot_key,
            "source_repo": str(src_dir),
            "sha256": digest,
            "verified_against_allowlist": bool(expected),
        }
        (bot_dir / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        receipts.append(receipt)
        print(f"[STAGED] {bot_key} -> {dest_source} (sha256={digest[:12]}...)")

    if execute and receipts:
        manifest_out = hanger / "hanger_manifest.json"
        manifest_out.write_text(json.dumps(receipts, indent=2), encoding="utf-8")

