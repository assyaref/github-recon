"""MODULE 10 — EXPORT CENTER: JSON, CSV, TXT and HTML reports."""
from __future__ import annotations

import csv
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Sequence

from config.settings import APP_NAME, BRAND, FOOTER, VERSION
from core.context import AppContext
from core.security import redact
from ui.components import ask_choice, console, error, header, info, ok, pause, warn
from utils.helpers import now_stamp, slugify

FORMATS = ("json", "csv", "txt", "html")


def _columns(records: Sequence[dict[str, Any]]) -> list[str]:
    cols: list[str] = []
    for r in records:
        for k in r:
            if k not in cols:
                cols.append(k)
    return cols


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ", ".join(str(v) for v in value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _clean(records: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Defensive: make sure no credential-looking string ever lands in an export."""
    return [{k: redact(v) if isinstance(v, str) else v for k, v in r.items()} for r in records]


def export_json(records, path: Path, meta: dict) -> Path:
    payload = {"meta": meta, "count": len(records), "records": records}
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return path


def export_csv(records, path: Path, meta: dict) -> Path:
    cols = _columns(records)
    with path.open("w", newline="", encoding="utf-8-sig") as fh:  # BOM so Excel reads UTF-8
        writer = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        writer.writeheader()
        for r in records:
            writer.writerow({c: _cell(r.get(c)) for c in cols})
    return path


def export_txt(records, path: Path, meta: dict) -> Path:
    lines = [
        "=" * 72,
        f"  {BRAND} | {APP_NAME} v{VERSION}",
        f"  REPORT : {meta['label']}",
        f"  TYPE   : {meta['kind']}   RECORDS: {len(records)}",
        f"  DATE   : {meta['generated_at']}",
        "=" * 72,
        "",
    ]
    cols = _columns(records)
    width = max((len(c) for c in cols), default=0)
    for i, r in enumerate(records, 1):
        lines.append(f"[{i:03d}] " + "-" * 64)
        for c in cols:
            lines.append(f"  {c.upper().ljust(width)} : {_cell(r.get(c))}")
        lines.append("")
    lines += ["-" * 72, f"  {FOOTER}", "-" * 72, ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{ --bg:#050805; --panel:#0b120b; --green:#00ff41; --dgreen:#0f8a2e; --cyan:#00e5ff;
          --blue:#1e90ff; --text:#d7ffd7; --muted:#5f875f; --pink:#ff5f87; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--text);
         font:13px/1.5 "Cascadia Mono","Consolas","Courier New",monospace; }}
  header {{ padding:28px 32px; border-bottom:2px solid var(--dgreen);
           background:linear-gradient(180deg,#0a160a,#050805); }}
  .brand {{ color:var(--green); font-size:13px; letter-spacing:.5em; font-weight:700; }}
  h1 {{ margin:6px 0 4px; color:var(--cyan); font-size:24px; letter-spacing:.08em; }}
  .meta {{ color:var(--muted); }}
  .meta b {{ color:var(--text); font-weight:600; }}
  main {{ padding:24px 32px; }}
  .wrap {{ overflow-x:auto; border:1px solid var(--dgreen); background:var(--panel); }}
  table {{ border-collapse:collapse; width:100%; }}
  th {{ position:sticky; top:0; background:#0f1f0f; color:var(--green); text-align:left;
       padding:8px 10px; border-bottom:1px solid var(--dgreen); text-transform:uppercase;
       font-size:11px; letter-spacing:.08em; white-space:nowrap; }}
  td {{ padding:6px 10px; border-bottom:1px solid #132313; vertical-align:top; max-width:420px;
       overflow-wrap:anywhere; }}
  tr:hover td {{ background:#0f1a0f; }}
  a {{ color:var(--blue); }}
  .private {{ color:var(--pink); font-weight:700; }}
  .public {{ color:var(--green); font-weight:700; }}
  footer {{ padding:16px 32px 32px; color:var(--muted); text-align:center; letter-spacing:.2em; }}
  footer b {{ color:var(--green); }}
</style>
</head>
<body>
<header>
  <div class="brand">{brand}</div>
  <h1>{app} // INTELLIGENCE REPORT</h1>
  <div class="meta">REPORT <b>{label}</b> · TYPE <b>{kind}</b> · RECORDS <b>{count}</b> · GENERATED <b>{generated}</b> · v{version}</div>
</header>
<main><div class="wrap"><table>
<thead><tr>{head}</tr></thead>
<tbody>
{rows}
</tbody>
</table></div></main>
<footer>SYSTEM DEVELOPED BY <b>{brand}</b></footer>
</body>
</html>
"""


def _html_cell(col: str, value: Any) -> str:
    text = _cell(value)
    if text.startswith(("https://", "http://")):
        safe = html.escape(text, quote=True)
        return f'<a href="{safe}" target="_blank" rel="noopener noreferrer">{safe}</a>'
    if col == "visibility" and text in ("public", "private", "internal"):
        return f'<span class="{"public" if text == "public" else "private"}">{html.escape(text.upper())}</span>'
    return html.escape(text)


def export_html(records, path: Path, meta: dict) -> Path:
    cols = _columns(records)
    head = "".join(f"<th>{html.escape(c)}</th>" for c in cols)
    rows = "\n".join("<tr>" + "".join(f"<td>{_html_cell(c, r.get(c))}</td>" for c in cols) + "</tr>"
                     for r in records)
    doc = HTML_TEMPLATE.format(
        title=html.escape(f"{BRAND} | {APP_NAME} — {meta['label']}"), brand=html.escape(BRAND),
        app=html.escape(APP_NAME), label=html.escape(meta["label"]), kind=html.escape(meta["kind"]),
        count=len(records), generated=html.escape(meta["generated_at"]), version=VERSION,
        head=head, rows=rows)
    path.write_text(doc, encoding="utf-8")
    return path


WRITERS = {"json": export_json, "csv": export_csv, "txt": export_txt, "html": export_html}


def export_records(records: Sequence[dict[str, Any]], fmt: str, label: str, kind: str,
                   export_dir: Path | str) -> Path:
    if fmt not in WRITERS:
        raise ValueError(f"Unsupported format: {fmt}")
    out_dir = Path(export_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    clean = _clean(records)
    meta = {"application": f"{BRAND} | {APP_NAME}", "version": VERSION, "label": label, "kind": kind,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    base = f"recon_{slugify(kind, 20)}_{slugify(label)}_{now_stamp()}"
    path = out_dir / f"{base}.{fmt}"
    n = 1
    while path.exists():
        path = out_dir / f"{base}_{n}.{fmt}"
        n += 1
    return WRITERS[fmt](clean, path, meta)


def quick_export(ctx: AppContext) -> list[Path]:
    res = ctx.last_result
    if not res or not res.records:
        warn("Nothing to export yet — run a search or analysis first.")
        return []
    console.print(f"[muted]dataset:[/] [cyan]{res.label}[/]  [muted]({res.kind}, {len(res.records)} records)[/]")
    choice = ask_choice("Format", [("1", "JSON"), ("2", "CSV"), ("3", "TXT"), ("4", "HTML"), ("5", "ALL")],
                        default="4")
    if choice is None:
        return []
    fmts = list(FORMATS) if choice == "5" else [FORMATS[int(choice) - 1]]
    paths: list[Path] = []
    for fmt in fmts:
        try:
            p = export_records(res.records, fmt, res.label, res.kind, ctx.settings.export_dir)
            paths.append(p)
            ok(f"{fmt.upper():<4} → {p}")
        except OSError as exc:
            error(f"Could not write {fmt.upper()} file: {exc}")
    return paths


def screen(ctx: AppContext) -> None:
    header("11", "EXPORT CENTER", "Export the most recent result set to JSON, CSV, TXT or an HTML report.")
    info(f"export directory: {ctx.settings.export_dir}")
    quick_export(ctx)
    pause()
