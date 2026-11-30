"""Projet test 4 — Streamlit prototype, simulation by default."""
from __future__ import annotations
import os
from pathlib import Path

import streamlit as st
from models import PROJECT, STATUSES, ContractError, ConflictError, ValidationError
from planning_store import LocalJSONStore, GoogleSheetsReadOnlyStore
from task_service import TaskService, deliverable_links

st.set_page_config(page_title="Suivi des tâches IA — Projet test 4", layout="wide")
st.title("Suivi des tâches IA")
st.caption("Projet test 4 · Contrat A:L (12 colonnes) · prototype V0.4 (recette à vérifier)")

with st.sidebar:
    st.header("Environnement")
    mode = st.radio("Source des données", ["Simulation locale", "Google Sheets (lecture seule)"], index=0)
    st.info("Aucune écriture Google réelle n'est possible depuis ce prototype.")
    st.markdown("[Planning du projet](https://docs.google.com/spreadsheets/d/1ILOcgtQjYnmHzg7GBXZ-wcBaeBTldXJ8WbrgYhK2tko/edit#gid=589883327)")

read_only = mode != "Simulation locale"
if read_only:
    st.warning("Mode Google réel : lecture seule. Les modifications sont désactivées.")
    store = GoogleSheetsReadOnlyStore(os.environ.get("GOOGLE_CREDENTIALS_PATH"))
else:
    st.success("Mode SIMULATION : jeu de données fictif stocké dans un JSON local.")
    store = LocalJSONStore(Path(__file__).parent / "demo_store.json")
    try:
        store.bootstrap()
    except Exception as exc:
        st.error(f"Initialisation impossible : {exc}")
        st.stop()

service = TaskService(store)
try:
    all_tasks = service.tasks()
except Exception as exc:
    st.error(f"Lecture impossible (aucune modification effectuée) : {type(exc).__name__} — {exc}")
    st.stop()

st.subheader("Tâches")
a, b, c = st.columns([3, 2, 2])
with a:
    query = st.text_input("Rechercher par ID ou texte", "")
with b:
    status_filter = st.selectbox("Statut", ["Tous", *STATUSES])
with c:
    owner_filter = st.text_input("Responsable contient", "")
filtered = service.filter(query, status_filter, owner_filter)
if not filtered:
    st.info("Aucune tâche ne correspond aux filtres.")
else:
    st.dataframe(
        [{"ID": t.id, "Tâche": t.description, "Statut": t.status,
          "Réalisé par": t.owner, "Dernière intervention": t.last_activity,
          "Étape": t.phase} for t in filtered],
        use_container_width=True, hide_index=True,
    )

if filtered:
    st.subheader("Fiche de tâche")
    # La sélection détaillée suit les filtres actifs du tableau.
    task_id = st.selectbox("ID", [t.id for t in filtered])
    task = service.find(task_id)
    with st.expander("Détail complet A:L", expanded=True):
        for key, value in zip(("ID", "Date", "Heure", "Déposeur", "Tâche à réaliser", "Statut",
                               "Réalisé par", "Commentaire IA", "Dernière intervention", "Session IA",
                               "Lien des livrables", "Étape du projet"), task.as_row()):
            if key != "Commentaire IA":
                st.text(f"{key} : {value}")
        st.text_area("H — Commentaire IA (intégral, lecture seule)", task.history, height=260, disabled=True)
        for link_number, link in enumerate(deliverable_links(task.deliverables_url), start=1):
            st.link_button(f"Ouvrir livrable {link_number}", link)

    if not read_only:
        st.subheader("Actions sur la simulation")
        action = st.selectbox("Action", ["Journal", "Prise en charge", "Transition de statut"])
        with st.form("action_form", clear_on_submit=False):
            actor = st.text_input("Intervenant", value="IA de démonstration")
            session = st.text_input("Session IA", value="SIM-SESSION-001")
            note = st.text_area("Justification / transmission", value="")
            new_status = None
            evidence_url = ""
            validated = False
            if action == "Transition de statut":
                new_status = st.selectbox("Nouveau statut", STATUSES)
                evidence_url = st.text_input("Lien de preuve (https:// si Fait)")
                validated = st.checkbox("J'atteste avoir vérifié la preuve et les tests", value=False)
            submitted = st.form_submit_button("Appliquer uniquement à la simulation")
        if submitted:
            try:
                if action == "Journal":
                    service.annotate(task_id, actor=actor, session=session, note=note)
                elif action == "Prise en charge":
                    service.claim(task_id, actor=actor, session=session, note=note)
                else:
                    service.set_status(task_id, new_status=new_status, actor=actor, session=session,
                                       reason=note, evidence_url=evidence_url, validated=validated)
                st.success("Simulation enregistrée dans le fichier JSON local.")
                st.rerun()
            except (ContractError, ConflictError, ValidationError, PermissionError, OSError) as exc:
                st.error(f"Action refusée : {exc}")

if not read_only:
    with st.expander("Créer une tâche dans la simulation (jamais dans le vrai planning)"):
        with st.form("create_form"):
            description = st.text_input("Description de la nouvelle tâche")
            creator_chat = st.text_input("Chat créateur", value="Chat 002")
            phase = st.text_input("Phase", value="Réalisation — démonstration")
            instruction = st.text_area("Instruction et critères")
            justified = st.checkbox("J'ai vérifié la nécessité et l'absence de doublon")
            created = st.form_submit_button("Créer en simulation")
        if created:
            try:
                result = service.create_task(description=description, creator_chat=creator_chat,
                                             phase=phase, instruction=instruction, justified=justified)
                st.success(f"{result.id} créée dans la simulation uniquement.")
                st.rerun()
            except (ContractError, ConflictError, ValidationError, OSError) as exc:
                st.error(f"Création refusée : {exc}")
