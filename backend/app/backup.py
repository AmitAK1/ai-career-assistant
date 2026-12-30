"""Back up and restore the database.

    python -m app.backup                      create a backup, keep the newest 7
    python -m app.backup restore <file>       replace the database (stop the app first)
"""
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from . import config
from .db import now

KEEP = 7


def _copy(source: Path, target: Path) -> None:
    """SQLite's own backup, which is safe while the app is running."""
    with closing(sqlite3.connect(source)) as a, closing(sqlite3.connect(target)) as b:
        a.backup(b)
        result = b.execute("PRAGMA integrity_check").fetchone()[0]
    if result != "ok":
        raise RuntimeError(f"Damaged copy: {target}")


def create() -> Path:
    folder = Path(config.DB_PATH).parent / "backups"
    folder.mkdir(exist_ok=True)
    target = folder / f"app-{now():%Y%m%d-%H%M%S-%f}.db"
    _copy(Path(config.DB_PATH), target)
    for old in sorted(folder.glob("app-*.db"))[:-KEEP]:
        old.unlink()
    return target


def restore(file: str) -> None:
    source = Path(file)
    if not source.is_file():
        raise FileNotFoundError(file)
    create()  # so a wrong restore can be undone
    _copy(source, Path(config.DB_PATH))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "restore":
        restore(sys.argv[2])
        print("restored", sys.argv[2])
    elif len(sys.argv) == 1:
        print("created", create())
    else:
        sys.exit(__doc__)
