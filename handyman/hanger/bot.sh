python -c '
import hashlib
from pathlib import Path
from sync_handyman_hanger import sha256_tree

base = Path("/path/to/repos")
targets = {
    "engineer": base / "Trust-Main/engineering_bot.py",
    "warden": base / "Trust-Shell/.warden",
    "handyman": base / "diagnostic/handyman",
    "librarian": base / "Trust-Main/research/Librarian",
    "nerd-bot": base / "AudioVideoEngine-CPP/nerd_bot.py",
    "thequartermaster": base / "Navigator/quartermaster",
    "assistant": base / "AnnonOS/assistant",
}

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

for name, p in targets.items():
    if not p.exists():
        print(name, "MISSING:", p)
    elif p.is_file():
        print(name, sha256_file(p))
    else:
        print(name, sha256_tree(p))
'
