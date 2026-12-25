python -c '
from pathlib import Path
from sync_handyman_hanger import sha256_tree

dirs = {
    "engineer": Path("https://github.com/PMR-Pubclications/Trust-Main/blob/main/engineering_bot.py"),
    "warden": Path("https://github.com/PMR-Pubclications/Trust-Shell/tree/main/.warden"),
    "handyman": Path("https://github.com/PMR-Pubclications/diagnostic/tree/main/handyman"),
    "librarian": Path("https://github.com/PMR-Pubclications/Trust-Main/tree/main/research%2FLibrarian"),
    "nerd-bot": Path("/path/to/nerd-bot"),
    "thequartermaster": Path("/path/to/thequartermaster"),
}
for name, p in dirs.items():
    print(name, sha256_tree(p))
'
