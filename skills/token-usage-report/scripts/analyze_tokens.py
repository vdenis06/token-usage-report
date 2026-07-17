#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Claude token-usage analyzer.

Scans local Claude Code CLI logs (~/.claude/projects) and Claude Desktop
"Cowork" agent-mode logs, then produces a report of token consumption
broken down by model, day, month and project.

Cross-platform (Windows / macOS / Linux). Standard library only, plus
openpyxl for the .xlsx output (falls back to CSV if openpyxl is missing).

Usage:
    python analyze_tokens.py [--out FILE.xlsx] [--lang en|fr] [--tz ZONE]
                             [--since YYYY-MM-DD] [--path DIR ...] [--csv]

Nothing is sent anywhere: it only reads local files and writes one report.

Project: https://github.com/vdenis06/token-usage-report
License: MIT
"""
__version__ = "1.0.0"
import os, sys, json, glob, argparse, csv, hashlib, re
from datetime import datetime, timezone

TOKEN_FIELDS = ["input_tokens", "output_tokens",
                "cache_creation_input_tokens", "cache_read_input_tokens"]

# ---------------------------------------------------------------- i18n
STR = {
    "en": {
        "summary": "Summary", "by_model": "By model", "by_day": "By day",
        "by_month": "By month", "by_project": "By project",
        "project_x_model": "Project x model",
        "title": "Claude token consumption report",
        "period": "Period", "days": "active days", "messages": "assistant messages (deduplicated by id)",
        "tz": "Time zone", "sources": "Sources",
        "indicator": "Indicator", "tokens": "Tokens",
        "input": "Input (prompts)", "output": "Output (replies)",
        "cache_c": "Cache creation", "cache_r": "Cache read",
        "total_all": "TOTAL (all categories)",
        "note_cache": "Note: in agent mode the cache-read tokens dominate the total "
                      "(re-reading the cached context). Input/Output columns reflect real usage.",
        "note_proj": "Project note: CLI projects come from working-folder names; Cowork sessions "
                     "are grouped by workspace ('space') and named from that space's memory files.",
        "h_model": "Model", "h_date": "Date", "h_month": "Month",
        "h_source": "Source", "h_project": "Project / Space",
        "h_input": "Input", "h_output": "Output", "h_cc": "Cache creation",
        "h_cr": "Cache read", "h_total": "Total", "h_msgs": "Messages",
        "total": "TOTAL", "no_space": "Cowork - no workspace", "home": "~ (home)",
    },
    "fr": {
        "summary": "Résumé", "by_model": "Par modèle", "by_day": "Par jour",
        "by_month": "Par mois", "by_project": "Par projet",
        "project_x_model": "Projet x modèle",
        "title": "Relevé de consommation de tokens - Claude",
        "period": "Période", "days": "jours actifs", "messages": "messages assistant (dédupliqués par id)",
        "tz": "Fuseau", "sources": "Sources",
        "indicator": "Indicateur", "tokens": "Tokens",
        "input": "Input (prompts)", "output": "Output (réponses)",
        "cache_c": "Cache création", "cache_r": "Cache lecture",
        "total_all": "TOTAL (toutes catégories)",
        "note_cache": "Note : en mode agent, le cache lecture domine le total (relecture du contexte "
                      "mis en cache). Les colonnes Input/Output reflètent l'usage réel.",
        "note_proj": "Note projets : les projets CLI viennent des dossiers de travail ; les sessions "
                     "Cowork sont regroupées par espace ('space') et nommées via ses fichiers mémoire.",
        "h_model": "Modèle", "h_date": "Date", "h_month": "Mois",
        "h_source": "Source", "h_project": "Projet / Espace",
        "h_input": "Input", "h_output": "Output", "h_cc": "Cache création",
        "h_cr": "Cache lecture", "h_total": "Total", "h_msgs": "Messages",
        "total": "TOTAL", "no_space": "Cowork - sans espace", "home": "~ (home)",
    },
}
MONTHS = {
    "en": ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    "fr": ["", "janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."],
}

# ---------------------------------------------------------------- discovery
def default_roots():
    home = os.path.expanduser("~")
    roots = [os.path.join(home, ".claude", "projects")]
    candidates = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        candidates.append(os.path.join(appdata, "Claude", "local-agent-mode-sessions"))
    candidates += [
        os.path.join(home, "Library", "Application Support", "Claude", "local-agent-mode-sessions"),
        os.path.join(home, ".config", "Claude", "local-agent-mode-sessions"),
    ]
    roots += candidates
    return [r for r in roots if os.path.isdir(r)]

def iter_jsonl(root):
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            if f.endswith(".jsonl"):
                yield os.path.join(dp, f)

# ---------------------------------------------------------------- project names
_FM_CACHE = {}
def space_name_from_memory_dir(mem_dir):
    """Read a Cowork space's memory/*.md frontmatter and derive a project name."""
    if mem_dir in _FM_CACHE:
        return _FM_CACHE[mem_dir]
    name = None
    try:
        files = [f for f in os.listdir(mem_dir) if f.endswith(".md") and f != "MEMORY.md"]
    except Exception:
        files = []
    def front(path):
        try:
            txt = open(path, encoding="utf-8", errors="replace").read()
        except Exception:
            return {}
        m = re.match(r"^---\s*\n(.*?)\n---", txt, re.S)
        if not m:
            return {}
        fm = {}
        for line in m.group(1).splitlines():
            mm = re.match(r'\s*(name|description|type)\s*:\s*"?(.+?)"?\s*$', line)
            if mm:
                fm.setdefault(mm.group(1), mm.group(2))
        return fm
    def prettify(s):
        s = re.sub(r"\.md$", "", s.strip())
        s = re.sub(r"[-_]+", " ", s).strip()
        return s[:45].title() if s else None
    parsed = [(f, front(os.path.join(mem_dir, f))) for f in files]
    pool = [x for x in parsed if x[1].get("type") == "project"] or parsed
    for f, fm in pool:
        # prefer the short frontmatter name; fall back to a trimmed description
        cand = fm.get("name")
        if cand and not re.search(r"\s", cand):   # slug-like name -> prettify
            cand = prettify(cand)
        if not cand:
            desc = fm.get("description")
            cand = re.split(r"[–—:|]", desc)[0].strip()[:55] if desc else None
        if cand:
            name = cand
            break
    if not name and files:
        name = prettify(files[0])
    _FM_CACHE[mem_dir] = name
    return name

def decode_cli_project(folder, tr):
    home = os.path.basename(os.path.expanduser("~"))
    parts = [p for p in folder.split("-") if p]
    if home in parts:
        parts = parts[parts.index(home) + 1:]
    if not parts:
        return tr["home"]
    return " / ".join(parts[-3:])

def cow_project(path, tr):
    """Derive a project label for a Cowork session file."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                if d.get("type") == "system":
                    mp = (d.get("memory_paths") or {}).get("auto", "") or ""
                    if "spaces" in mp:
                        seg = mp.split("spaces")[1].strip("\\/").replace("\\", "/").split("/")[0]
                        if os.path.isdir(mp):
                            nm = space_name_from_memory_dir(mp)
                            if nm:
                                return nm
                        return "Cowork - " + seg[:8]
                    return tr["no_space"]
    except Exception:
        pass
    return tr["no_space"]

# ---------------------------------------------------------------- parse
def parse_ts(d, msg):
    for v in (d.get("timestamp"), (msg or {}).get("timestamp"), d.get("_audit_timestamp")):
        if not v:
            continue
        try:
            dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except Exception:
            continue
    return None

def collect(roots, tz, tr):
    records = {}
    for root in roots:
        is_cli = root.replace("\\", "/").rstrip("/").endswith(".claude/projects")
        if is_cli:
            for folder in os.listdir(root):
                fp = os.path.join(root, folder)
                if not os.path.isdir(fp):
                    continue
                proj = decode_cli_project(folder, tr)
                for f in glob.glob(os.path.join(fp, "*.jsonl")):
                    _scan(f, "CLI", proj, records)
        else:
            for f in iter_jsonl(root):
                _scan(f, "Cowork", cow_project(f, tr), records)
    for r in records.values():
        if r["dt"] is not None:
            r["dt"] = r["dt"].astimezone(tz)
    return [r for r in records.values() if r["dt"] is not None]

def _scan(path, source, project, records):
    try:
        fh = open(path, encoding="utf-8", errors="replace")
    except Exception:
        return
    with fh:
        for line in fh:
            try:
                d = json.loads(line)
            except Exception:
                continue
            if d.get("type") != "assistant":
                continue
            m = d.get("message")
            if not isinstance(m, dict):
                continue
            u = m.get("usage")
            if not isinstance(u, dict):
                continue
            mid = m.get("id") or d.get("uuid")
            if not mid:
                mid = hashlib.md5((path + line[:120]).encode()).hexdigest()
            key = mid
            toks = {k: int(u.get(k) or 0) for k in TOKEN_FIELDS}
            dt = parse_ts(d, m)
            if key in records:
                r = records[key]
                for k in TOKEN_FIELDS:
                    if toks[k] > r[k]:
                        r[k] = toks[k]
                if dt and not r["dt"]:
                    r["dt"] = dt
            else:
                rec = dict(toks)
                rec.update({"source": source, "project": project,
                            "model": m.get("model") or "unknown", "dt": dt})
                records[key] = rec

# ---------------------------------------------------------------- aggregation
def total(r):
    return sum(r[k] for k in TOKEN_FIELDS)

def agg(rows, keyfn):
    out = {}
    for r in rows:
        k = keyfn(r)
        a = out.setdefault(k, {"input": 0, "output": 0, "cc": 0, "cr": 0, "tot": 0, "n": 0})
        a["input"] += r["input_tokens"]; a["output"] += r["output_tokens"]
        a["cc"] += r["cache_creation_input_tokens"]; a["cr"] += r["cache_read_input_tokens"]
        a["tot"] += total(r); a["n"] += 1
    return out

# ---------------------------------------------------------------- output
def build_xlsx(rows, out_path, lang, tzname):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    tr = STR[lang]
    FNAME = "Arial"
    HDR_FILL = PatternFill("solid", fgColor="1F3864")
    HDR_FONT = Font(name=FNAME, bold=True, color="FFFFFF", size=10)
    TITLE = Font(name=FNAME, bold=True, size=14, color="1F3864")
    SUB = Font(name=FNAME, italic=True, size=9, color="555555")
    TOTF = PatternFill("solid", fgColor="D9E1F2")
    TOTFONT = Font(name=FNAME, bold=True, size=10)
    CELL = Font(name=FNAME, size=10)
    thin = Side(style="thin", color="BFBFBF")
    BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
    NUM = "#,##0"

    def header(ws, row, n):
        for c in range(1, n + 1):
            cell = ws.cell(row=row, column=c)
            cell.fill = HDR_FILL; cell.font = HDR_FONT; cell.border = BORDER
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    def table(ws, start, headers, data, num_from=2):
        r = start
        for j, h in enumerate(headers, 1):
            ws.cell(row=r, column=j, value=h)
        header(ws, r, len(headers)); r += 1
        for row in data:
            for j, v in enumerate(row, 1):
                cell = ws.cell(row=r, column=j, value=v)
                cell.font = CELL; cell.border = BORDER
                if j >= num_from and isinstance(v, (int, float)):
                    cell.number_format = NUM
                    cell.alignment = Alignment(horizontal="right")
            r += 1
        ws.cell(row=r, column=1, value=tr["total"]).font = TOTFONT
        ws.cell(row=r, column=1).fill = TOTF; ws.cell(row=r, column=1).border = BORDER
        for j in range(num_from, len(headers) + 1):
            s = sum(row[j - 1] for row in data if isinstance(row[j - 1], (int, float)))
            cell = ws.cell(row=r, column=j, value=int(s))
            cell.font = TOTFONT; cell.fill = TOTF; cell.border = BORDER
            cell.number_format = NUM; cell.alignment = Alignment(horizontal="right")
        for j in range(2, num_from):
            ws.cell(row=r, column=j).fill = TOTF; ws.cell(row=r, column=j).border = BORDER

    def widths(ws, w):
        for col, x in w.items():
            ws.column_dimensions[col].width = x

    wb = Workbook()
    dates = sorted(set(r["dt"].strftime("%Y-%m-%d") for r in rows))
    THEAD = [tr["h_input"], tr["h_output"], tr["h_cc"], tr["h_cr"], tr["h_total"], tr["h_msgs"]]

    ws = wb.active; ws.title = tr["summary"]
    ws["A1"] = tr["title"]; ws["A1"].font = TITLE
    ws["A2"] = f"{tr['period']} : {dates[0]} -> {dates[-1]}  ·  {len(dates)} {tr['days']}  ·  {len(rows)} {tr['messages']}"
    ws["A2"].font = SUB
    ws["A3"] = f"{tr['tz']} : {tzname}  ·  {tr['sources']} : Claude Code CLI + Cowork"
    ws["A3"].font = SUB
    r = 5
    ws.cell(row=r, column=1, value=tr["indicator"]); ws.cell(row=r, column=2, value=tr["tokens"])
    header(ws, r, 2); r += 1
    kpis = [
        (tr["input"], sum(x["input_tokens"] for x in rows)),
        (tr["output"], sum(x["output_tokens"] for x in rows)),
        (tr["cache_c"], sum(x["cache_creation_input_tokens"] for x in rows)),
        (tr["cache_r"], sum(x["cache_read_input_tokens"] for x in rows)),
        (tr["total_all"], sum(total(x) for x in rows)),
    ]
    for name, val in kpis:
        ws.cell(row=r, column=1, value=name).font = CELL
        c = ws.cell(row=r, column=2, value=int(val)); c.font = CELL; c.number_format = NUM
        ws.cell(row=r, column=1).border = BORDER; c.border = BORDER
        if name.startswith(tr["total_all"][:5]):
            for cc in (1, 2):
                ws.cell(row=r, column=cc).font = TOTFONT; ws.cell(row=r, column=cc).fill = TOTF
        r += 1
    r += 1
    ws.cell(row=r, column=1, value=tr["note_cache"]).font = SUB
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6); r += 1
    ws.cell(row=r, column=1, value=tr["note_proj"]).font = SUB
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
    widths(ws, {"A": 46, "B": 18})

    def emit(sheet, first_header, keyfn, sort="tot", labelfn=None):
        ws = wb.create_sheet(sheet)
        ws["A1"] = sheet; ws["A1"].font = TITLE
        a = agg(rows, keyfn)
        items = sorted(a.items(), key=lambda kv: (kv[0] if sort == "key" else -kv[1]["tot"]))
        data = []
        for k, v in items:
            label = labelfn(k) if labelfn else k
            data.append([label, v["input"], v["output"], v["cc"], v["cr"], v["tot"], v["n"]])
        table(ws, 3, [first_header] + THEAD, data)
        widths(ws, {"A": 34, "B": 14, "C": 14, "D": 16, "E": 16, "F": 16, "G": 12})

    emit(tr["by_model"], tr["h_model"], lambda r: r["model"])
    emit(tr["by_day"], tr["h_date"], lambda r: r["dt"].strftime("%Y-%m-%d"), sort="key")
    ml = MONTHS[lang]
    emit(tr["by_month"], tr["h_month"],
         lambda r: r["dt"].strftime("%Y-%m"), sort="key",
         labelfn=lambda ym: f"{ml[int(ym.split('-')[1])]} {ym.split('-')[0]}")

    ws = wb.create_sheet(tr["by_project"]); ws["A1"] = tr["by_project"]; ws["A1"].font = TITLE
    a = agg(rows, lambda r: (r["source"], r["project"]))
    items = sorted(a.items(), key=lambda kv: -kv[1]["tot"])
    data = [[k[0], k[1], v["input"], v["output"], v["cc"], v["cr"], v["tot"], v["n"]] for k, v in items]
    table(ws, 3, [tr["h_source"], tr["h_project"]] + THEAD, data, num_from=3)
    widths(ws, {"A": 10, "B": 34, "C": 14, "D": 14, "E": 16, "F": 16, "G": 16, "H": 12})

    ws = wb.create_sheet(tr["project_x_model"]); ws["A1"] = tr["project_x_model"]; ws["A1"].font = TITLE
    a = agg(rows, lambda r: (r["project"], r["model"]))
    items = sorted(a.items(), key=lambda kv: -kv[1]["tot"])
    data = [[k[0], k[1], v["input"], v["output"], v["cc"], v["cr"], v["tot"]] for k, v in items]
    table(ws, 3, [tr["h_project"], tr["h_model"], tr["h_input"], tr["h_output"], tr["h_cc"], tr["h_cr"], tr["h_total"]],
          data, num_from=3)
    widths(ws, {"A": 34, "B": 24, "C": 14, "D": 14, "E": 16, "F": 16, "G": 16})

    for w in wb.worksheets:
        w.sheet_view.showGridLines = False
    wb.save(out_path)

def build_csv(rows, out_path):
    with open(out_path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["source", "project", "model", "datetime", "date", "month",
                    "input", "output", "cache_creation", "cache_read", "total"])
        for r in sorted(rows, key=lambda r: r["dt"]):
            w.writerow([r["source"], r["project"], r["model"], r["dt"].isoformat(),
                        r["dt"].strftime("%Y-%m-%d"), r["dt"].strftime("%Y-%m"),
                        r["input_tokens"], r["output_tokens"],
                        r["cache_creation_input_tokens"], r["cache_read_input_tokens"], total(r)])

# ---------------------------------------------------------------- main
def resolve_tz(name):
    if name:
        try:
            from zoneinfo import ZoneInfo
            return ZoneInfo(name), name
        except Exception:
            sys.stderr.write(f"[warn] unknown tz '{name}', using system local time\n")
    dt = datetime.now().astimezone()
    return dt.tzinfo, (str(dt.tzinfo) if dt.tzinfo else "local")

def main():
    ap = argparse.ArgumentParser(description="Analyze local Claude token usage.")
    ap.add_argument("--out", default="claude_token_usage.xlsx")
    ap.add_argument("--lang", choices=["en", "fr"], default="en")
    ap.add_argument("--tz", default=None, help="IANA zone, e.g. Europe/Paris. Default: system local.")
    ap.add_argument("--since", default=None, help="Only include dates >= YYYY-MM-DD")
    ap.add_argument("--path", action="append", default=[], help="Extra log root(s) to scan")
    ap.add_argument("--csv", action="store_true", help="Also/instead emit CSV")
    args = ap.parse_args()

    tr = STR[args.lang]
    tz, tzname = resolve_tz(args.tz)
    roots = default_roots() + [p for p in args.path if os.path.isdir(p)]
    if not roots:
        sys.stderr.write("No Claude log directories found. Use --path to point at one.\n")
        sys.exit(2)
    print("Scanning:")
    for r in roots:
        print("  -", r)
    rows = collect(roots, tz, tr)
    if args.since:
        rows = [r for r in rows if r["dt"].strftime("%Y-%m-%d") >= args.since]
    if not rows:
        sys.stderr.write("No assistant token records found.\n")
        sys.exit(3)

    grand = sum(total(r) for r in rows)
    print(f"{len(rows)} messages | total tokens: {grand:,}")

    out = args.out
    made = []
    if args.csv or out.lower().endswith(".csv"):
        csv_path = out if out.lower().endswith(".csv") else os.path.splitext(out)[0] + ".csv"
        build_csv(rows, csv_path); made.append(csv_path)
    if not out.lower().endswith(".csv"):
        try:
            build_xlsx(rows, out, args.lang, tzname); made.append(out)
        except ImportError:
            csv_path = os.path.splitext(out)[0] + ".csv"
            sys.stderr.write("openpyxl not installed; wrote CSV instead.\n")
            build_csv(rows, csv_path); made.append(csv_path)
    print("Wrote:", ", ".join(made))

if __name__ == "__main__":
    main()
