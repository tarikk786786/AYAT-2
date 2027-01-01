"""
core/knowledge_library.py — Local document & ebook library (SQLite FTS5),
duplicate detection, chapter splitting, Obsidian Markdown export, and
legal book discovery via OpenLibrary & Project Gutenberg.
"""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
import re
import sqlite3
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

from core.security_hub import audit_event, wrap_untrusted, tool_execution_blocked, is_permitted

from core.paths import data_dir

BASE_DIR = data_dir()
DB_PATH = BASE_DIR / "memory" / "knowledge_index.db"
EXPORT_DIR = BASE_DIR / "exports" / "obsidian"


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DB_PATH))
    c.execute(
        """CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            source_path TEXT,
            doc_type TEXT,
            sha256 TEXT UNIQUE NOT NULL,
            word_count INTEGER DEFAULT 0,
            added_at TEXT NOT NULL
        )"""
    )
    c.execute(
        """CREATE VIRTUAL TABLE IF NOT EXISTS doc_chunks USING fts5(
            doc_id UNINDEXED,
            chapter_title,
            content
        )"""
    )
    c.commit()
    return c


def _extract_text(path: Path) -> tuple[str, str]:
    ext = path.suffix.lower()
    if ext in (".txt", ".md", ".csv", ".json"):
        return path.read_text(encoding="utf-8", errors="replace"), ext.lstrip(".")
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise RuntimeError("pypdf is not installed. Install with: pip install pypdf") from exc
        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(pages), "pdf"
    if ext == ".docx":
        with zipfile.ZipFile(path, "r") as zf:
            xml_bytes = zf.read("word/document.xml")
        root = ET.fromstring(xml_bytes)
        texts = [el.text for el in root.iter() if el.tag.endswith("}t") and el.text]
        return " ".join(texts), "docx"
    if ext == ".epub":
        chunks: list[str] = []
        with zipfile.ZipFile(path, "r") as zf:
            for name in sorted(zf.namelist()):
                if name.endswith((".xhtml", ".html", ".htm")):
                    raw = zf.read(name).decode("utf-8", errors="replace")
                    clean = re.sub(r"<[^>]+>", " ", raw)
                    chunks.append(re.sub(r"\s+", " ", clean).strip())
        return "\n\n".join(chunks), "epub"
    raise ValueError(f"Unsupported document format: {ext}")


def _split_chapters(text: str, default_title: str) -> list[tuple[str, str]]:
    parts = re.split(r"(?m)^(#{1,3}\s+.+|Chapter\s+\d+[^\n]*)$", text)
    if len(parts) <= 1:
        # Chunk into ~1500 char sections
        chunks = [text[i : i + 1500] for i in range(0, max(1, len(text)), 1500)]
        return [(f"{default_title} (Part {i + 1})", ch) for i, ch in enumerate(chunks) if ch.strip()]
    out: list[tuple[str, str]] = []
    cur_title = default_title
    for seg in parts:
        s = seg.strip()
        if not s:
            continue
        if re.match(r"^(#{1,3}\s+.+|Chapter\s+\d+[^\n]*)$", s):
            cur_title = s.lstrip("# ").strip()
        else:
            out.append((cur_title, s))
    return out or [(default_title, text[:1500])]


def import_document(file_path: str | Path, title: str | None = None) -> dict[str, Any]:
    if tool_execution_blocked() or not is_permitted("file_write_enabled"):
        return {"ok": False, "error": "Knowledge import blocked by permissions"}
    p = Path(file_path)
    if not p.exists() or not p.is_file():
        return {"ok": False, "error": f"File not found: {file_path}"}
    try:
        text, doc_type = _extract_text(p)
    except Exception as e:
        return {"ok": False, "error": str(e)}

    sha = hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()
    doc_title = (title or p.stem).strip()
    words = len(text.split())
    chapters = _split_chapters(text, doc_title)

    if tool_execution_blocked() or not is_permitted("file_write_enabled"):
        return {"ok": False, "error": "Knowledge import blocked by permissions"}
    with closing(_conn()) as c, c:
        existing = c.execute("SELECT id, title FROM documents WHERE sha256 = ?", (sha,)).fetchone()
        if existing:
            return {"ok": False, "duplicate": True, "existing_id": existing[0], "error": f"Duplicate of '{existing[1]}'"}
        cur = c.execute(
            "INSERT INTO documents (title, source_path, doc_type, sha256, word_count, added_at) VALUES (?, ?, ?, ?, ?, ?)",
            (doc_title, str(p.resolve()), doc_type, sha, words, time.strftime("%Y-%m-%d %H:%M:%S")),
        )
        doc_id = cur.lastrowid
        for ch_title, ch_body in chapters:
            c.execute("INSERT INTO doc_chunks (doc_id, chapter_title, content) VALUES (?, ?, ?)", (doc_id, ch_title, ch_body))
        c.commit()

    audit_event("knowledge_import", {"title": doc_title, "words": words, "chapters": len(chapters)})
    return {"ok": True, "doc_id": doc_id, "title": doc_title, "words": words, "chapters": len(chapters)}


def list_documents() -> list[dict[str, Any]]:
    with closing(_conn()) as c, c:
        rows = c.execute(
            "SELECT id, title, doc_type, word_count, added_at, source_path FROM documents ORDER BY id DESC"
        ).fetchall()
    return [
        {"id": r[0], "title": r[1], "type": r[2], "words": r[3], "added_at": r[4], "source_path": r[5]}
        for r in rows
    ]


def search_library(query: str, limit: int = 8) -> list[dict[str, Any]]:
    terms = re.findall(r"[^\W_]+", str(query or ""))[:32]
    if not terms:
        return []
    # FTS5 treats unquoted AND/OR/NOT/NEAR as syntax. Treat user words
    # literally and bound the query and result size.
    q = " AND ".join(f'"{term}"' for term in terms)
    with closing(_conn()) as c, c:
        rows = c.execute(
            """SELECT d.id, d.title, c.chapter_title, snippet(doc_chunks, 2, '[', ']', '...', 24)
               FROM doc_chunks c
               JOIN documents d ON d.id = c.doc_id
               WHERE doc_chunks MATCH ?
               LIMIT ?""",
            (q, max(1, min(100, int(limit)))),
        ).fetchall()
    return [{"doc_id": r[0], "title": r[1], "chapter": r[2], "snippet": r[3]} for r in rows]


def export_to_obsidian(doc_id: int) -> dict[str, Any]:
    if tool_execution_blocked() or not is_permitted("file_write_enabled"):
        return {"ok": False, "error": "Knowledge export blocked by permissions"}
    with closing(_conn()) as c, c:
        doc = c.execute("SELECT title, doc_type, added_at, sha256 FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if not doc:
            return {"ok": False, "error": f"Document {doc_id} not found"}
        chunks = c.execute("SELECT chapter_title, content FROM doc_chunks WHERE doc_id = ?", (doc_id,)).fetchall()
    safe_name = re.sub(r"[^\w\- ]", "", doc[0]).strip().replace(" ", "_") or f"doc_{doc_id}"
    lines = [
        "---",
        f'title: "{doc[0]}"',
        f"type: {doc[1]}",
        f"imported: {doc[2]}",
        f"sha256: {doc[3][:16]}",
        "tags: [ayat-library]",
        "---",
        "",
        f"# {doc[0]}",
        "",
    ]
    for ch_title, body in chunks:
        lines.append(f"## {ch_title}")
        lines.append(body)
        lines.append("")
    if tool_execution_blocked() or not is_permitted("file_write_enabled"):
        return {"ok": False, "error": "Knowledge export blocked by permissions"}
    # A second document with the same title must not overwrite an earlier file.
    out = EXPORT_DIR / f"{safe_name[:100]}-{doc_id}.md"
    from memory.memory_manager import _atomic_bytes
    try:
        _atomic_bytes(out, "\n".join(lines).encode("utf-8"))
    except OSError:
        return {"ok": False, "error": "Knowledge export could not be saved"}
    return {"ok": True, "path": str(out)}


def discover_books(query: str, limit: int = 5) -> dict[str, Any]:
    """Search OpenLibrary & Gutendex (Project Gutenberg) for legal books."""
    if tool_execution_blocked():
        return {"ok": False, "error": "Emergency stop active", "results": []}
    q = urllib.parse.quote_plus(str(query or "").strip()[:300])
    limit = max(1, min(20, int(limit)))
    if not q:
        return {"ok": False, "error": "Empty book query", "results": []}
    results: list[dict[str, Any]] = []
    sources_ok = []
    try:
        req = urllib.request.Request(
            f"https://openlibrary.org/search.json?q={q}&limit={limit}",
            headers={"User-Agent": "AYAT-Knowledge/1.0"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("docs"), list):
            raise ValueError("Invalid OpenLibrary response")
        source_results = []
        for doc in data["docs"][:limit]:
            source_results.append({
                "source": "OpenLibrary",
                "title": doc.get("title", ""),
                "authors": ", ".join((doc.get("author_name") or [])[:2]),
                "year": doc.get("first_publish_year", ""),
                "url": f"https://openlibrary.org{doc.get('key', '')}",
            })
        results.extend(source_results)
        sources_ok.append("OpenLibrary")
    except Exception:
        pass

    if tool_execution_blocked():
        return {"ok": False, "error": "Emergency stop active", "results": []}
    try:
        req = urllib.request.Request(
            f"https://gutendex.com/books/?search={q}",
            headers={"User-Agent": "AYAT-Knowledge/1.0"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            gdata = json.loads(resp.read().decode("utf-8"))
        if not isinstance(gdata, dict) or not isinstance(gdata.get("results"), list):
            raise ValueError("Invalid Gutendex response")
        source_results = []
        for b in gdata["results"][:limit]:
            authors = ", ".join(a.get("name", "") for a in (b.get("authors") or [])[:2])
            source_results.append({
                "source": "Project Gutenberg",
                "title": b.get("title", ""),
                "authors": authors,
                "year": "Public Domain",
                "url": f"https://www.gutenberg.org/ebooks/{b.get('id', '')}",
            })
        results.extend(source_results)
        sources_ok.append("Project Gutenberg")
    except Exception:
        pass

    if tool_execution_blocked():
        return {"ok": False, "error": "Emergency stop active", "results": []}
    return {"ok": bool(sources_ok), "partial": len(sources_ok) == 1, "sources_ok": sources_ok,
            "count": len(results), "results": results,
            "untrusted_note": wrap_untrusted("books_api", json.dumps(results[:3]))}
