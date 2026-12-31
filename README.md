# Librarian V2 for Novel Studio

Ask **"Who is Vela Moss?"** and follow the answer back to [line 10 of her note](<Test-Vault/Vela Moss.md#L10>). Librarian reads structured Markdown, answers from local SQLite records and shows the passages behind each result. The two fictional residents of the Salt Sea make the entire example inspectable.

This public edition pairs a Python CLI with a lightweight Tkinter writing desk. **Drafts last only for the current session.** Copy your work before closing Studio. The private production system includes a full Qt editor, persistent drafting and publishing workflows, artwork tools and live-vault administration. Those components and their data are excluded here.

![Librarian architecture showing indexing, deterministic retrieval and optional local generation](architecture.png)

## Install and run

Use a Python installation with Tk and SQLite FTS5. The tested environment was Windows with Python 3.15 and SQLite 3.53.4. The core uses the standard library. Extract the repository into a writable folder, open PowerShell there and run these checks.

```powershell
python -B -c "import sqlite3, tkinter; sqlite3.connect(':memory:').execute('CREATE VIRTUAL TABLE probe USING fts5(body)'); print('FTS5 available')"
python -B test_demo.py -v
python -B -m Engine index
python -B -m Engine ask "Who is Vela Moss?"
python -B -m Engine ask "Who is Zint?"
python -B studio.py
```

Vela repairs cloud ferries above the Salt Sea. Look for `used_model: false` and the path, line, excerpt and file digest in the JSON evidence. Zint has no matching record, so the response has status `unknown` and an empty evidence list. In Studio, choose **Quick Answer** and compare the numbered excerpt with the note. Try "Who is Orrin Reed?" next.

## Architecture

```mermaid
flowchart TD
    V[Synthetic Markdown vault] --> I[Incremental indexer]
    C[CLI index] --> I
    S[Studio worker] -->|Refresh before asking| I
    I -->|Commit revision| D[(SQLite tables and FTS5)]
    S -->|After refresh| R[Question router]
    Q[CLI ask] --> R
    R --> T[Scoped retrieval]
    D -->|Read snapshot| T
    T --> A[Quick Answer with evidence]
    A --> J[CLI JSON]
    A --> U[Studio answer and source lines]
    A -->|Studio AI request with evidence| O[Local Ollama and Qwen]
    O --> H{Valid response and citation IDs?}
    H -->|Yes| E[Explanation with numbered references]
    E --> U
    H -->|Failure| U
```

### How a note becomes evidence

1. **Incremental indexing.** The indexer skips files with unchanged size and modification time. It hashes candidates, reuses identical content and removes deleted notes. A transaction commits the update. Savepoints isolate malformed notes. Run `python -B -m Engine index --audit` to catch changes that preserve size and timestamp. Use `python -B -m Engine index --rebuild` to reparse everything.
2. **Deterministic retrieval.** Studio refreshes the index before querying. CLI `ask` reads the latest committed snapshot, so run `index` after changing the corpus. The router uses question patterns, names and aliases to select a query. The default scope is confirmed canon and standalone continuity. CLI filters include `--canon`, `--continuity` and `--volume`. The in-process cache keys answers by database instance, revision, scope and normalized question.
3. **SQLite FTS5.** Structured questions can use relational tables directly. Mention searches combine full-text phrase matches with explicit mention keys, filter eligible passages and group hits by note. FTS5 indexes text for lexical search. Quick Answer requires no embedding service or model.
4. **Citations.** Each selected source ID resolves to a note path, line, heading, evidence tier, excerpt and digest. Studio numbers the passages so readers can trace a claim back to Markdown. A line number describes the indexed revision.

## Configuration

Defaults work with the bundled notes. For a separate experiment, create a subfolder named `Sample` under `Test-Vault` and add synthetic Markdown following the examples with unique entity IDs. Set these variables in a fresh PowerShell session before starting the program.

```powershell
$env:LIB_VAULT = "Sample"
$env:LIB_DB = "sample.sqlite"
python -B -m Engine index
python -B studio.py
```

`LIB_VAULT` defaults to the root of `Test-Vault`. Keep each SQLite file directly under `Index` with a distinct `.sqlite` name. The default is `demo.sqlite`. Each database binds to one resolved vault path. Open a fresh shell to return to defaults.

### Optional local explanation

With Ollama running and the model already installed, use the following commands to check the model list and start Studio.

```powershell
ollama list
$env:LIB_MODEL = "qwen3:4b-instruct-2507-q4_K_M"
python -B studio.py
```

Choose **AI Explanation** for a question with evidence. The default tag above can be replaced with another installed local Qwen tag. Studio sends the question and numbered evidence cards to `127.0.0.1:11434/api/generate`. It skips generation when the package exceeds 12 cards or 4,500 UTF-8 bytes. The client checks the returned explanation and citation IDs, then appends references. An unavailable server or invalid citation triggers a Quick Answer fallback. A valid ID establishes that a passage exists. Compare the generated wording with the excerpt to judge whether it supports the claim.

## Validation and benchmark limits

All three tests passed in 0.092 seconds on the review machine.

| Test | What it checks |
| --- | --- |
| `test_snapshot` | Initial indexing, unchanged audit, cited introduction and unknown entity |
| `test_boundary` | Rejection of a vault outside the permitted area |
| `test_explanation` | Mocked valid and invalid citation IDs and a refused connection |

A fresh CLI run parsed two notes with zero malformed records and zero duplicate IDs. An unchanged audit reparsed zero notes and kept revision 1. A separate live Studio check returned the same Vela source at line 10 for Quick Answer and local Qwen.

The elapsed time covers the unit suite, including a mocked model. Two short notes cannot establish indexing throughput, retrieval accuracy across a large collection, memory use or model latency. No production benchmark is included.
