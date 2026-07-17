---
name: token-usage-report
description: "Build a detailed report of LOCAL Claude token consumption from on-disk logs (Claude Code CLI ~/.claude and Claude Desktop 'Cowork' agent-mode sessions), broken down by model, by day, by month and by project. Use when the user asks about their token usage/consumption, e.g. 'how many tokens have I used', 'token usage report', 'tokens by model/day/project', or in French 'relevé/consommation de tokens', 'combien de tokens', 'tokens par modèle/jour/projet'. Produces an .xlsx (or .csv fallback). Reads local files only; sends nothing anywhere."
---

# Claude token-usage report

Generate a spreadsheet of the user's **local** Claude token consumption, broken
down by **model**, **day**, **month** and **project**. It parses the JSONL logs
Claude writes to disk and deduplicates streamed usage events by message id.

## When to use

Trigger when the user wants to know how many tokens they've consumed, or wants a
usage breakdown — in English or French. Examples: "token usage report", "tokens
by model this month", "consommation de tokens par projet", "combien de tokens
j'ai utilisé".

This measures **local client logs**, not billing. It does not cover the Anthropic
Console/API usage (needs an Admin API key) or the claude.ai subscription (no
detailed export). Say so if the user expects billing figures.

## Requirements

- **Python 3.9+** (uses only the standard library; `zoneinfo` for `--tz`).
- **openpyxl** for the `.xlsx` output. If it's missing, the script automatically
  writes a `.csv` instead. To get the Excel file, install it first:
  `python -m pip install openpyxl`.
- **Access to the user's real home directory**, because the logs live there:
  - Claude Code CLI: `~/.claude/projects/`
  - Claude Desktop (Cowork): the app's `local-agent-mode-sessions/` folder
    (`%APPDATA%\Claude\...` on Windows, `~/Library/Application Support/Claude/...`
    on macOS, `~/.config/Claude/...` on Linux).

  In **Claude Code**, run the script with the normal shell (Bash) — it already
  runs on the user's machine. In **Cowork**, the sandboxed shell usually can't
  see `~/.claude`; run the script through a local-shell tool such as Desktop
  Commander, or pass a mounted folder with `--path`.

## How to run

```bash
python scripts/analyze_tokens.py --out claude_token_usage.xlsx --lang en
```

Common options:

- `--lang en|fr` — language of the report labels/sheets (default `en`).
- `--tz Europe/Paris` — IANA time zone for day/month bucketing (default: system local).
- `--since 2026-01-01` — only include records on/after this date.
- `--path DIR` — add an extra log root to scan (repeatable). Useful in Cowork
  when the logs are mounted somewhere non-standard.
- `--out report.csv` or `--csv` — emit CSV instead of / in addition to xlsx.

After running, hand the produced file to the user (in Cowork, present it so they
can open it).

## Output

One workbook with these sheets: **Summary**, **By model**, **By day**,
**By month**, **By project**, **Project x model**. Each token category is a
column — Input, Output, Cache creation, Cache read, Total — plus a Messages
count and a TOTAL row.

## Notes on interpretation

- In agent mode, **cache-read** tokens dominate the Total (the cached context is
  re-read on almost every step). Point users to the **Input/Output** columns for
  "real" usage.
- **Project names**: CLI projects come from the working-folder name; Cowork
  sessions are grouped by workspace ("space") and named from that space's memory
  files. Spaces with no memory files show as `Cowork - <id>`; sessions with no
  space show as `Cowork - no workspace`.

## Privacy

The script only **reads** local log files and writes a single report file. It
makes no network calls and includes no message content — only per-message token
counts, timestamps, model names and project/space labels.
