import hashlib
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from .ingest import ingest

ROOT = Path(__file__).resolve().parents[1]
VAULT = ROOT / "Test-Vault" / os.getenv("LIB_VAULT", ".")
DATABASE = ROOT / "Index" / os.getenv("LIB_DB", "demo.sqlite")
EXCLUDE = {"documentation", "examples", "templates", "templates v2", "_backup_v1", "index", "__pycache__"}




def allowed(path, database=False):
    path = Path(path).resolve()
    if database:
        if path.parent == ROOT / "Index" and path.suffix == ".sqlite":
            return path
    elif path.is_relative_to(ROOT / "Test-Vault"):
        return path
    raise ValueError("Use Test-Vault for notes and Index for SQLite")


def connect(path=DATABASE, *, reader=False):
    path = allowed(path, database=True)
    db = sqlite3.connect(path.as_uri() + ("?mode=ro" if reader else "?mode=rwc"), uri=True, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    if reader:
        db.execute("PRAGMA query_only=ON")
    return db


def discover(root):
    def fail(error):
        raise error
    for folder, dirs, files in os.walk(root, onerror=fail):
        base = Path(folder)
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d.casefold() not in EXCLUDE
                         and not (base/d).is_symlink() and not (base/d).is_junction())
        for name in sorted(files):
            path = base / name
            if name.lower().endswith(".md") and not path.is_symlink() and path.resolve().is_relative_to(root):
                yield path


def index(vault=VAULT, database=DATABASE, *, audit=False, rebuild=False, cancel=None):
    database = allowed(database, database=True)
    root = allowed(vault)
    if not root.is_dir():
        raise ValueError("synthetic vault unavailable")
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(database)) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(Path(__file__).with_name("schema.sql").read_text())
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS origin(root TEXT PRIMARY KEY)")
        bound = db.execute("SELECT root FROM origin").fetchone()
        if bound and bound[0] != str(root):
            raise ValueError("database belongs to another synthetic corpus")
        db.execute("INSERT OR IGNORE INTO origin VALUES(?)", (str(root),))
        if rebuild:
            # Keep path inventory for deletion and identity retirement.
            db.execute("UPDATE notes SET digest=NULL")

        old = {row["path"]: row for row in db.execute("SELECT * FROM notes")}
        changed = 0
        def check():
            if cancel and cancel():
                raise InterruptedError("index cancelled")
        paths = discover(root)
        for path in paths:
            check()
            key = path.relative_to(root).as_posix()
            previous = old.pop(key, None)
            stamp = path.stat()
            if previous and not rebuild and not audit and (previous["size"], previous["mtime"]) == (stamp.st_size, stamp.st_mtime_ns):
                continue
            raw = path.read_bytes()
            after = path.stat()
            if (stamp.st_size, stamp.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise OSError(f"file changed during read: {key}")
            digest = hashlib.sha256(raw).hexdigest()
            if previous and previous["digest"] == digest:
                if (previous["mtime"],previous["size"]) == (stamp.st_mtime_ns,stamp.st_size):
                    continue
                db.execute("UPDATE notes SET mtime=?,size=? WHERE id=?", (stamp.st_mtime_ns, stamp.st_size, previous["id"]))
                continue
            if previous:
                db.execute("DELETE FROM notes WHERE id=?", (previous["id"],))
            note = db.execute("INSERT INTO notes(path,mtime,size,digest) VALUES(?,?,?,?)",
                              (key, stamp.st_mtime_ns, stamp.st_size, digest)).lastrowid
            db.execute("SAVEPOINT parse_note")
            try:
                ingest(db, note, key, raw)
            except (ValueError, TypeError, OverflowError, sqlite3.ProgrammingError) as exc:
                db.execute("ROLLBACK TO parse_note")
                db.execute("UPDATE notes SET error=? WHERE id=?", (str(exc), note))
            db.execute("RELEASE parse_note")
            changed += 1
        check()
        db.executemany("DELETE FROM notes WHERE id=?", [(row["id"],) for row in old.values()])
        if changed or old or rebuild:
            db.execute("UPDATE settings SET revision=revision+1")
        revision = db.execute("SELECT revision FROM settings").fetchone()[0]
        return {"revision": revision, "reparsed": changed, "deleted": len(old),
                "malformed": db.execute("SELECT count(*) FROM notes WHERE error IS NOT NULL").fetchone()[0],
                "duplicate_ids": [r[0] for r in db.execute("SELECT eid FROM entities GROUP BY eid HAVING count(*)>1")]}

