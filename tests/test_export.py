import csv
import json
from html.parser import HTMLParser

import pytest

from modules import export

RECORDS = [
    {"full_name": "a/b", "visibility": "private", "stars": 3, "topics": ["x", "y"], "url": "https://github.com/a/b",
     "description": 'quote " comma , <script>alert(1)</script>'},
    {"full_name": "c/d", "visibility": "public", "stars": 1, "extra": {"k": 1}},
]


@pytest.mark.parametrize("fmt", export.FORMATS)
def test_export_creates_files(tmp_path, fmt):
    path = export.export_records(RECORDS, fmt, "my search", "repositories", tmp_path)
    assert path.exists() and path.suffix == f".{fmt}" and path.stat().st_size > 0
    assert "repositories" in path.name


def test_json_export_valid(tmp_path):
    data = json.loads(export.export_records(RECORDS, "json", "l", "k", tmp_path).read_text(encoding="utf-8"))
    assert data["count"] == 2 and data["records"][0]["full_name"] == "a/b"
    assert data["meta"]["application"] == "ASSYAREF.DEV | GITHUB RECON" and data["meta"]["version"] == "2.0.0"


def test_csv_export_union_columns_and_quoting(tmp_path):
    p = export.export_records(RECORDS, "csv", "l", "k", tmp_path)
    with p.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert rows[0]["description"].startswith('quote " comma ,')
    assert rows[0]["topics"] == "x, y" and rows[1]["extra"] == '{"k": 1}' and rows[1]["topics"] == ""


def test_txt_export_branding(tmp_path):
    text = export.export_records(RECORDS, "txt", "l", "k", tmp_path).read_text(encoding="utf-8")
    assert "ASSYAREF.DEV | GITHUB RECON v2.0.0" in text and "SYSTEM DEVELOPED BY ASSYAREF.DEV" in text


def test_html_export_escapes_and_parses(tmp_path):
    doc = export.export_records(RECORDS, "html", "<b>label</b>", "k", tmp_path).read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in doc and "&lt;script&gt;" in doc
    assert "&lt;b&gt;label&lt;/b&gt;" in doc
    assert 'href="https://github.com/a/b"' in doc and "SYSTEM DEVELOPED BY" in doc
    HTMLParser().feed(doc)  # well-formed enough to parse


def test_export_redacts_tokens(tmp_path):
    secret = "ghp_" + "S" * 36
    p = export.export_records([{"note": f"leaked {secret}"}], "json", "l", "k", tmp_path)
    assert secret not in p.read_text(encoding="utf-8")


def test_export_unique_names_and_bad_format(tmp_path):
    a = export.export_records(RECORDS, "json", "same", "k", tmp_path)
    b = export.export_records(RECORDS, "json", "same", "k", tmp_path)
    assert a != b
    with pytest.raises(ValueError):
        export.export_records(RECORDS, "xml", "l", "k", tmp_path)




def test_quick_export_uses_last_result(ctx, tmp_path, monkeypatch):
    from modules import export as ex
    ctx.settings.export_dir = str(tmp_path)
    assert ex.quick_export(ctx) == []  # nothing to export yet
    ctx.set_result("lbl", "repositories", RECORDS)
    monkeypatch.setattr(ex, "ask_choice", lambda *a, **k: "5")
    paths = ex.quick_export(ctx)
    assert sorted(p.suffix for p in paths) == [".csv", ".html", ".json", ".txt"]
