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
from task_service import TaskService


class FakeStop(Exception):
    pass


class FakeStreamlit:
    def __init__(self, mode, query="", status="Tous", owner=""):
        self.mode = mode
        self.query = query
        self.status = status
        self.owner = owner
        self.id_options = []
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
        if label == "Statut":
            return self.status
        if label == "ID":
            self.id_options = list(options)
        return options[0]

    def text_input(self, label, value=""):
        if label == "Rechercher par ID ou texte":
            return self.query
        if label == "Responsable contient":
            return self.owner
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


def _run_app(tmp_path: Path, monkeypatch, mode: str, **filters):
    app = tmp_path / "app.py"
    source = Path(__file__).resolve().parents[1] / "app.py"
    shutil.copyfile(source, app)
    fake = FakeStreamlit(mode, **filters)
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


def test_T21_ui_detail_respects_status_filter(tmp_path, monkeypatch):
    store = LocalJSONStore(tmp_path / "demo_store.json")
    store.bootstrap()
    TaskService(store).create_task(
        description="Vérifier une tâche en attente",
        creator_chat="Chat 002", phase="Tests",
        instruction="Tester le filtrage", justified=True,
    )
    fake = _run_app(tmp_path, monkeypatch, "Simulation locale", status="À faire")
    assert fake.errors == []
    assert [row["ID"] for row in fake.tables[0]] == ["LOG-002"]
    assert fake.id_options == ["LOG-002"]


def test_T22_ui_no_detail_when_filter_has_no_match(tmp_path, monkeypatch):
    fake = _run_app(tmp_path, monkeypatch, "Simulation locale", query="aucune-tache-correspondante")
    assert fake.errors == []
    assert fake.id_options == []
    assert fake.tables == []
    assert "Aucune tâche ne correspond aux filtres." in fake.notices
