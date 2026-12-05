"""MODULE 14 — SEARCH HISTORY (SQLite)."""
from __future__ import annotations

from core.context import AppContext
from ui.components import GoBack, ask, ask_choice, confirm, console, data_table, header, info, ok, pause, warn


def history_table(rows: list[dict]):
    t = data_table(f"SEARCH HISTORY ({len(rows)} entries)")
    t.add_column("#", style="muted", justify="right", width=5)
    t.add_column("TIME (UTC)", style="muted", no_wrap=True)
    t.add_column("MODULE", style="cyan", no_wrap=True)
    t.add_column("QUERY", style="value", overflow="fold")
    t.add_column("RESULTS", style="primary", justify="right")
    for r in rows:
        t.add_row(str(r["id"]), r["ts"], r["module"], r["query"] or "", str(r["results"]))
    return t


def screen(ctx: AppContext) -> None:
    header("14", "SEARCH HISTORY", "Every search and lookup run on this machine, stored in SQLite.")
    module, text = None, None
    while True:
        rows = ctx.db.search_history(module, text, limit=50)
        if rows:
            console.print(history_table(rows))
        else:
            warn("No history entries match.")
        s = ctx.db.stats()
        console.print(f"[muted]searches:[/] [primary]{s['searches']}[/]  ·  [muted]results returned:[/] "
                      f"[primary]{s['results']:,}[/]  ·  [muted]filter:[/] [cyan]{module or 'all modules'}"
                      f"{' / ' + text if text else ''}[/]")
        choice = ask_choice("Action", [("f", "filter module"), ("t", "text filter"), ("r", "reset filters"),
                                       ("e", "export"), ("c", "clear history")], default="b")
        if choice is None:
            return
        try:
            if choice == "f":
                mods = ctx.db.history_modules()
                if not mods:
                    info("History is empty.")
                    continue
                console.print("  " + "  ".join(f"[primary]{m}[/]" for m in mods))
                module = ask("Module", validator=lambda v: v in mods, error_msg="Unknown module.")
            elif choice == "t":
                text = ask("Query contains")
            elif choice == "r":
                module = text = None
            elif choice == "e":
                ctx.set_result("search history", "history", ctx.db.search_history(module, text, limit=10_000))
                from modules import export
                export.quick_export(ctx)
            elif choice == "c":
                if confirm("Delete all search history entries?", False):
                    ok(f"{ctx.db.clear_history()} entries removed.")
        except GoBack:
            continue  # back to the history actions
        pause("Press ENTER to continue")
