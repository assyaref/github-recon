import pytest
from rich.console import Console

from core.models import UserProfile
from tests.conftest import FakeResponse, repo_json
from ui import banner, components, dashboard, panels, tables
from ui.menu import MAIN_MENU, MenuState, apply_key, posix_key, render_menu


# --------------------------------------------------------------- menu keys
def test_menu_arrow_navigation_wraps():
    s = MenuState(["01", "02", "00"])
    apply_key(s, "up")
    assert s.index == 2
    apply_key(s, "down")
    apply_key(s, "down")
    assert s.index == 1
    apply_key(s, "enter")
    assert s.selected == "02"


def test_menu_two_digit_jump_and_enter_single_digit():
    s = MenuState([c for c, _ in MAIN_MENU])
    apply_key(s, "1")
    assert s.selected is None and s.index == 0
    apply_key(s, "2")
    assert s.selected == "12"
    s2 = MenuState([c for c, _ in MAIN_MENU])
    apply_key(s2, "7")
    apply_key(s2, "enter")
    assert s2.selected == "07"


def test_menu_unknown_code_and_esc():
    s = MenuState(["01", "00"])
    apply_key(s, "9")
    apply_key(s, "9")
    assert s.selected is None and "Unknown" in s.message
    apply_key(s, "esc")
    assert s.selected == "__esc__"


# ---------------------------------------------------------------- rendering
@pytest.fixture
def rec_console(monkeypatch):
    con = Console(record=True, width=160, theme=components.THEME, force_terminal=False)
    for mod in (components, banner, dashboard, panels):
        monkeypatch.setattr(mod, "console", con)
    return con


def _rate_route(fake_session):
    fake_session.routes["/rate_limit"] = FakeResponse(200, {"resources": {
        "core": {"limit": 5000, "remaining": 4990, "reset": 2_000_000_000},
        "search": {"limit": 30, "remaining": 29, "reset": 2_000_000_000}}})


def test_banner_contains_brand(rec_console):
    banner.print_banner()
    out = rec_console.export_text()
    assert "A S S Y A R E F . D E V" in out and "2.0.0" in out
    assert "THINK • SEARCH • ANALYZE • DISCOVER" in out and "SYSTEM ONLINE" in out
    assert len(banner.render_word("GITHUB RECON")) == 6
    assert len(banner.banner_lines(60)) == 2 and len(banner.banner_lines(200)) == 1


def test_banner_narrow_terminal(monkeypatch):
    con = Console(record=True, width=90, theme=components.THEME)
    monkeypatch.setattr(banner, "console", con)
    con.print(banner.banner(online=False))
    assert "API OFFLINE" in con.export_text()


def test_dashboard_guest(ctx, fake_session, rec_console):
    _rate_route(fake_session)
    st = dashboard.collect_status(ctx)
    assert st.api_ok and st.inventory_total is None  # guest: no private inventory
    rec_console.print(dashboard.render_dashboard(ctx, st))
    rec_console.print(dashboard.body(ctx, st, render_menu(MAIN_MENU, MenuState([c for c, _ in MAIN_MENU]), "MAIN MENU", 1)))
    out = rec_console.export_text()
    assert "LOGIN REQUIRED" in out and "GUEST MODE" in out and "4,990 / 5,000" in out
    assert "SECURE CONNECTION" in out and "ASSYAREF@GITHUB-RECON" in out
    assert "No data yet" in out  # no fabricated language stats


def test_dashboard_authenticated_uses_real_data(ctx, fake_session, rec_console):
    _rate_route(fake_session)
    fake_session.routes["/user/repos"] = FakeResponse(200, [repo_json("me/a", True, language="Go", stars=5),
                                                            repo_json("acme/b", False, "Organization", stars=7)])
    ctx.user = UserProfile(login="agent")
    st = dashboard.collect_status(ctx)
    assert (st.inventory_total, st.inventory_private) == (2, 1)
    assert st.stats["total"] == 2 and st.stats["stars"] == 12 and st.stats["orgs"] == 1
    rec_console.print(dashboard.render_dashboard(ctx, st))
    rec_console.print(dashboard.side_panels(ctx, st))
    out = rec_console.export_text()
    assert "agent" in out and "Go" in out and "Python" in out


def test_dashboard_offline(ctx, fake_session):
    fake_session.routes["/rate_limit"] = FakeResponse(500, {"message": "down"})
    st = dashboard.collect_status(ctx)
    assert not st.api_ok and "500" in st.api_error


def test_repo_table_menu_and_bars_render(rec_console):
    from core.models import Repository
    repos = [Repository.model_validate(repo_json("a/b", True, archived=True))]
    rec_console.print(tables.repo_table(repos, "T", show_perm=True, compact=False))
    rec_console.print(render_menu(MAIN_MENU, MenuState([c for c, _ in MAIN_MENU]), "MENU", 1))
    rec_console.print(tables.distribution_bars([("Python", 60), ("Go", 30), ("C", 5), ("D", 5)], top=2))
    out = rec_console.export_text()
    assert "PRIVATE" in out and "[15] SYSTEM CONFIGURATION" in out and "[01] GLOBAL REPOSITORY SEARCH" in out
    assert "60.0%" in out and "Others" in out and "10.0%" in out


def test_main_menu_matches_spec():
    assert [c for c, _ in MAIN_MENU] == [f"{i:02d}" for i in range(1, 16)] + ["00"]
    from ui.menu import handlers
    assert set(handlers()) == {f"{i:02d}" for i in range(1, 16)}


def test_context_result_history_and_discovery(ctx):
    ctx.set_result("lbl", "repositories", [{"full_name": "x/y", "visibility": "public", "stars": 3}],
                   module="public_search", query="q")
    assert ctx.last_result.records[0]["full_name"] == "x/y"
    assert ctx.db.list_history()[0]["query"] == "q"
    assert ctx.db.stats()["total"] == 1
    ctx.set_result("user", "user", [{"login": "octo"}], module="user_intelligence")
    assert ctx.db.stats()["total"] == 1  # non-repository records are not counted as repos
    ctx.settings.max_results = 7
    ctx.save_settings()
    assert ctx.db.get_setting("app")["max_results"] == 7


@pytest.mark.parametrize("width", [60, 65, 90, 130, 170])
def test_responsive_layout_never_breaks(ctx, fake_session, monkeypatch, width):
    _rate_route(fake_session)
    con = Console(record=True, width=width, theme=components.THEME)
    for mod in (components, banner, dashboard, panels, tables):
        monkeypatch.setattr(mod, "console", con)
    st = dashboard.collect_status(ctx)
    con.print(banner.banner(True))
    con.print(dashboard.render_dashboard(ctx, st))
    con.print(dashboard.body(ctx, st, render_menu(MAIN_MENU, MenuState([c for c, _ in MAIN_MENU]), "MAIN MENU", 1)))
    from core.models import Repository
    con.print(tables.repo_table([Repository.model_validate(repo_json("acme/very-long-repository-name", True))], "T"))
    out = con.export_text()
    assert all(len(line) <= width for line in out.splitlines())
    assert "[15] SYSTEM" in out and "ASSYAREF" in out and "very-long-repository-name" in out
    menu_lines = [l for l in out.splitlines() if "[0" in l or "[1" in l]
    assert not any("SEARCH" == l.strip("│ ") for l in menu_lines)  # menu labels never wrap onto a new line


# ------------------------------------------------------------------ back navigation
def test_ask_back_word_raises_goback(monkeypatch):
    for word in ("b", "B", "back"):
        monkeypatch.setattr(components.Prompt, "ask", lambda *a, **k: word)
        with pytest.raises(components.GoBack):
            components.ask("Keyword")


def test_ask_eof_raises_goback(monkeypatch):
    def eof(*a, **k):
        raise EOFError
    monkeypatch.setattr(components.Prompt, "ask", eof)
    with pytest.raises(components.GoBack):
        components.ask("Keyword")


def test_ask_back_disabled_returns_value(monkeypatch):
    monkeypatch.setattr(components.Prompt, "ask", lambda *a, **k: "b")
    assert components.ask("Branch", back=False) == "b"


def test_ask_choice_always_offers_back(monkeypatch, rec_console):
    monkeypatch.setattr(components.Prompt, "ask", lambda *a, **k: "b")
    with pytest.raises(components.GoBack):
        components.ask_choice("Action", [("e", "export")])


def test_menu_b_key_goes_back_except_main_menu():
    state = MenuState(["01", "02", "00"])
    assert apply_key(state, "b").selected == "__esc__"
    state = MenuState(["01", "02", "00"])
    assert apply_key(state, "b", allow_back=False).selected is None


def test_main_loop_swallows_goback(ctx, monkeypatch):
    from ui import menu
    codes = iter(["01", "00"])
    monkeypatch.setattr(menu, "select_menu", lambda *a, **k: next(codes))
    monkeypatch.setattr(menu, "collect_status", lambda c: type("S", (), {"api_ok": True})())
    monkeypatch.setattr(menu, "show_dashboard", lambda *a, **k: None)
    monkeypatch.setattr(menu.ui_banner, "print_banner", lambda *a, **k: None)
    monkeypatch.setattr(menu.ui_banner, "boot_sequence", lambda *a, **k: None)
    monkeypatch.setattr(menu.ui_banner, "shutdown_sequence", lambda *a, **k: None)
    monkeypatch.setattr(menu, "pause", lambda *a, **k: pytest.fail("back must not pause"))
    monkeypatch.setattr(menu, "error", lambda *a, **k: pytest.fail("back must not report an error"))

    def module(_ctx):
        raise components.GoBack
    monkeypatch.setattr(menu, "handlers", lambda: {"01": module})
    menu.run(ctx, animated=False)


def test_posix_key_lone_esc_and_arrow_sequences():
    assert posix_key("\x1b", None) == "esc"      # ESC alone: nothing followed within the timeout
    assert posix_key("\x1b", "[A") == "up"
    assert posix_key("\x1b", "OB") == "down"
    assert posix_key("\x1b", "[1~") == "home"
    assert posix_key("\x1b", "x") == ""          # Alt+x and unknown sequences are ignored
    assert posix_key("\r") == "enter" and posix_key("\x7f") == "backspace" and posix_key("B") == "b"
    with pytest.raises(KeyboardInterrupt):
        posix_key("\x03")


def test_ask_choice_shows_option_keys(monkeypatch, rec_console):
    monkeypatch.setattr(components.Prompt, "ask", lambda *a, **k: "c")
    assert components.ask_choice("Action", [("c", "browse code"), ("a", "analytics")]) == "c"
    out = rec_console.export_text()
    assert "[c] browse code" in out and "[a] analytics" in out and "[b] back" in out
