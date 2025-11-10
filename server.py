#!/usr/bin/env python3
import os
import sqlite3
import pathlib
from typing import Optional, List, Dict, Any

from bs4 import BeautifulSoup
from mcp.server.fastmcp import FastMCP

CACHE_ROOT = os.environ.get("LVGL_CACHE_DIR", os.path.expanduser("~/.cache/lvgl-mcp"))
DEFAULT_VERSION = os.environ.get("LVGL_DEFAULT_VERSION", "v9.2")

mcp = FastMCP("lvgl-docs-mcp")
_state: Dict[str, Any] = {"default_version": DEFAULT_VERSION}


def version_root(kind: str, version: str) -> str:
    return os.path.join(CACHE_ROOT, kind, version)


def index_path(kind: str, version: str) -> str:
    return os.path.join(CACHE_ROOT, "index", f"{kind}_{version}.sqlite")


def ensure_conn(dbpath: str) -> sqlite3.Connection:
    conn = sqlite3.connect(dbpath)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA case_sensitive_like = OFF;")
    return conn


def resolve_version(version: Optional[str]) -> str:
    return version or _state["default_version"]


@mcp.tool()
def list_versions() -> Dict[str, Any]:
    """
    Lista versões disponíveis (pastas em docs/) e a versão default atual.
    """
    docs_dir = os.path.join(CACHE_ROOT, "docs")
    if not os.path.isdir(docs_dir):
        return {"versions": [], "default": _state["default_version"]}

    versions = sorted(
        d for d in os.listdir(docs_dir)
        if os.path.isdir(os.path.join(docs_dir, d))
    )
    return {"versions": versions, "default": _state["default_version"]}


@mcp.tool()
def set_default_version(version: str) -> Dict[str, Any]:
    """
    Define a versão default para a sessão/memória do servidor.
    """
    _state["default_version"] = version
    return {"ok": True, "default": version}


@mcp.tool()
def search_docs(
    query: str,
    version: Optional[str] = None,
    section: Optional[str] = None,
    limit: int = 10,
) -> Dict[str, Any]:
    """
    Busca full-text na doc LVGL (HTML indexado via FTS5).
    """
    v = resolve_version(version)
    db = index_path("docs", v)
    if not os.path.exists(db):
        raise RuntimeError(f"Docs index not found for version '{v}' at {db}")

    conn = ensure_conn(db)
    cur = conn.cursor()

    sql = (
        "SELECT title, path, anchor, "
        "snippet(docs_fts, -1, '', '', '...', 12) AS snip, "
        "rank "
        "FROM docs_fts WHERE docs_fts MATCH ?"
    )
    params: List[Any] = [query]
    if section:
        sql += " AND section = ?"
        params.append(section)
    sql += " ORDER BY rank LIMIT ?"
    params.append(limit)

    rows = [
        {
            "title": r["title"],
            "path": r["path"],
            "anchor": r["anchor"],
            "snippet": r["snip"],
            "score": r["rank"],
            "version": v,
        }
        for r in cur.execute(sql, params)
    ]
    conn.close()
    return {"results": rows}


@mcp.tool()
def get_doc(
    path: str,
    anchor: Optional[str] = None,
    version: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Retorna texto + blocos de código de uma página HTML da doc LVGL.
    path: relativo à raiz docs/<version> (ex: 'widgets/slider.html').
    """
    v = resolve_version(version)
    full = os.path.join(version_root("docs", v), path.lstrip("/"))
    if not os.path.isfile(full):
        raise FileNotFoundError(f"Doc page not found: {path} (version={v})")

    html = pathlib.Path(full).read_text(encoding="utf-8", errors="ignore")
    soup = BeautifulSoup(html, "lxml")

    container = soup.select_one("main") or soup.body or soup

    if anchor:
        target = container.select_one(f"#{anchor}")
        if target:
            parent = target.find_parent(["section", "div"]) or target.parent
            container = parent

    text = container.get_text("\n", strip=True)

    code_blocks: List[str] = []
    for pre in container.find_all("pre"):
        code_blocks.append(pre.get_text("\n", strip=False))

    title = soup.title.string.strip() if soup.title and soup.title.string else ""

    return {
        "version": v,
        "title": title,
        "text": text,
        "code_blocks": code_blocks,
        "source_path": path,
        "anchor": anchor or "",
    }


@mcp.tool()
def list_widgets(version: Optional[str] = None) -> Dict[str, Any]:
    """
    Lista widgets conhecidos (se a tabela 'widgets' foi populada na indexação).
    """
    v = resolve_version(version)
    db = index_path("docs", v)
    if not os.path.exists(db):
        raise RuntimeError(f"Docs index not found for version '{v}'")

    conn = ensure_conn(db)
    cur = conn.cursor()
    try:
        rows = [
            {
                "widget": r["widget"],
                "title": r["title"],
                "path": r["path"],
                "anchor": r["anchor"],
            }
            for r in cur.execute(
                "SELECT widget, title, path, anchor FROM widgets ORDER BY widget"
            )
        ]
    except sqlite3.OperationalError:
        rows = []
    finally:
        conn.close()

    return {"version": v, "widgets": rows}


@mcp.tool()
def search_examples(
    query: str,
    version: Optional[str] = None,
    limit: int = 10,
) -> Dict[str, Any]:
    """
    Busca em examples/demos do repo LVGL (C/C++ indexado via FTS5).
    """
    v = resolve_version(version)
    db = index_path("repo", v)
    if not os.path.exists(db):
        raise RuntimeError(f"Repo index not found for version '{v}' at {db}")

    conn = ensure_conn(db)
    cur = conn.cursor()

    sql = (
        "SELECT file, relpath, "
        "snippet(code_fts, -1, '', '', '...', 12) AS snip, "
        "rank "
        "FROM code_fts WHERE code_fts MATCH ? "
        "ORDER BY rank LIMIT ?"
    )
    rows = [
        {
            "file": r["file"],
            "relpath": r["relpath"],
            "snippet": r["snip"],
            "score": r["rank"],
            "version": v,
        }
        for r in cur.execute(sql, (query, limit))
    ]
    conn.close()
    return {"results": rows}


@mcp.tool()
def get_example(
    path_or_name: str,
    version: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Lê um exemplo específico (caminho relativo em examples/ ou nome mapeado).
    """
    v = resolve_version(version)
    root = version_root("repo", v)

    candidate = os.path.join(root, path_or_name)
    if not os.path.isfile(candidate):
        db = index_path("repo", v)
        if os.path.exists(db):
            conn = ensure_conn(db)
            cur = conn.cursor()
            row = cur.execute(
                "SELECT relpath FROM pathmap WHERE name = ? LIMIT 1",
                (path_or_name,),
            ).fetchone()
            conn.close()
            if row:
                candidate = os.path.join(root, row["relpath"])

    if not os.path.isfile(candidate):
        raise FileNotFoundError(f"Example not found: {path_or_name} (version={v})")

    text = pathlib.Path(candidate).read_text(encoding="utf-8", errors="ignore")
    rel = os.path.relpath(candidate, root)
    return {"version": v, "path": rel, "code": text}


if __name__ == "__main__":
    mcp.run()
