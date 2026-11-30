"""Contract for Projet test 4: exactly twelve columns A:L; one worksheet per project."""
from __future__ import annotations
from dataclasses import dataclass, fields
import os

PROJECT = "Projet test 4"
SHEET_ID = os.environ.get("PLANNING_SHEET_ID", "")
SPREADSHEET_ID = os.environ.get("PLANNING_SPREADSHEET_ID", "")
HEADERS = (
    "ID", "Date", "Heure", "Déposeur", "Tâche à réaliser", "Statut",
    "Réalisé par", "Commentaire IA", "Dernière intervention", "Session IA",
    "Lien des livrables", "Étape du projet",
)
STATUSES = ("À faire", "En cours", "À vérifier", "Fait", "Bloqué")

class ContractError(ValueError):
    """The worksheet data violates the 12-column project contract."""

class ConflictError(RuntimeError):
    """A row changed since it was inspected; no write was made."""

class ValidationError(ValueError):
    """An operation violates a business rule."""


def validate_headers(headers):
    if tuple(headers) != HEADERS:
        raise ContractError(f"Schéma A:L invalide : attendu {len(HEADERS)} en-têtes exacts; obtenu {list(headers)!r}")


@dataclass(frozen=True)
class Task:
    id: str
    created_date: str
    created_time: str
    creator_chat: str
    description: str
    status: str
    owner: str
    history: str
    last_activity: str
    session_id: str
    deliverables_url: str
    phase: str

    @classmethod
    def from_row(cls, row):
        if len(row) != len(HEADERS):
            raise ContractError(f"Ligne : {len(row)} valeurs au lieu de 12")
        if not all(isinstance(value, str) for value in row):
            raise ContractError("Les valeurs doivent être du texte après normalisation")
        task = cls(*row)
        if not task.id.strip():
            raise ContractError("ID vide")
        if task.status not in STATUSES:
            raise ContractError(f"Statut invalide : {task.status!r}")
        return task

    def as_row(self):
        return [getattr(self, fld.name) for fld in fields(self)]
