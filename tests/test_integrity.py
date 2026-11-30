"""Integrity acceptance tests T02, T05, T10–T12 and additional invariants."""
from __future__ import annotations
import json
from dataclasses import replace
import pytest
from models import HEADERS, ContractError, ConflictError, ValidationError
from planning_store import LocalJSONStore, GoogleSheetsReadOnlyStore, revision
from task_service import TaskService

@pytest.fixture()
def storage(tmp_path):
    store = LocalJSONStore(tmp_path / "tasks.json")
    store.bootstrap()
    return store

@pytest.mark.parametrize("n", [9, 11])
def test_T02_reject_old_header_schemes(storage, n):
    payload = storage._read()
    payload["headers"] = list(HEADERS[:n])
    storage.path.write_text(json.dumps(payload), encoding="utf-8")
    before = storage.path.read_bytes()
    with pytest.raises(ContractError):
        storage.read_tasks()
    assert storage.path.read_bytes() == before


def test_T05_duplicate_id_no_overwrite(storage):
    original = storage.read_tasks()[0]
    before = storage.path.read_bytes()
    with pytest.raises(ConflictError, match="ID déjà"):
        storage.create(original)
    assert storage.path.read_bytes() == before


def test_T10_stale_row_conflict(storage):
    old = storage.read_tasks()[0]
    expected = revision(old)
    current = replace(old, history=old.history+"\nmutation externe")
    storage.commit(current, expected_revision=expected)
    before = storage.path.read_bytes()
    with pytest.raises(ConflictError, match="a changé"):
        storage.commit(replace(old, status="À vérifier"), expected_revision=expected)
    assert storage.path.read_bytes() == before


def test_T11_failed_google_api_simulation_does_not_claim_success(storage):
    before = storage.path.read_bytes()
    class FailingGoogleStore:
        def read_tasks(self):
            raise ConnectionError("Google API indisponible (simulation)")
    with pytest.raises(ConnectionError, match="Google API"):
        TaskService(FailingGoogleStore()).tasks()
    assert storage.path.read_bytes() == before


def test_T12_no_other_sheet_no_header_write(storage):
    before = storage._read()
    item = storage.read_tasks()[0]
    storage.commit(replace(item, history=item.history+"\nCommentaire simulé"),
                   expected_revision=revision(item))
    after = storage._read()
    assert after["headers"] == before["headers"] == list(HEADERS)
    assert after["sheet_name"] == before["sheet_name"] == "Projet test 4"
    assert set(after) == {"sheet_name", "headers", "rows"}
    assert after["rows"][0][:7] == before["rows"][0][:7]
    remote = GoogleSheetsReadOnlyStore()
    with pytest.raises(PermissionError):
        remote.commit(item, expected_revision=revision(item))
    with pytest.raises(PermissionError):
        remote.create(item)


def test_creator_and_AE_immutability(storage):
    item = storage.read_tasks()[0]
    before = storage.path.read_bytes()
    with pytest.raises(ValidationError, match="A:E"):
        storage.commit(replace(item, creator_chat="Chat 999"), expected_revision=revision(item))
    assert storage.path.read_bytes() == before


def test_history_cannot_be_removed(storage):
    item = storage.read_tasks()[0]
    with pytest.raises(ValidationError, match="H"):
        storage.commit(replace(item, history="deleted"), expected_revision=revision(item))


def test_reject_unknown_sheet(storage):
    payload = storage._read()
    payload["sheet_name"] = "Projet test 5"
    storage.path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ContractError):
        storage.read_tasks()


def test_duplicate_description_rejected(storage):
    svc = TaskService(storage)
    svc.create_task(description="Nouvelle Tâche", creator_chat="Chat 002", phase="Tests",
                    instruction="consigne", justified=True)
    with pytest.raises(ConflictError):
        svc.create_task(description="nouvelle  tâche", creator_chat="Chat 002", phase="Tests",
                        instruction="consigne", justified=True)


def test_T13_status_evidence_does_not_destroy_previous_K(storage):
    """Previously verified K links must survive a status change."""
    old = storage.read_tasks()[0]
    baseline = "https://drive.google.com/file/d/old/view\nhttps://docs.google.com/document/d/older/edit"
    saved = storage.commit(replace(old, status="À vérifier", deliverables_url=baseline),
                           expected_revision=revision(old))
    from task_service import preserve_deliverables
    new_url = "https://drive.google.com/file/d/new/view"
    assert preserve_deliverables(saved.deliverables_url, new_url) == baseline + "\n" + new_url
    assert preserve_deliverables(baseline, baseline.splitlines()[0]) == baseline
    from task_service import TaskService
    service = TaskService(storage)
    result = service.set_status("LOG-001", new_status="Fait", actor="Tester", session="SIM-3",
                                reason="Preuve contrôlée sur jeu simulé", evidence_url=new_url,
                                validated=True)
    assert result.deliverables_url == baseline + "\n" + new_url
    assert storage.read_tasks()[0].deliverables_url == result.deliverables_url


def test_T14_reject_invalid_https_evidence_without_mutation(storage):
    service = TaskService(storage)
    cases = ["https://", "https://  ", "https://a.example/with space",
             "https://user:pass@example.com/fichier", "http://example.com/file", "https://[broken"]
    original = storage.read_tasks()[0]
    storage.commit(replace(original, status="À vérifier"), expected_revision=revision(original))
    original = storage.path.read_bytes()
    for evidence in cases:
        with pytest.raises(ValidationError, match="Preuve HTTPS"):
            service.set_status("LOG-001", new_status="Fait", actor="Tester", session="SIM-3",
                               reason="Test", evidence_url=evidence, validated=True)
        assert storage.path.read_bytes() == original


def test_T15_multilink_K_extraction_preserves_order_and_deduplicates():
    from task_service import deliverable_links
    urls = "https://docs.google.com/document/d/a/edit\n\nhttps://drive.google.com/file/d/b/view\nhttps://docs.google.com/document/d/a/edit\ntexte non URL"
    assert deliverable_links(urls) == ["https://docs.google.com/document/d/a/edit", "https://drive.google.com/file/d/b/view"]


def test_T18_reject_invalid_evidence_for_non_final_transition(storage):
    """A non-Fait transition must never add an invalid link to K."""
    svc = TaskService(storage)
    item = svc.find("LOG-001")
    saved = storage.commit(replace(item, status="En cours"), expected_revision=revision(item))
    before = storage.path.read_bytes()
    for candidate in ("http://example.com/test", "https://", "https://example.com/has space"):
        with pytest.raises(ValidationError, match="Preuve HTTPS"):
            svc.set_status(saved.id, new_status="À vérifier", actor="Tester", session="SIM-4",
                           reason="Simulation", evidence_url=candidate)
        assert storage.path.read_bytes() == before


def test_T19_store_rejects_direct_K_replacement(storage):
    """Defend the K append-only invariant at the persistence boundary."""
    initial = storage.read_tasks()[0]
    old_k = "https://drive.google.com/file/d/old/view"
    stored = storage.commit(replace(initial, deliverables_url=old_k),
                            expected_revision=revision(initial))
    before = storage.path.read_bytes()
    with pytest.raises(ValidationError, match="K doit conserver"):
        storage.commit(replace(stored, deliverables_url="https://drive.google.com/file/d/new/view"),
                       expected_revision=revision(stored))
    assert storage.path.read_bytes() == before


def test_T20_K_append_preserves_existing_newline(storage):
    """Existing newline delimiters in K stay unchanged after a validated append."""
    initial = storage.read_tasks()[0]
    old_k = "https://drive.google.com/file/d/old/view\n"
    stored = storage.commit(replace(initial, status="En cours", deliverables_url=old_k),
                            expected_revision=revision(initial))
    svc = TaskService(storage)
    out = svc.set_status(stored.id, new_status="À vérifier", actor="Tester", session="SIM-5",
                         reason="Simulation", evidence_url="https://docs.google.com/document/d/new/edit")
    assert out.deliverables_url == old_k + "https://docs.google.com/document/d/new/edit"
