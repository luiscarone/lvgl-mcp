#!/usr/bin/env python3
import os
import sqlite3
import argparse
from pathlib import Path
from typing import Tuple

from bs4 import BeautifulSoup

CACHE_ROOT = os.environ.get("LVGL_CACHE_DIR", os.path.expanduser("~/.cache/lvgl-mcp"))


def init_db(dbpath: Path) -> sqlite3.Connection:
    dbpath.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(dbpath)
    cur = conn.cursor()

    sql = """PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;

DROP TABLE IF EXISTS docs;
DROP TABLE IF EXISTS widgets;
DROP TABLE IF EXISTS anchors;
DROP TABLE IF EXISTS docs_fts;

CREATE TABLE docs (
  id     INTEGER PRIMARY KEY,
  path   TEXT NOT NULL,
  title  TEXT,
  section TEXT
);

CREATE TABLE anchors (
  id      INTEGER PRIMARY KEY,
  doc_id  INTEGER NOT NULL,
  anchor  TEXT,
  title   TEXT,
  FOREIGN KEY(doc_id) REFERENCES docs(id)
);

CREATE TABLE widgets (
  widget TEXT PRIMARY KEY,
  title  TEXT,
  path   TEXT,
  anchor TEXT
);

CREATE VIRTUAL TABLE docs_fts
USING fts5(
  content,
  title,
  path,
  anchor,
  section,
  tokenize='porter'
);
"""
    cur.executescript(sql)
    conn.commit()
    return conn


def extract_section(path: str) -> str:
    parts = path.split("/")
    return parts[0] if parts else ""


def parse_html_file(html_path: Path) -> Tuple[str, str, str]:
    html = html_path.read_text(encoding="utf-8", errors="ignore")
    soup = BeautifulSoup(html, "lxml")

    title = ""
    if soup.title and soup.title.string:
        title = soup.title.string.strip()

    main = soup.select_one("main") or soup.body or soup
    text = main.get_text("\n", strip=True)

    anchor = ""
    h = main.find(["h1", "h2"])
    if h and h.get("id"):
        anchor = h["id"]

    return title, text, anchor


def index_docs(version: str, docs_root: Path) -> None:
    dbpath = Path(CACHE_ROOT) / "index" / f"docs_{version}.sqlite"
    conn = init_db(dbpath)
    cur = conn.cursor()

    root_str = str(docs_root.resolve())

    for html_path in docs_root.rglob("*.html"):
        rel = str(html_path.resolve()).replace(root_str + os.sep, "")
        if rel.startswith("_static") or rel.startswith("_sources"):
            continue

        title, text, anchor = parse_html_file(html_path)
        section = extract_section(rel)

        cur.execute(
            "INSERT INTO docs(path, title, section) VALUES (?, ?, ?)",
            (rel, title, section),
        )
        doc_id = cur.lastrowid

        if anchor:
            cur.execute(
                "INSERT INTO anchors(doc_id, anchor, title) VALUES (?, ?, ?)",
                (doc_id, anchor, title or "")
            )

        cur.execute(
            "INSERT INTO docs_fts(rowid, content, title, path, anchor, section) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (doc_id, text, title, rel, anchor, section),
        )

        if "widgets/" in rel:
            widget = ""
            if "lv_" in title:
                for token in title.replace("(", " ").replace(")", " ").split():
                    if token.startswith("lv_"):
                        widget = token
                        break
            if widget:
                cur.execute(
                    "INSERT OR IGNORE INTO widgets(widget, title, path, anchor) "
                    "VALUES (?, ?, ?, ?)",
                    (widget, title, rel, anchor),
                )

    conn.commit()
    conn.close()
    print(f"Indexed docs for version {version} at {dbpath}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True, help="LVGL version label (ex: v9.1)")
    ap.add_argument("--docs-root", required=True, help="Path to LVGL HTML docs root for this version")
    args = ap.parse_args()

    docs_root = Path(args.docs_root)
    if not docs_root.is_dir():
        raise SystemExit(f"Docs root not found: {docs_root}")

    index_docs(args.version, docs_root)


if __name__ == "__main__":
    main()
