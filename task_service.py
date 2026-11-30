"""Business rules, independent of Streamlit and Google credentials."""
from __future__ import annotations
import re
from urllib.parse import urlsplit
from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

from models import Task, ValidationError, ConflictError, STATUSES
from planning_store import revision

TIMEZONE = ZoneInfo("Europe/Paris")


def stamp(now=None):
    dt = now or datetime.now(TIMEZONE)
    if dt.tzinfo is None:
        raise ValidationError("Date sans fuseau non autorisée")
    dt = dt.astimezone(TIMEZONE)
    return dt.strftime("%d/%m/%Y %H:%M:%S")


def append_history(previous, text):
    if not text or not text.strip():
        raise ValidationError("Un commentaire explicatif est requis")
    return previous + ("\n\n" if previous else "") + text


def valid_https_link(url: str) -> bool:
    """Validate basic URL structure; this is not a remote reachability check."""
    if not isinstance(url, str) or any(c.isspace() or ord(c) < 32 for c in url):
        return False
    try:
        parsed = urlsplit(url)
        return parsed.scheme == "https" and bool(parsed.hostname) and not (parsed.username or parsed.password)
    except ValueError:
        return False


def deliverable_links(value: str) -> list[str]:
    """Return valid individual HTTPS links from the newline-delimited K cell."""
    seen = set()
    links = []
    for line in value.splitlines():
        link = line.strip()
        if valid_https_link(link) and link not in seen:
            links.append(link)
            seen.add(link)
    return links


def preserve_deliverables(previous: str, incoming: str) -> str:
    """Append a new link without replacing the existing K cell or duplicating it."""
    if not incoming:
        return previous
    if incoming in deliverable_links(previous):
        return previous
    return previous + ("\n" if previous and not previous.endswith("\n") else "") + incoming


class TaskService:
    def __init__(self, store, now=None):
        self.store = store
        self.now = now

    def _timestamp(self):
        return stamp(self.now)

    def tasks(self):
        return self.store.read_tasks()

    def find(self, task_id):
        found = [task for task in self.tasks() if task.id == task_id]
        if len(found) != 1:
            raise ValidationError(f"Tâche absente ou ambiguë : {task_id}")
        return found[0]

    def filter(self, query="", status="Tous", owner=""):
        selected = self.tasks()
        if status != "Tous":
            if status not in STATUSES:
                raise ValidationError("Filtre de statut inconnu")
            selected = [t for t in selected if t.status == status]
        if query:
            term = query.casefold()
            selected = [t for t in selected if term in (t.id+" "+t.description).casefold()]
        if owner:
            term = owner.casefold()
            selected = [t for t in selected if term in t.owner.casefold()]
        return selected

    def _id(self, tasks):
        numbers = [int(m.group(1)) for t in tasks if (m := re.fullmatch(r"LOG-(\d+)", t.id))]
        n = max(numbers, default=0)+1
        result = f"LOG-{n:03d}"
        if result in {t.id for t in tasks}:
            raise ConflictError("ID déjà présent")
        return result

    def create_task(self, *, description, creator_chat, phase, instruction, justified=False):
        if not justified:
            raise ValidationError("Vérifier la nécessité et l'absence de doublon")
        if not description.strip() or not instruction.strip() or not phase.strip():
            raise ValidationError("Description, consigne et phase requises")
        if not re.fullmatch(r"Chat \d{3}", creator_chat):
            raise ValidationError("Déposeur : format Chat NNN obligatoire")
        existing = self.tasks()
        normalized = " ".join(description.casefold().split())
        if any(" ".join(t.description.casefold().split()) == normalized for t in existing):
            raise ConflictError("Tâche descriptive déjà présente")
        ts = self._timestamp()
        new = Task(
            self._id(existing), ts[:10], ts[11:16], creator_chat, description.strip(),
            "À faire", "À attribuer à une IA", instruction.strip(), ts, "non attribuée", "", phase.strip(),
        )
        return self.store.create(new)

    def claim(self, task_id, *, actor, session, note):
        original = self.find(task_id)
        if original.status != "À faire":
            raise ValidationError(f"Impossible de prendre en charge depuis {original.status}")
        if not actor.strip() or not session.strip():
            raise ValidationError("Responsable et session requis")
        ts = self._timestamp()
        updated = replace(original, status="En cours", owner=actor.strip(),
                          session_id=session.strip(), last_activity=ts,
                          history=append_history(original.history, f"[OUVERTURE — {ts}]\nSession : {session}\nIntervenant : {actor}\n{note}"))
        return self.store.commit(updated, expected_revision=revision(original))

    def annotate(self, task_id, *, actor, session, note):
        original = self.find(task_id)
        if not actor.strip() or not session.strip():
            raise ValidationError("Responsable et session requis")
        ts = self._timestamp()
        updated = replace(original, history=append_history(original.history,
                          f"[TRANSMISSION — {ts}]\nSession : {session}\nIntervenant : {actor}\n{note}"),
                          last_activity=ts, session_id=session.strip(), owner=actor.strip())
        return self.store.commit(updated, expected_revision=revision(original))

    def set_status(self, task_id, *, new_status, actor, session, reason,
                   evidence_url="", validated=False):
        original = self.find(task_id)
        allowed = {"En cours": ("À vérifier", "Fait", "Bloqué"),
                   "À vérifier": ("En cours", "Fait", "Bloqué"),
                   "Bloqué": ("En cours",), "À faire": (), "Fait": ()}
        if new_status not in allowed.get(original.status, ()):
            raise ValidationError(f"Transition interdite : {original.status} → {new_status}")
        if not actor.strip() or not session.strip() or not reason.strip():
            raise ValidationError("Auteur, session et justification requis")
        # Toute URL ajoutée à K, quel que soit le nouveau statut, doit être valide.
        # La validation est syntaxique ; elle ne prouve pas l'accessibilité distante.
        if evidence_url and not valid_https_link(evidence_url):
            raise ValidationError("Preuve HTTPS invalide (K inchangée)")
        if new_status == "Fait":
            if not validated or not valid_https_link(evidence_url):
                raise ValidationError("Preuve HTTPS vérifiée et validation explicite requises pour Fait")
        ts = self._timestamp()
        link = preserve_deliverables(original.deliverables_url, evidence_url.strip())
        history = append_history(original.history,
                 f"[CHANGEMENT DE STATUT — {ts}]\n{original.status} → {new_status}\n"
                 f"Session : {session}\nAuteur : {actor}\nMotif : {reason}\n"
                 f"Preuve : {evidence_url or 'non requise pour ce statut'}\nValidation déclarée : {validated}")
        updated = replace(original, status=new_status, owner=actor.strip(), session_id=session.strip(),
                          history=history, last_activity=ts, deliverables_url=link)
        return self.store.commit(updated, expected_revision=revision(original))
