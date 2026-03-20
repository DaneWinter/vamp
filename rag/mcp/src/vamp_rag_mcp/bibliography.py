"""Generate BibTeX and annotated markdown bibliographies from RAG project data.

Called when closing a RAG project to produce:
  - docs/research-bibliography.bib
  - docs/research-bibliography.md
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple, Union


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _clean_identifier(text: str) -> str:
    """Lowercase *text* and strip everything except ASCII letters and digits."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def extract_bibtex_key(
    author: Optional[str],
    year: Union[int, str],
    title: Optional[str],
) -> str:
    """Generate a BibTeX citation key from document metadata.

    The key is ``<surname><year><first_title_word>`` — all lowercase, special
    characters removed.

    Parameters
    ----------
    author:
        Author string.  May be ``"Smith, J."`` or ``"Smith, J. and Chen, L."``.
        ``None`` or empty string → ``"unknown"``.
    year:
        Publication year (int or str).
    title:
        Title string.  ``None`` or empty string → ``"untitled"``.

    Returns
    -------
    str
        A BibTeX-safe citation key, e.g. ``"smith2025protein"``.

    Examples
    --------
    >>> extract_bibtex_key("Smith, J.", 2025, "Protein Folding")
    'smith2025protein'
    >>> extract_bibtex_key("", 2025, "Protein Folding")
    'unknown2025protein'
    """
    # Surname: first token before "," or " ", then clean
    if author:
        raw_surname = author.split(",")[0].split(" ")[0]
        surname = _clean_identifier(raw_surname) or "unknown"
    else:
        surname = "unknown"

    # First title word, cleaned
    if title:
        raw_word = title.strip().split()[0] if title.strip() else ""
        first_word = _clean_identifier(raw_word) or "untitled"
    else:
        first_word = "untitled"

    return f"{surname}{year}{first_word}"


def generate_bibtex(documents: List[Dict[str, Any]]) -> str:
    """Generate a BibTeX file from document metadata.

    Parameters
    ----------
    documents:
        List of document dicts.  Each dict may have:
        - ``name`` (str) — filename, used as title fallback
        - ``metadata`` (dict) — ``title``, ``authors``, ``year``, ``doi``,
          ``journal`` keys (all optional)
        - ``chunks`` (int)
        - ``query_count`` (int)
        - ``ingested_at`` (str) — ISO date

    Returns
    -------
    str
        BibTeX file content.  Empty string (plus trailing newline) when
        *documents* is empty.
    """
    if not documents:
        return ""

    entries: List[str] = []

    for doc in documents:
        meta: Dict[str, Any] = doc.get("metadata", {}) or {}
        name: str = doc.get("name", "")

        title: str = meta.get("title") or name
        authors: str = meta.get("authors", "")
        year: str = str(meta.get("year", ""))
        doi: str = meta.get("doi", "")
        journal: str = meta.get("journal", "")

        chunks: int = doc.get("chunks", 0)
        query_count: int = doc.get("query_count", 0)
        ingested_at: str = doc.get("ingested_at", "")

        key = extract_bibtex_key(authors, year, title)
        entry_type = "article" if journal else "misc"

        lines: List[str] = [f"@{entry_type}{{{key},"]
        lines.append(f"  title     = {{{title}}},")
        if authors:
            lines.append(f"  author    = {{{authors}}},")
        if journal:
            lines.append(f"  journal   = {{{journal}}},")
        if year:
            lines.append(f"  year      = {{{year}}},")
        if doi:
            lines.append(f"  doi       = {{{doi}}},")
        lines.append(
            f"  note      = {{Ingested {ingested_at}. {chunks} chunks, queried {query_count} times.}},"
        )
        lines.append("}")

        entries.append("\n".join(lines))

    return "\n\n".join(entries) + "\n"


def generate_markdown(
    project_name: str,
    start_date: str,
    end_date: str,
    documents: List[Dict[str, Any]],
    queries: List[Dict[str, Any]],
) -> str:
    """Generate an annotated markdown bibliography.

    Parameters
    ----------
    project_name:
        Name of the RAG project.
    start_date:
        Project start date (ISO string).
    end_date:
        Project end date / close date (ISO string).
    documents:
        List of document dicts.  Each may have:
        - ``name`` (str)
        - ``metadata`` dict with ``title``, ``authors``
        - ``pages`` (int)
        - ``chunks`` (int)
        - ``query_count`` (int)
        - ``top_sections`` (list of ``(section_name, hit_count)`` tuples)
        - ``top_passages`` (list of ``{"text": ..., "page": ...}`` dicts)
    queries:
        List of query summary dicts with ``query``, ``count``,
        ``avg_results`` keys.

    Returns
    -------
    str
        Markdown document content.
    """
    total_queries = sum(q.get("count", 0) for q in queries)

    lines: List[str] = [
        f"# Research Bibliography: {project_name}",
        "",
        f"**Active:** {start_date} → {end_date}  ",
        f"**Documents ingested:** {len(documents)}  ",
        f"**Total queries:** {total_queries}",
        "",
        "## Sources",
        "",
    ]

    for doc in documents:
        meta: Dict[str, Any] = doc.get("metadata", {}) or {}
        title: str = meta.get("title") or doc.get("name", "Untitled")
        authors: str = meta.get("authors", "Unknown")
        name: str = doc.get("name", "")
        pages: Any = doc.get("pages", "?")
        chunks: int = doc.get("chunks", 0)
        query_count: int = doc.get("query_count", 0)
        top_sections: List[Tuple[str, int]] = doc.get("top_sections", [])
        top_passages: List[Dict[str, Any]] = doc.get("top_passages", [])

        lines.append(f"### {authors} — {title}")
        lines.append(f"- **File:** {name} ({pages} pages, {chunks} chunks)")
        lines.append(f"- **Queried:** {query_count} times")

        if top_sections:
            sections_str = ", ".join(f"{s} ({c}\u00d7)" for s, c in top_sections)
            lines.append(f"- **Top retrieved sections:** {sections_str}")

        for passage in top_passages:
            text: str = passage.get("text", "")
            page: Any = passage.get("page", "?")
            lines.append(f'  > "{text}" (p. {page})')

        lines.append("")

    if queries:
        lines.extend(
            [
                "## Query Log Summary",
                "",
                "| Query | Count | Avg Results |",
                "|-------|-------|-------------|",
            ]
        )
        for q in queries:
            query_text = q.get("query", "")
            count = q.get("count", 0)
            avg = q.get("avg_results", 0)
            lines.append(f'| "{query_text}" | {count} | {avg} |')
        lines.append("")

    return "\n".join(lines)
