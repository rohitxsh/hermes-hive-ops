---
name: documents
description: Use when you need the content of a PDF, Word, PowerPoint, Excel, HTML or image document (PRDs, specs, contracts, statements, papers, screenshots of text), especially with tables, multi-column layouts or scanned pages; converts it locally to Markdown you can search.
version: 0.1.0
author: Hermes Agent
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [pdf, docx, pptx, ocr, tables, markdown, documents]
---

# Documents (local Docling)

`docling-convert` turns a document into Markdown with the Docling service on this machine. It makes no model calls,
and nothing leaves the machine except fetching a URL you give it. It keeps headings, lists and tables, and reads
scanned pages with OCR.

```
docling-convert FILE|URL [--out PATH] [--ocr] [--accurate-tables] [--json]
```

- It writes `~/work/tmp/docling/<name>.md` (or `--out`) and prints one summary line: characters, headings, table rows.
  It never prints the content.
- **Read the result with search, not whole:** `grep -n` for the section you need, then `read_file` with offset and
  limit. A 9-page paper is about 35k characters and a PRD can be 60k.
- `--ocr` forces OCR on every page, for scans or PDFs whose copied text comes out garbled.
- `--accurate-tables` is slower but gives better structure for complex or merged-cell tables.
- `--json` gives Docling's structured JSON (pages, bounding boxes) when you need positions rather than text.

## When to use it

- Any PDF, DOCX, PPTX or XLSX you need to understand or quote, before trying a plain text extractor.
- Documents shared in chat: save the file first, then convert it.
- Web pages: use web extraction. Use this only when the link is a document file.

## Notes

- It runs on CPU, so a long PDF takes 1–3 minutes. Run it once, keep the `.md`, and re-convert only if the
  document changes.
- If it says the service didn't answer, the `agent-worker@docling` service is down: report it to the assistant
  rather than working around it.
- Output in `~/work/tmp/docling/` is scratch and is cleaned after 2 days; copy anything you need to keep into the
  project's docs.
