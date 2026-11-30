"""Local simulation store, optimistic change detection, and Google read-only adapter."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
from dataclasses import replace

from models import (PROJECT, SPREADSHEET_ID, SHEET_ID, HEADERS, Task, ContractError,
                    ConflictError, ValidationError, validate_headers)


def revision(task: Task) -> str:
    payload = json.dumps(task.as_row(), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def ensure_rows(rows):
    tasks = [Task.from_row(list(row)) for row in rows]
    keys = [t.id for t in tasks]
    if len(keys) != len(set(keys)):
        raise ContractError("IDs dupliqués dans l'onglet")
    return tasks


class LocalJSONStore:
    """Simulation file store. This is not a cross-process transactional database."""
    def __init__(self, path):
        self.path = Path(path)

    def bootstrap(self):
        if self.path.exists():
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        sample = [
            "LOG-001", "14/11/2026", "21:55", "Chat 001",
            "Exemple simulé : rédiger un cahier des charges", "Fait", "IA exemple",
            "[SIMULATION] Cahier des charges fictif produit.", "14/11/2026 21:55",
            "SIM-001", "", "Conception",
        ]
        self._save({"sheet_name": PROJECT, "headers": list(HEADERS), "rows": [sample]})

    def _read(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise ValidationError("Simulation absente : initialiser la démo") from exc
        if data.get("sheet_name") != PROJECT:
            raise ContractError("Onglet inattendu : aucun autre projet autorisé")
        validate_headers(data.get("headers", []))
        ensure_rows(data.get("rows", []))
        return data

    def _save(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, self.path)

    def read_tasks(self):
        data = self._read()
        return ensure_rows(data["rows"])

    def create(self, task: Task):
        data = self._read()
        tasks = ensure_rows(data["rows"])
        if any(t.id == task.id for t in tasks):
            raise ConflictError(f"ID déjà présent : {task.id}")
        data["rows"].append(task.as_row())
        self._save(data)
        return task

    def commit(self, updated: Task, *, expected_revision: str):
        data = self._read()
        tasks = ensure_rows(data["rows"])
        matches = [(i, t) for i, t in enumerate(tasks) if t.id == updated.id]
        if len(matches) != 1:
            raise ConflictError("La ligne cible est absente ou ambiguë")
        index, old = matches[0]
        if revision(old) != expected_revision:
            raise ConflictError("La ligne a changé depuis la dernière lecture")
        if (updated.id, updated.creator_chat, updated.created_date, updated.created_time,
            updated.description) != (old.id, old.creator_chat, old.created_date,
                                    old.created_time, old.description):
            raise ValidationError("A:E sont immuables pendant les transitions")
        if not updated.history.startswith(old.history):
            raise ValidationError("H doit préserver intégralement l'historique")
        if updated.deliverables_url != old.deliverables_url:
            # Préserver exactement les anciens octets logiques de K, en autorisant
            # seulement un ajout délimité, jamais une substitution silencieuse.
            prefix = old.deliverables_url
            separator = "" if not prefix or prefix.endswith("\n") else "\n"
            if prefix and not updated.deliverables_url.startswith(prefix + separator):
                raise ValidationError("K doit conserver intégralement les liens existants")
        if updated.status not in ("À faire", "En cours", "À vérifier", "Fait", "Bloqué"):
            raise ValidationError("Statut hors domaine")
        data["rows"][index] = updated.as_row()
        self._save(data)
        return updated


class GoogleSheetsReadOnlyStore:
    """Opt-in Google Sheets adapter: read only; no live write in this prototype."""
    def __init__(self, credentials_path=None):
        self.credentials_path = credentials_path

    def read_tasks(self):
        if not self.credentials_path:
            raise ValidationError("Chemin des identifiants de service Google absent")
        try:
            import gspread
            from google.oauth2.service_account import Credentials
        except ImportError as exc:
            raise RuntimeError("Installer les dépendances gspread et google-auth") from exc
        if not SPREADSHEET_ID or not SHEET_ID:
            raise ValidationError("Configuration privée du planning absente")
        scopes = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
        credentials = Credentials.from_service_account_file(self.credentials_path, scopes=scopes)
        client = gspread.authorize(credentials)
        sheet = client.open_by_key(SPREADSHEET_ID).worksheet(PROJECT)
        if str(sheet.id) != SHEET_ID:
            raise ContractError("L'identifiant d'onglet ne correspond pas au projet autorisé")
        values = sheet.get_all_values()
        if not values:
            raise ContractError("En-têtes absents")
        validate_headers(values[0])
        rows = [(row + [""] * 12)[:12] for row in values[1:] if any(c.strip() for c in row)]
        if any(len(row) > 12 for row in values[1:]):
            raise ContractError("Présence de valeurs au-delà de la colonne L")
        return ensure_rows(rows)

    def create(self, task: Task):
        raise PermissionError("Mode Google réel strictement en lecture seule")

    def commit(self, task: Task, *, expected_revision: str):
        raise PermissionError("Mode Google réel strictement en lecture seule")
