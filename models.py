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

def render_channel_status():
    """Public, read-only entry point: no consumer inputs or Drive access."""
    import streamlit as st

    st.set_page_config(page_title="CANAL-VERIF", layout="centered")
    st.title("CANAL-VERIF")
    st.caption("CANAL-VERIF — outils de vérification autonomes")
    st.success("Auto-tests synthétiques du canal disponibles dans GitHub Actions.")
    st.warning(
        "Chaque projet exécute ses propres tests dans son environnement autorisé. "
        "Aucun code, fichier, résultat privé ou secret ne doit être transmis ici."
    )
    st.subheader("Contrôler le canal")
    st.write(
        "Les auto-tests vérifient des applications Streamlit fictives, "
        "leur affichage dans Chromium et les protections du contrat d'entrée."
    )
    st.link_button(
        "Voir les exécutions GitHub Actions",
        "https://github.com/henjoug/projet-test-4/actions/workflows/canal-selftest.yml",
    )
    st.subheader("Applications des autres projets")
    st.info(
        "Réutilisez les outils génériques de vérification dans votre propre environnement. "
        "Conservez vos sources et rapports privés dans vos espaces autorisés. "
        "Aucun dépôt central des applications ni des résultats."
    )
    st.link_button("Guide d’utilisation autonome", "https://github.com/henjoug/projet-test-4#utilisation-autonome")
    st.caption(
        "Cette page ne propose aucun formulaire, téléchargement, "
        "accès à Google Drive ni lancement de tests de données privées."
    )


if __name__ == "__main__":
    render_channel_status()
