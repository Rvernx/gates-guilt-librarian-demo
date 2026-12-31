# Novel Studio + Librarian V2 | Salt Sea

An offline story reference engine for writers. Query two fictional residents of a floating archipelago and inspect the note and line behind each answer.

## Installation and demo

Use Python 3.15 with SQLite FTS5. All imports use the standard library. From this directory run

```powershell
python -B test_demo.py
python -B studio.py
python -B -m Engine index
python -B -m Engine ask "Who is Vela Moss?"
```

Vela repairs cloud ferries. Try Orrin Reed next. JSON responses include evidence and an index revision. Use `index --audit` to hash every note or `index --rebuild` to reparse all notes.

Set LIB_VAULT to a synthetic subfolder relative to Test-Vault and LIB_DB to a distinct .sqlite filename under Index before running both commands. Each database binds to one corpus. Use Python 3.15 on Windows for the tested configuration.

## Architecture

The CLI passes Markdown through a flat frontmatter parser. Ingest records aliases, links and evidence in SQLite inside a transaction. A savepoint isolates malformed notes. Incremental builds compare timestamps and sizes before hashing changed files.

The router resolves names within canon and continuity filters. Retrieval reads a committed snapshot and returns excerpts with source locations. The process caches results by revision. The demo focuses on character introductions. Studio uses Tk and a single worker to refresh the index and query Librarian while the draft stays editable. Drafts exist in memory until the window closes. The session editor omits the full Qt workflow, artwork and publishing tools.

## Optional AI Explanation

Quick Answer runs offline. For AI Explanation, run Ollama locally with an installed qwen3:4b-instruct-2507-q4_K_M model. Set LIB_MODEL to another installed local Qwen tag if desired. Clicking AI Explanation sends the question and up to 12 numbered evidence cards to the loopback Ollama generate endpoint on port 11434. The client checks returned citation IDs and keeps the deterministic answer on failure. Check generated claims against the displayed excerpts.

## Demo walkthrough

Ask "Who is Orrin Reed?" and compare the cited line with the note. Ask about Zint to see the missing-evidence response. To try a separate corpus, create Test-Vault/Sample with synthetic notes following the bundled frontmatter format. In PowerShell set `$env:LIB_VAULT = "Sample"` and `$env:LIB_DB = "sample.sqlite"` before launching Studio. Keep generated Index files out of distribution.
