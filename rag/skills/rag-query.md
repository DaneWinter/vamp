---
name: rag-query
description: Query RAG for previously ingested research instead of re-reading full documents. Trigger when synthesizing, comparing, or citing previously ingested research.
---

When you need to reference previously ingested research material, query the RAG instead of re-reading full documents or re-fetching from the web.

## When to trigger
- User asks to synthesize, compare, or summarize research
- You need to cite a previously read paper
- Cross-document reasoning is needed
- The user references content that was previously ingested

## Workflow
1. Call `rag_status` to confirm an active project exists
2. For broad questions: call `rag_query` with the question
3. For single-document questions: call `rag_query_document` with document name and question
4. Include citations in your response using the returned metadata
5. If a chunk needs more context, call `rag_get_chunk` with the chunk ID

## Citation format
Always cite sources when using RAG-retrieved content:
- Single source: "The folding rate was 3.2 μs⁻¹ (Smith et al., 2025, p. 12)"
- Multiple sources: "(Smith, 2025; Chen, 2024)"
- Use the `citation.formatted` field from query results

## Prefer RAG over re-fetching
If the content has already been ingested, query the RAG rather than:
- Re-downloading papers from the web
- Re-reading entire PDF files into context
- Re-running web searches for previously found content
