"""MODULE 07 — SOURCE CODE EXPLORER.

Read-only browsing of repository contents through the Contents / Git Trees API.
Files are only ever *displayed*; nothing downloaded is written to disk or executed.
"""
from __future__ import annotations

import base64
from pathlib import PurePosixPath
from typing import Any

from rich.syntax import Syntax
from rich.table import Table
from rich.tree import Tree

from core.context import AppContext
from core.github_client import GitHubAPIError, NotFoundError
from core.models import ContentItem
from ui.components import GoBack, ask, boxed, console, error, header, info, pause, spinner, warn
from utils.helpers import human_size

CONFIG_FILES = {
    "package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "tsconfig.json",
    "pyproject.toml", "requirements.txt", "setup.py", "setup.cfg", "pipfile", "poetry.lock",
    "dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yaml", "makefile",
    "go.mod", "cargo.toml", "pom.xml", "build.gradle", "build.gradle.kts", "composer.json",
    "gemfile", ".env.example", ".gitignore", ".editorconfig", "vite.config.ts", "vite.config.js",
    "next.config.js", "next.config.mjs", "webpack.config.js", ".eslintrc.json", ".prettierrc",
    "tox.ini", "pytest.ini", "app.json", "vercel.json", "netlify.toml", "pubspec.yaml",
}
TREE_DISPLAY_LIMIT = 400

# marker file (lower-case) -> framework / tooling it indicates
FRAMEWORK_MARKERS = {
    "package.json": "Node.js", "tsconfig.json": "TypeScript", "next.config.js": "Next.js",
    "next.config.mjs": "Next.js", "next.config.ts": "Next.js", "nuxt.config.ts": "Nuxt",
    "vite.config.ts": "Vite", "vite.config.js": "Vite", "angular.json": "Angular", "svelte.config.js": "Svelte",
    "requirements.txt": "Python (pip)", "pyproject.toml": "Python (pyproject)", "pipfile": "Python (Pipenv)",
    "manage.py": "Django", "composer.json": "PHP (Composer)", "artisan": "Laravel", "go.mod": "Go modules",
    "cargo.toml": "Rust (Cargo)", "pom.xml": "Java (Maven)", "build.gradle": "Gradle", "build.gradle.kts": "Gradle",
    "gemfile": "Ruby (Bundler)", "dockerfile": "Docker", "docker-compose.yml": "Docker Compose",
    "docker-compose.yaml": "Docker Compose", "compose.yaml": "Docker Compose", "pubspec.yaml": "Flutter/Dart",
    "cmakelists.txt": "CMake (C/C++)", "makefile": "Make", "mix.exs": "Elixir (Mix)",
    "vercel.json": "Vercel", "netlify.toml": "Netlify", "app.json": "Expo/React Native",
}


def sort_items(items: list[ContentItem]) -> list[ContentItem]:
    """Directories first, then files, both alphabetical (case-insensitive)."""
    return sorted(items, key=lambda i: (i.type != "dir", i.name.lower()))


def is_binary(data: bytes) -> bool:
    return b"\x00" in data[:8000]


def decode_content(payload: dict[str, Any], max_bytes: int) -> tuple[str | None, str | None]:
    """Return (text, None) or (None, reason) for a Contents API file payload."""
    if not isinstance(payload, dict) or payload.get("type") != "file":
        return None, "Not a regular file."
    size = int(payload.get("size") or 0)
    if size > max_bytes:
        return None, f"File is {human_size(size)} — above the preview limit of {human_size(max_bytes)}."
    if payload.get("encoding") != "base64" or payload.get("content") in (None, ""):
        if size == 0:
            return "", None
        return None, "Content not provided by the API (file too large, LFS pointer or submodule)."
    try:
        raw = base64.b64decode(payload["content"])
    except (ValueError, TypeError):
        return None, "Could not decode file content."
    if is_binary(raw):
        return None, "Binary file — preview disabled."
    return raw.decode("utf-8", errors="replace"), None


def parent_path(path: str) -> str:
    parent = str(PurePosixPath(path).parent)
    return "" if parent in (".", "/") else parent


def tree_structure(entries: list[dict[str, Any]], limit: int = TREE_DISPLAY_LIMIT) -> tuple[dict, int]:
    """Turn a flat git tree into a nested dict. Returns (tree, number_of_entries_used)."""
    root: dict = {}
    used = 0
    for e in sorted(entries, key=lambda x: x.get("path", "")):
        if used >= limit:
            break
        node = root
        parts = e.get("path", "").split("/")
        for p in parts[:-1]:
            node = node.setdefault(p + "/", {})
        leaf = parts[-1] + ("/" if e.get("type") == "tree" else "")
        if e.get("type") == "tree":
            node.setdefault(leaf, {})
        else:
            node[leaf] = e.get("size", 0)
        used += 1
    return root, used


def render_tree(nested: dict, label: str) -> Tree:
    tree = Tree(f"[primary]{label}[/]", guide_style="dgreen")

    def walk(node: dict, branch: Tree) -> None:
        for name in sorted(node, key=lambda n: (not n.endswith("/"), n.lower())):
            val = node[name]
            if isinstance(val, dict):
                walk(val, branch.add(f"[blue]▸ {name}[/]"))
            else:
                branch.add(f"[value]{name}[/] [muted]{human_size(val)}[/]")
    walk(nested, tree)
    return tree


def detect_frameworks(names: list[str]) -> list[str]:
    found: list[str] = []
    for n in names:
        low = n.lower()
        label = FRAMEWORK_MARKERS.get(low)
        if label is None and low.endswith((".csproj", ".sln")):
            label = ".NET"
        if label and label not in found:
            found.append(label)
    return found


def file_metadata(payload: dict[str, Any], text: str | None) -> list[tuple[str, object]]:
    path = payload.get("path", "")
    ext = PurePosixPath(path).suffix.lower() or "—"
    return [
        ("PATH", path), ("SIZE", human_size(payload.get("size"))), ("EXTENSION", ext),
        ("LINES", len(text.splitlines()) if text is not None else "—"),
        ("SHA", (payload.get("sha") or "—")[:12]), ("URL", payload.get("html_url") or "—"),
    ]


def find_config_files(items: list[ContentItem]) -> list[ContentItem]:
    return [i for i in items if i.type == "file" and i.name.lower() in CONFIG_FILES]


def dir_table(items: list[ContentItem], path: str) -> Table:
    t = Table(title=f"[accent]/{path}[/]", title_justify="left", header_style="primary",
              border_style="dgreen", box=None, expand=True)
    t.add_column("#", style="muted", justify="right", width=4)
    t.add_column("TYPE", width=6)
    t.add_column("NAME", overflow="fold")
    t.add_column("SIZE", justify="right", style="muted", width=10)
    for n, item in enumerate(items, 1):
        if item.type == "dir":
            t.add_row(str(n), "[blue]DIR[/]", f"[blue]{item.name}/[/]", "")
        elif item.type == "file":
            style = "warn" if item.name.lower() in CONFIG_FILES else "value"
            t.add_row(str(n), "[green]FILE[/]", f"[{style}]{item.name}[/]", human_size(item.size))
        else:
            t.add_row(str(n), f"[muted]{item.type.upper()[:6]}[/]", f"[muted]{item.name}[/]", "")
    return t


def view_text(ctx: AppContext, path: str, text: str) -> None:
    lines = text.splitlines()
    limit = ctx.settings.max_preview_lines
    shown = "\n".join(lines[:limit])
    try:
        lexer = Syntax.guess_lexer(path, shown)
    except Exception:
        lexer = "text"
    console.print(boxed(Syntax(shown, lexer, theme="monokai", line_numbers=True, word_wrap=False,
                               background_color="default"), f"FILE // {path}  ({len(lines)} lines)"))
    if len(lines) > limit:
        warn(f"Preview truncated to {limit} of {len(lines)} lines (change in SYSTEM CONFIGURATION).")


def view_file(ctx: AppContext, repo: str, path: str, ref: str | None) -> None:
    with spinner(f"Retrieving {path}…"):
        payload = ctx.client.get_contents(repo, path, ref)
    text, reason = decode_content(payload, ctx.settings.max_file_size_kb * 1024)
    if isinstance(payload, dict):
        from ui.components import kv_panel
        console.print(kv_panel("FILE METADATA", file_metadata(payload, text)))
    if text is None:
        warn(reason or "Unable to preview file.")
        return
    view_text(ctx, path, text)


def view_readme(ctx: AppContext, repo: str, ref: str | None) -> None:
    try:
        with spinner("Locating README…"):
            payload = ctx.client.get_readme(repo, ref)
    except NotFoundError:
        warn("This repository has no README.")
        return
    text, reason = decode_content(payload, ctx.settings.max_file_size_kb * 1024)
    if text is None:
        warn(reason or "README not previewable.")
        return
    from rich.markdown import Markdown
    console.print(boxed(Markdown(text[:60_000]), f"README // {payload.get('path', 'README')}"))


def show_tree(ctx: AppContext, repo: str, ref: str) -> None:
    with spinner("Mapping directory structure…"):
        data = ctx.client.get_tree(repo, ref)
    entries = data.get("tree", [])
    ctx.set_result(f"structure {repo}@{ref}", "structure",
                   [{"repository": repo, "ref": ref, "path": e.get("path"), "type": e.get("type"),
                     "size": e.get("size", "")} for e in entries], module="code_explorer", query=f"{repo} tree")
    nested, used = tree_structure(entries)
    console.print(render_tree(nested, f"{repo}@{ref}"))
    if used < len(entries) or data.get("truncated"):
        warn(f"Showing {used} of {len(entries)}{'+' if data.get('truncated') else ''} entries.")


def explore(ctx: AppContext, repo: str, ref: str | None = None) -> None:
    if ref is None:
        with spinner("Resolving default branch…"):
            ref = ctx.client.get_repo(repo).default_branch
    path = ""
    try:
        with spinner("Fingerprinting project…"):
            root = ctx.client.list_dir(repo, "", ref)
            langs = ctx.client.get_languages(repo)
        fw = detect_frameworks([i.name for i in root])
        total = sum(langs.values()) or 1
        lang_line = ", ".join(f"{k} {v * 100 / total:.1f}%" for k, v in list(langs.items())[:6])
        console.print(f"[muted]frameworks/tooling:[/] [purple]{', '.join(fw) or 'none detected'}[/]")
        console.print(f"[muted]languages:[/] [blue]{lang_line or '—'}[/]")
    except GitHubAPIError:
        pass  # the listing below reports the error properly
    while True:
        try:
            with spinner(f"Listing /{path}…"):
                items = sort_items(ctx.client.list_dir(repo, path, ref))
        except GitHubAPIError as exc:
            error(str(exc))
            if not path:
                pause()
                return
            path = parent_path(path)
            continue
        console.print(dir_table(items, path or ""))
        cfg = find_config_files(items)
        if cfg:
            console.print(f"[muted]config files here:[/] [warn]{', '.join(i.name for i in cfg)}[/]")
        console.print(f"[muted]repo[/] [cyan]{repo}[/] [muted]@[/] [electric]{ref}[/]   "
                      "[primary]#[/] open  [primary]..[/] up  [primary]/[/] root  [primary]t[/] tree  "
                      "[primary]r[/] readme  [primary]e[/] export tree  [primary]b[/] back")
        try:
            cmd = ask("Explorer")
        except GoBack:
            if path:  # back = one folder up; at the root it leaves the explorer
                path = parent_path(path)
                continue
            return
        if cmd is None or cmd.lower() in ("q", "x", "exit"):
            return
        try:
            if cmd == "..":
                path = parent_path(path)
            elif cmd == "/":
                path = ""
            elif cmd.lower() == "t":
                show_tree(ctx, repo, ref or "HEAD")
                pause("Press ENTER to continue")
            elif cmd.lower() == "e":
                show_tree(ctx, repo, ref or "HEAD")
                from modules import export
                export.quick_export(ctx)
            elif cmd.lower() == "r":
                view_readme(ctx, repo, ref)
                pause("Press ENTER to continue")
            elif cmd.isdigit() and 1 <= int(cmd) <= len(items):
                item = items[int(cmd) - 1]
                if item.type == "dir":
                    path = item.path
                elif item.type == "file":
                    view_file(ctx, repo, item.path, ref)
                    pause("Press ENTER to continue")
                else:
                    warn(f"'{item.name}' is a {item.type}; it cannot be browsed here.")
            else:
                error("Unknown command.")
        except GitHubAPIError as exc:
            error(str(exc))


def screen(ctx: AppContext) -> None:
    from modules.repository import ask_repo
    header("07", "SOURCE CODE EXPLORER", "Browse folders, README, configuration and source. Read-only — nothing is executed.")
    repo = ask_repo()
    if not repo:
        return
    branch = ask("Branch / tag / commit (ENTER = default branch)")
    explore(ctx, repo, branch)
