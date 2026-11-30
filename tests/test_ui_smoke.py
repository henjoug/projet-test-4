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
    monkeypatch.setenv("PLANNING_PRIVATE_DEPLOYMENT", "1")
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


def test_T23_ui_create_task_via_simulated_form(tmp_path, monkeypatch):
    """The actual UI submit path must create only a fictitious JSON task."""
    original_input = FakeStreamlit.text_input
    original_area = FakeStreamlit.text_area

    def entered_text(self, label, value=""):
        if label == "Description de la nouvelle tâche":
            return "Tâche créée par test UI"
        return original_input(self, label, value)

    def entered_area(self, label, value="", **kwargs):
        if label == "Instruction et critères":
            return "Vérifier la création simulée"
        return original_area(self, label, value, **kwargs)

    monkeypatch.setattr(FakeStreamlit, "text_input", entered_text)
    monkeypatch.setattr(FakeStreamlit, "text_area", entered_area)
    monkeypatch.setattr(
        FakeStreamlit, "form_submit_button",
        lambda self, label: label == "Créer en simulation",
    )
    monkeypatch.setattr(
        FakeStreamlit, "checkbox",
        lambda self, label, value=False: (
            True if "absence de doublon" in label else value
        ),
    )
    monkeypatch.setattr(FakeStreamlit, "rerun", lambda self: None, raising=False)

    fake = _run_app(tmp_path, monkeypatch, "Simulation locale")
    tasks = LocalJSONStore(tmp_path / "demo_store.json").read_tasks()
    assert fake.errors == []
    assert len(tasks) == 2
    assert tasks[1].id == "LOG-002"
    assert tasks[1].status == "À faire"
    assert tasks[1].description == "Tâche créée par test UI"
    assert tasks[1].creator_chat == "Chat 002"


def test_T24_ui_journal_submit_appends_H(tmp_path, monkeypatch):
    """Submitting a journal form preserves the entire previous history."""
    original_area = FakeStreamlit.text_area

    def entered_area(self, label, value="", **kwargs):
        if label == "Justification / transmission":
            return "Note ajoutée par formulaire UI simulé"
        return original_area(self, label, value, **kwargs)

    monkeypatch.setattr(FakeStreamlit, "text_area", entered_area)
    monkeypatch.setattr(
        FakeStreamlit, "form_submit_button",
        lambda self, label: label == "Appliquer uniquement à la simulation",
    )
    monkeypatch.setattr(FakeStreamlit, "rerun", lambda self: None, raising=False)

    fake = _run_app(tmp_path, monkeypatch, "Simulation locale")
    task = LocalJSONStore(tmp_path / "demo_store.json").read_tasks()[0]
    assert fake.errors == []
    assert task.history.startswith("[SIMULATION] Cahier des charges fictif produit.")
    assert "Note ajoutée par formulaire UI simulé" in task.history
    assert task.session_id == "SIM-SESSION-001"


def test_T25_ui_invalid_claim_does_not_mutate_json(tmp_path, monkeypatch):
    """A completed task cannot be claimed again from the UI."""
    original_select = FakeStreamlit.selectbox

    def choose_claim(self, label, options):
        if label == "Action":
            return "Prise en charge"
        return original_select(self, label, options)

    monkeypatch.setattr(FakeStreamlit, "selectbox", choose_claim)
    monkeypatch.setattr(
        FakeStreamlit, "form_submit_button",
        lambda self, label: label == "Appliquer uniquement à la simulation",
    )

    fake = _run_app(tmp_path, monkeypatch, "Simulation locale")
    task = LocalJSONStore(tmp_path / "demo_store.json").read_tasks()[0]
    assert len(fake.errors) == 1
    assert "Impossible de prendre en charge" in fake.errors[0]
    assert task.status == "Fait"
    assert task.history == "[SIMULATION] Cahier des charges fictif produit."
