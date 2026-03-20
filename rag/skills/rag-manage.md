---
name: rag-manage
description: Manage RAG project lifecycle. Trigger when user wants to init, resume, freeze, close, or check status of RAG projects.
---

Help the user manage RAG projects using the vamp-rag MCP tools.

## When to trigger
- User says "start a RAG project", "init RAG", "enable RAG"
- User says "close the RAG", "archive research", "generate bibliography"
- User says "freeze", "thaw", "suspend", or "resume" a RAG project
- User asks about RAG project status or lists projects

## Init
1. Ask for project name if not provided
2. Call `rag_init_project` with the name
3. Confirm creation and show status

## Close
1. Call `rag_bibliography` to preview what will be generated
2. Show the user what documents will be in the bibliography
3. Ask if they want to delete the dataset (free space) or keep it (suspended)
4. Call `rag_close_project` with their choice
5. Mention the output files: docs/research-bibliography.bib and docs/research-bibliography.md

## Freeze
1. Explain: "Freezing saves project metadata and frees RAGFlow resources. Thawing restores the project in a few minutes."
2. Call `rag_freeze_project`
3. Report success and frozen export location

## Status
1. Call `rag_status` and `rag_list_projects`
2. Present in a readable format with status icons
