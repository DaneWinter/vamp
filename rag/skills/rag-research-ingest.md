---
name: rag-research-ingest
description: Auto-ingest research documents into RAG when Claude performs research. Trigger when downloading papers, web search results, or reading user-provided research documents.
---

When you retrieve useful research content, ingest it into the active RAG project.

## When to trigger
- After downloading a paper via paper-search, arxiv, biorxiv, or pubmed tools
- After a web search returns substantive research content
- When the user provides a document for analysis
- When reading a local PDF, CSV, or markdown file for research purposes

## Workflow
1. Check if a RAG project is active: call `rag_status` MCP tool
2. If no active project, skip ingestion silently
3. For files: call `rag_ingest` with the file path
4. For web content: call `rag_ingest_text` with the content and source URL as the source label
5. Extract metadata when possible (title, authors, DOI) and pass to ingestion

## Do NOT trigger when
- No RAG project is active (check rag_status first)
- The document is code, not research
- The content is transient (error messages, status output, CLI help)
