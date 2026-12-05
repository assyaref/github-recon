"""Loading indicators and boot / shutdown sequences."""
from __future__ import annotations

import random
import time

from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn

from config.settings import APP_NAME, BRAND
from ui.console import console

BOOT_STEPS = [
    "Loading tactical interface modules",
    "Unsealing encrypted credential vault",
    "Mounting SQLite intelligence store",
    "Calibrating GitHub REST API uplink",
    "Verifying operator clearance",
]


def spinner(text: str):
    return console.status(f"[accent]{text}[/]", spinner="dots12", spinner_style="purple")


def typewriter(text: str, style: str = "green", delay: float = 0.006, enabled: bool = True) -> None:
    if not enabled or not console.is_terminal:
        console.print(text, style=style)
        return
    for ch in text:
        console.print(ch, style=style, end="")
        time.sleep(delay)
    console.print()


def boot_sequence(animated: bool = True) -> None:
    console.clear()
    if not animated or not console.is_terminal:
        return
    console.print()
    typewriter(f"{BRAND} SECURE TERMINAL BIOS", "primary")
    typewriter("READ-ONLY RECON PROFILE · OFFICIAL GITHUB REST API ONLY", "muted")
    console.print()
    with Progress(SpinnerColumn(style="purple"), TextColumn("[green]{task.description}"),
                  BarColumn(bar_width=30, style="dgreen", complete_style="cyan", finished_style="primary"),
                  TextColumn("[cyan]{task.percentage:>3.0f}%"), console=console) as progress:
        for step in BOOT_STEPS:
            task = progress.add_task(step, total=100)
            while not progress.tasks[-1].finished:
                progress.advance(task, random.randint(12, 30))
                time.sleep(0.03)
    console.print("\n[primary]ACCESS GRANTED[/] [muted]— welcome, operator.[/]")
    time.sleep(0.4)
    console.clear()


def shutdown_sequence(animated: bool = True) -> None:
    for line in ("Flushing session buffers", "Closing API uplink", "Locking credential vault"):
        console.print(f"[purple][■][/] [green]{line}…[/]")
        if animated and console.is_terminal:
            time.sleep(0.25)
    console.print(f"\n[primary]SESSION TERMINATED[/] [muted]// {BRAND} {APP_NAME}[/]\n")
