# token-usage-report

Report your **local** Claude token consumption — by **model**, **day**, **month**
and **project** — from the JSONL logs Claude writes on disk. No API key, no MCP,
no network access: it only reads local files and writes one report.

Rapporte ta consommation de tokens Claude **en local** — par **modèle**, **jour**,
**mois** et **projet** — à partir des logs JSONL écrits sur le disque. Sans clé
API, sans MCP, sans accès réseau.

[![CI](https://github.com/vdenis06/token-usage-report/actions/workflows/ci.yml/badge.svg)](https://github.com/vdenis06/token-usage-report/actions/workflows/ci.yml) ![version](https://img.shields.io/badge/version-1.0.0-blue) ![license](https://img.shields.io/badge/license-MIT-green) ![python](https://img.shields.io/badge/python-3.9%2B-yellow)

![token-usage-report report preview](docs/screenshot.png)

---

## What it does / Ce que ça fait

Scans two log sources and aggregates per-message token usage (deduplicated by
message id):

- **Claude Code CLI** — `~/.claude/projects/`
- **Claude Desktop "Cowork"** — `local-agent-mode-sessions/` (OS-specific path)

Output workbook sheets: `Summary`, `By model`, `By day`, `By month`,
`By project`, `Project x model`. Columns: Input, Output, Cache creation, Cache
read, Total, Messages — with a TOTAL row on every sheet.

## Install

### As a Claude Code / Cowork plugin

From the Claude Code prompt:

```
/plugin marketplace add vdenis06/token-usage-report
/plugin install token-usage-report@token-usage-report
```

In **Cowork**, install the packaged `token-usage-report.plugin` (or `.skill`)
from a release via the app's install button.

### As a standalone script

```bash
git clone https://github.com/vdenis06/token-usage-report
cd token-usage-report
python -m pip install openpyxl   # optional: enables .xlsx (CSV works without it)
python skills/token-usage-report/scripts/analyze_tokens.py --lang en
```

## Usage

```bash
python analyze_tokens.py --out token_usage.xlsx --lang en
# French labels + Paris time zone:
python analyze_tokens.py --lang fr --tz Europe/Paris
```

| Option | Default | Meaning |
|---|---|---|
| `--out` | `claude_token_usage.xlsx` | Output file (`.xlsx` or `.csv`) |
| `--lang` | `en` | Report language: `en` or `fr` |
| `--tz` | system local | IANA zone for day/month buckets, e.g. `Europe/Paris` |
| `--since` | — | Keep dates `>=` `YYYY-MM-DD` |
| `--path` | — | Extra log root(s) to scan (repeatable) |
| `--csv` | off | Emit CSV (auto-fallback if `openpyxl` is missing) |

## Where to run / Où l'exécuter

- **Claude Code**: runs on your machine directly — just run it.
- **Cowork**: the sandbox can't see `~/.claude`; run it through a local-shell
  tool (e.g. Desktop Commander) or point `--path` at a mounted folder.

## Notes on interpretation

- In agent mode, **cache-read** tokens dominate the Total (the cached context is
  re-read on almost every step). Look at **Input/Output** for "real" usage.
- **Project names**: CLI projects come from the working-folder name; Cowork
  sessions are grouped by workspace ("space") and named from that space's memory
  files. Spaces with no memory files show as `Cowork - <id>`; sessions with no
  space show as `Cowork - no workspace`.

## Scope / Portée

Measures **local client logs only** — not Anthropic Console/API billing (needs an
Admin API key) and not the claude.ai subscription (no detailed export).

## Privacy / Confidentialité

Reads local logs, writes one report. No network calls. No message content — only
token counts, timestamps, model names and project labels.

## Repository layout

```
token-usage-report/
├── .claude-plugin/
│   ├── plugin.json         # plugin manifest (v1.0.0)
│   └── marketplace.json    # single-plugin marketplace listing
├── skills/token-usage-report/
│   ├── SKILL.md            # skill definition (triggers, usage)
│   └── scripts/analyze_tokens.py
├── CHANGELOG.md
├── LICENSE
└── README.md
```

## Contributing

Issues and PRs welcome. Please keep the script dependency-light (standard library
plus optional `openpyxl`) and cross-platform.

## License

[MIT](LICENSE) © 2026 vdenis06
