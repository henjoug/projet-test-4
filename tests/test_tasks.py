"""Functional acceptance tests T01, T03, T04, T06–T09."""
from __future__ import annotations
from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo
import pytest
from models import HEADERS, STATUSES, Task, ValidationError, ContractError
from planning_store import LocalJSONStore, revision
from task_service import TaskService

FAKE_NOW = datetime(2026,11,14,22,10,tzinfo=ZoneInfo("Europe/Paris"))

@pytest.fixture()
def fixture(tmp_path):
    store = LocalJSONStore(tmp_path / "simulation.json")
    store.bootstrap()
    return store, TaskService(store, now=FAKE_NOW)


def test_T01_exact_twelve_columns(fixture):
    store, svc = fixture
    data = store._read()
    assert tuple(data["headers"]) == HEADERS
    assert len(data["headers"]) == 12
    assert all(len(t.as_row()) == 12 for t in svc.tasks())


def test_T03_filter_read_only(fixture):
    store, svc = fixture
    before = store.path.read_bytes()
    assert [t.id for t in svc.filter(query="LOG-001", status="Fait")] == ["LOG-001"]
    assert svc.filter(status="À faire") == []
    assert store.path.read_bytes() == before


def test_T04_two_new_unique_tasks_with_dates(fixture):
    store, svc = fixture
    a = svc.create_task(description="Préparer le formulaire", creator_chat="Chat 002", phase="Démo",
                        instruction="Critère A", justified=True)
    b = svc.create_task(description="Tester le formulaire", creator_chat="Chat 002", phase="Tests",
                        instruction="Critère B", justified=True)
    assert a.id != b.id
    assert a.created_date == "14/11/2026" and a.created_time == "22:10"
    assert b.created_date and b.created_time
    assert len(svc.tasks()) == 3


def test_T06_claim_todo(fixture):
    _, svc = fixture
    new = svc.create_task(description="Consigne", creator_chat="Chat 002", phase="Démo",
                          instruction="Faire X", justified=True)
    claimed = svc.claim(new.id, actor="GPT-6", session="SIM-02", note="Prise en charge effective")
    assert claimed.status == "En cours"
    assert claimed.owner == "GPT-6" and claimed.session_id == "SIM-02"
    assert "14/11/2026 22:10:00" in claimed.last_activity


def test_T07_claim_in_progress_rejected(fixture):
    _, svc = fixture
    new = svc.create_task(description="Mission", creator_chat="Chat 002", phase="Démo",
                          instruction="Consigne", justified=True)
    svc.claim(new.id, actor="GPT-6", session="SIM-02", note="Ouverture")
    with pytest.raises(ValidationError, match="Impossible de prendre"):
        svc.claim(new.id, actor="Other", session="SIM-03", note="Reprise injustifiée")


def test_T08_two_history_appends_preserve_original_exactly(fixture):
    _, svc = fixture
    before = svc.find("LOG-001").history
    svc.annotate("LOG-001", actor="GPT-6", session="S1", note="Transmission un")
    intermediate = svc.find("LOG-001").history
    svc.annotate("LOG-001", actor="GPT-6", session="S2", note="Transmission deux")
    result = svc.find("LOG-001").history
    assert intermediate.startswith(before)
    assert result.startswith(intermediate)
    assert result.count("Transmission") >= 2


def test_T09_done_requires_verified_evidence(fixture):
    _, svc = fixture
    new = svc.create_task(description="Résultat", creator_chat="Chat 002", phase="Tests",
                          instruction="Critère", justified=True)
    svc.claim(new.id, actor="GPT-6", session="S", note="Je commence")
    with pytest.raises(ValidationError, match="Preuve HTTPS"):
        svc.set_status(new.id, new_status="Fait", actor="GPT-6", session="S", reason="Tout est fait")
    assert svc.find(new.id).status == "En cours"
    done = svc.set_status(new.id, new_status="Fait", actor="GPT-6", session="S",
                          reason="Résultat testé", evidence_url="https://example.org/verified", validated=True)
    assert done.status == "Fait" and "example.org" in done.deliverables_url
