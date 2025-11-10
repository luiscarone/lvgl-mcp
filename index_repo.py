#!/usr/bin/env python3
import os
import sqlite3
import argparse
from pathlib import Path
from typing import Iterable

CACHE_ROOT = os.environ.get("LVGL_CACHE_DIR", os.path.expanduser("~/.cache/lvgl-mcp"))
CODE_EXT = {".c", ".h", ".cpp", ".hpp"}


def init_db(dbpath: Path) -> sqlite3.Connection:
    dbpath.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(dbpath)
    cur = conn.cursor()
    sql = """PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;

DROP TABLE IF EXISTS code;
DROP TABLE IF EXISTS pathmap;
DROP TABLE IF EXISTS code_fts;

CREATE TABLE code (
  id      INTEGER PRIMARY KEY,
  file    TEXT NOT NULL,
  relpath TEXT NOT NULL
);

CREATE TABLE pathmap (
  name    TEXT PRIMARY KEY,
  relpath TEXT NOT NULL
);

CREATE VIRTUAL TABLE code_fts
USING fts5(
  content,
  file,
  relpath,
  tokenize='porter'
);
"""
    cur.executescript(sql)
    conn.commit()
    return conn


def iter_code_files(root: Path) -> Iterable[Path]:
    for p in root.rglob("*"):
        if p.suffix.lower() in CODE_EXT:
            yield p


def index_repo(version: str, repo_root: Path) -> None:
    dbpath = Path(CACHE_ROOT) / "index" / f"repo_{version}.sqlite"
    conn = init_db(dbpath)
    cur = conn.cursor()

    root_str = str(repo_root.resolve())

    for path in iter_code_files(repo_root):
        rel = str(path.resolve()).replace(root_str + os.sep, "")
        if not (rel.startswith("examples") or rel.startswith("demos")):
            continue

        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        file_name = path.name

        cur.execute(
            "INSERT INTO code(file, relpath) VALUES (?, ?)",
            (file_name, rel),
        )
        rowid = cur.lastrowid

        cur.execute(
            "INSERT INTO code_fts(rowid, content, file, relpath) "
            "VALUES (?, ?, ?, ?)",
            (rowid, text, file_name, rel),
        )

        base, _ = os.path.splitext(file_name)
        if base.startswith("lv_example_"):
            cur.execute(
                "INSERT OR IGNORE INTO pathmap(name, relpath) VALUES (?, ?)",
                (base, rel),
            )

    conn.commit()
    conn.close()
    print(f"Indexed repo for version {version} at {dbpath}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True, help="LVGL version label (ex: v9.1)")
    ap.add_argument("--repo-root", required=True, help="Path to LVGL repo root for this version (contains examples/)")
    args = ap.parse_args()

    repo_root = Path(args.repo_root)
    if not repo_root.is_dir():
        raise SystemExit(f"Repo root not found: {repo_root}")

    index_repo(args.version, repo_root)


if __name__ == "__main__":
    main()
