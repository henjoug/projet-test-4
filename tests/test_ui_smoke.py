"""Execute basic Streamlit UI code paths against a strict fake UI API.

This is NOT a browser/rendering test. It provides new evidence without requiring
unavailable Streamlit dependencies or live Google credentials.
"""
from __future__ import annotations
import runpy
import shutil
import sys
from dataclasses import replace
from types import SimpleNamespace
from pathlib import Path

from planning_store import LocalJSONStore, revision


class FakeStop(Exception):
    pass


class FakeStreamlit:
    def __init__(self, mode):
        self.mode = mode
        self.sidebar = self
        self.links = []
        self.errors = []
        self.tables = []
        self.notices = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def set_page_config(self, **kwargs):
        assert kwargs["layout"] == "wide"

    def title(self, value):
        pass

    def caption(self, value):
        pass

    def header(self, value):
        pass

    def subheader(self, value):
        pass

    def markdown(self, value):
        pass

    def text(self, value):
        pass

    def success(self, value):
        self.notices.append(value)

    def info(self, value):
        self.notices.append(value)

    def warning(self, value):
        self.notices.append(value)

    def error(self, value):
        self.errors.append(value)

    def stop(self):
        raise FakeStop

    def radio(self, label, options, index):
        assert self.mode in options
        return self.mode

    def columns(self, sizes):
        return [self for _ in sizes]

    def selectbox(self, label, options):
        return options[0]

    def text_input(self, label, value=""):
        return value

    def text_area(self, label, value="", **kwargs):
        return value

    def checkbox(self, label, value=False):
        return value

    def form_submit_button(self, label):
        return False

    def form(self, key, **kwargs):
        return self

    def expander(self, label, **kwargs):
        return self

    def dataframe(self, data, **kwargs):
        self.tables.append(data)

    def link_button(self, label, url):
        self.links.append((label, url))


def _run_app(tmp_path: Path, monkeypatch, mode: str):
    app = tmp_path / "app.py"
    source = Path(__file__).resolve().parents[1] / "app.py"
    shutil.copyfile(source, app)
    fake = FakeStreamlit(mode)
    monkeypatch.setitem(sys.modules, "streamlit", fake)
    try:
        runpy.run_path(str(app), run_name="__main__")
    except FakeStop:
        pass
    return fake


def test_T16_ui_simulated_entry_displays_multilink_K(tmp_path, monkeypatch):
    store = LocalJSONStore(tmp_path / "demo_store.json")
    store.bootstrap()
    old = store.read_tasks()[0]
    links = "https://docs.google.com/document/d/first/edit\nhttps://drive.google.com/file/d/second/view"
    store.commit(replace(old, deliverables_url=links), expected_revision=revision(old))
    fake = _run_app(tmp_path, monkeypatch, "Simulation locale")
    assert fake.errors == []
    assert fake.tables[0][0]["ID"] == "LOG-001"
    assert [url for _, url in fake.links] == links.splitlines()


def test_T17_ui_google_readonly_missing_auth_shows_error(tmp_path, monkeypatch):
    monkeypatch.delenv("GOOGLE_CREDENTIALS_PATH", raising=False)
    fake = _run_app(tmp_path, monkeypatch, "Google Sheets (lecture seule)")
    assert len(fake.errors) == 1
    assert "identifiants de service Google absent" in fake.errors[0]
    assert not (tmp_path / "demo_store.json").exists()
