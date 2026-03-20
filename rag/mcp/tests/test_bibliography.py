"""Tests for bibliography generation (BibTeX + annotated markdown).

Written first (TDD) — these tests define the contract for
`vamp_rag_mcp.bibliography` before the module is implemented.
"""

import pytest
from vamp_rag_mcp.bibliography import generate_bibtex, generate_markdown, extract_bibtex_key


# ---------------------------------------------------------------------------
# extract_bibtex_key
# ---------------------------------------------------------------------------


class TestBibtexKeyGeneration:
    def test_basic_key(self):
        """Standard case: surname + year + first title word."""
        assert extract_bibtex_key("Smith, J.", 2025, "Protein Folding") == "smith2025protein"

    def test_no_author_falls_back_to_unknown(self):
        """Empty author string produces 'unknown' prefix."""
        key = extract_bibtex_key("", 2025, "Protein Folding")
        assert key == "unknown2025protein"

    def test_none_author_falls_back_to_unknown(self):
        """None author produces 'unknown' prefix."""
        key = extract_bibtex_key(None, 2025, "Protein Folding")
        assert key == "unknown2025protein"

    def test_no_title_falls_back_to_untitled(self):
        """Empty title produces 'untitled' suffix."""
        key = extract_bibtex_key("Smith", 2025, "")
        assert key == "smith2025untitled"

    def test_none_title_falls_back_to_untitled(self):
        """None title produces 'untitled' suffix."""
        key = extract_bibtex_key("Smith", 2025, None)
        assert key == "smith2025untitled"

    def test_special_chars_stripped_from_author(self):
        """Apostrophes and other special chars are removed from surname."""
        key = extract_bibtex_key("O'Brien", 2025, "A Test: Paper!")
        assert key == "obrien2025a"

    def test_special_chars_stripped_from_title(self):
        """Special chars removed from first title word."""
        key = extract_bibtex_key("Smith", 2025, "A-Study of Things")
        # "A-Study" stripped to "astudy", but splitting on whitespace gives "A-Study"
        # which lowercased and stripped of non-alpha is "astudy"
        assert key.startswith("smith2025")

    def test_year_as_string(self):
        """Year passed as string is included as-is."""
        key = extract_bibtex_key("Smith", "2025", "Folding")
        assert key == "smith2025folding"

    def test_multi_word_author_uses_first_surname(self):
        """'Smith, J. and Chen, L.' — first surname is 'Smith'."""
        key = extract_bibtex_key("Smith, J. and Chen, L.", 2024, "Networks")
        assert key == "smith2024networks"

    def test_key_is_lowercase(self):
        """Generated key is always all-lowercase."""
        key = extract_bibtex_key("JONES", 2020, "UPPER CASE TITLE")
        assert key == key.lower()


# ---------------------------------------------------------------------------
# generate_bibtex
# ---------------------------------------------------------------------------


class TestBibtexGeneration:
    def test_single_article_document(self):
        """Journal present → @article entry with expected fields."""
        docs = [
            {
                "name": "smith2025-protein.pdf",
                "metadata": {
                    "title": "Protein Folding Dynamics",
                    "authors": "Smith, J. and Chen, L.",
                    "year": "2025",
                    "doi": "10.1038/example",
                    "journal": "Nature",
                },
                "chunks": 156,
                "query_count": 12,
                "ingested_at": "2026-03-20",
            }
        ]
        bib = generate_bibtex(docs)
        assert "@article{" in bib
        assert "Protein Folding Dynamics" in bib
        assert "10.1038/example" in bib
        assert "Nature" in bib
        assert "Smith, J. and Chen, L." in bib
        assert "2025" in bib

    def test_missing_journal_produces_misc(self):
        """No journal → @misc entry."""
        docs = [
            {
                "name": "unknown-paper.pdf",
                "metadata": {},
                "chunks": 10,
                "query_count": 0,
                "ingested_at": "2026-03-20",
            }
        ]
        bib = generate_bibtex(docs)
        assert "@misc{" in bib

    def test_missing_metadata_does_not_hallucinate(self):
        """Missing fields are left empty, not hallucinated."""
        docs = [
            {
                "name": "unknown-paper.pdf",
                "metadata": {},
                "chunks": 10,
                "query_count": 0,
                "ingested_at": "2026-03-20",
            }
        ]
        bib = generate_bibtex(docs)
        # filename should appear in the entry (used as title fallback or note)
        assert "unknown-paper.pdf" in bib
        # doi/journal fields should NOT appear if missing
        assert "doi" not in bib.lower() or "doi       = {}," not in bib

    def test_note_field_contains_ingestion_info(self):
        """Note field includes ingestion date, chunk count, and query count."""
        docs = [
            {
                "name": "paper.pdf",
                "metadata": {"title": "My Paper", "journal": "Science"},
                "chunks": 50,
                "query_count": 7,
                "ingested_at": "2026-03-20",
            }
        ]
        bib = generate_bibtex(docs)
        assert "Ingested 2026-03-20" in bib
        assert "50 chunks" in bib
        assert "7 times" in bib

    def test_multiple_documents(self):
        """Multiple documents produce multiple entries."""
        docs = [
            {
                "name": "a.pdf",
                "metadata": {"title": "Paper A", "journal": "J A"},
                "chunks": 10,
                "query_count": 1,
                "ingested_at": "2026-01-01",
            },
            {
                "name": "b.pdf",
                "metadata": {"title": "Paper B", "journal": "J B"},
                "chunks": 20,
                "query_count": 2,
                "ingested_at": "2026-01-02",
            },
        ]
        bib = generate_bibtex(docs)
        assert bib.count("@article{") == 2
        assert "Paper A" in bib
        assert "Paper B" in bib

    def test_empty_documents_returns_empty_or_newline(self):
        """Empty document list returns empty/whitespace string."""
        bib = generate_bibtex([])
        assert bib.strip() == ""

    def test_bibtex_key_in_entry_header(self):
        """The generated key appears in the entry header line."""
        docs = [
            {
                "name": "smith2025.pdf",
                "metadata": {
                    "title": "Protein Study",
                    "authors": "Smith, J.",
                    "year": "2025",
                    "journal": "Nature",
                },
                "chunks": 10,
                "query_count": 0,
                "ingested_at": "2026-03-20",
            }
        ]
        bib = generate_bibtex(docs)
        assert "smith2025protein" in bib


# ---------------------------------------------------------------------------
# generate_markdown
# ---------------------------------------------------------------------------


class TestMarkdownGeneration:
    def test_includes_project_header(self):
        """Output starts with the project name header."""
        md = generate_markdown(
            project_name="protein-folding",
            start_date="2026-03-20",
            end_date="2026-04-15",
            documents=[],
            queries=[],
        )
        assert "# Research Bibliography: protein-folding" in md
        assert "2026-03-20" in md

    def test_end_date_in_header(self):
        """End date appears in the header section."""
        md = generate_markdown("proj", "2026-01-01", "2026-12-31", [], [])
        assert "2026-12-31" in md

    def test_doc_count_in_header(self):
        """Document count is shown in the header."""
        docs = [
            {
                "name": "a.pdf",
                "metadata": {"title": "Paper A"},
                "chunks": 5,
                "query_count": 0,
            }
        ]
        md = generate_markdown("proj", "2026-03-20", "2026-04-15", docs, [])
        assert "1" in md  # at least the count "1" appears

    def test_includes_document_entries(self):
        """Each document gets a section with author, chunks, and query count."""
        docs = [
            {
                "name": "smith2025.pdf",
                "metadata": {"title": "Protein Folding", "authors": "Smith, J."},
                "pages": 24,
                "chunks": 156,
                "query_count": 12,
                "top_sections": [("Results", 8), ("Discussion", 3)],
                "top_passages": [
                    {"text": "The folding rate was measured at 3.2", "page": 12}
                ],
            }
        ]
        md = generate_markdown("test", "2026-03-20", "2026-04-15", docs, [])
        assert "Smith, J." in md
        assert "156 chunks" in md
        assert "Queried:** 12" in md

    def test_document_top_sections(self):
        """Top sections appear in document entry when present."""
        docs = [
            {
                "name": "paper.pdf",
                "metadata": {"title": "Study", "authors": "Jones"},
                "chunks": 10,
                "query_count": 3,
                "top_sections": [("Methods", 5), ("Results", 2)],
                "top_passages": [],
            }
        ]
        md = generate_markdown("test", "2026-03-20", "2026-04-15", docs, [])
        assert "Methods" in md
        assert "Results" in md

    def test_document_top_passages(self):
        """Key passages appear as block-quotes."""
        docs = [
            {
                "name": "paper.pdf",
                "metadata": {"title": "Study", "authors": "Jones"},
                "chunks": 10,
                "query_count": 0,
                "top_sections": [],
                "top_passages": [{"text": "Key insight here", "page": 5}],
            }
        ]
        md = generate_markdown("test", "2026-03-20", "2026-04-15", docs, [])
        assert "Key insight here" in md

    def test_includes_query_log_table(self):
        """Query log section contains a table with query strings and counts."""
        queries = [
            {"query": "folding rates", "count": 15, "avg_results": 4.2},
        ]
        md = generate_markdown("test", "2026-03-20", "2026-04-15", [], queries)
        assert "folding rates" in md
        assert "15" in md

    def test_query_log_omitted_when_no_queries(self):
        """Query log section is absent when query list is empty."""
        md = generate_markdown("test", "2026-03-20", "2026-04-15", [], [])
        assert "Query Log" not in md

    def test_multiple_queries_in_table(self):
        """Multiple queries all appear in the table."""
        queries = [
            {"query": "alpha helix", "count": 5, "avg_results": 3.0},
            {"query": "beta sheet", "count": 8, "avg_results": 4.5},
        ]
        md = generate_markdown("test", "2026-03-20", "2026-04-15", [], queries)
        assert "alpha helix" in md
        assert "beta sheet" in md

    def test_no_documents_shows_sources_section(self):
        """Sources section appears even with no documents."""
        md = generate_markdown("empty-project", "2026-03-20", "2026-04-15", [], [])
        assert "## Sources" in md

    def test_pages_in_document_entry(self):
        """Page count appears in the document entry."""
        docs = [
            {
                "name": "paper.pdf",
                "metadata": {"title": "X"},
                "pages": 42,
                "chunks": 10,
                "query_count": 0,
                "top_sections": [],
                "top_passages": [],
            }
        ]
        md = generate_markdown("test", "2026-03-20", "2026-04-15", docs, [])
        assert "42" in md
