# Changelog

All notable changes to this project are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-07-17

### Added
- Initial public release.
- Scans local Claude Code CLI logs (`~/.claude/projects`) and Claude Desktop
  "Cowork" agent-mode logs (OS-specific path).
- Per-message token usage, deduplicated by message id.
- Report sheets: Summary, By model, By day, By month, By project, Project x model.
- Token columns: Input, Output, Cache creation, Cache read, Total, plus Messages
  count and a TOTAL row on every sheet.
- Project-name resolution: CLI working-folder names and Cowork "space" memory
  frontmatter.
- Bilingual report labels (`--lang en|fr`), time-zone option (`--tz`), date
  filter (`--since`), extra roots (`--path`), and CSV fallback/output (`--csv`).
- Packaged as a Cowork skill and as a Claude Code / Cowork plugin.

[1.0.0]: https://github.com/vdenis06/token-usage-report/releases/tag/v1.0.0
