# Projet test 4 — correction provisoire des filtres UI

Date : 30 novembre 2026. Branche : `fix/filter-detail-v0-4-provisoire`.
Base : prototype Streamlit V0.3 existant, sans modification de `main`.

## Défaut observé à la lecture du code
Le tableau des tâches appliquait les filtres, tandis que le sélecteur « Fiche de tâche » proposait toutes les tâches (`all_tasks`).
Une recherche sans résultat continuait également d'afficher une fiche non filtrée.

## Correctif
- `app.py` : la fiche et ses options utilisent la liste `filtered` ; en l'absence de résultat, la fiche n'est pas affichée.
- `tests/test_ui_smoke.py` : deux tests de non-régression (T21 et T22), simulant des saisies de filtre.

## Contrôle technique effectué
Source de validation : archive V0.3 conservée dans Google Drive ; mêmes remplacements appliqués dans une copie locale.
Commande : `python -m pytest -q`.
Environnement de contrôle : Python 3.13.5, pytest 9.0.2.
Résultat : **27 tests réussis sur 27** (0,12 s).
`python -m compileall -q app.py models.py planning_store.py task_service.py tests` : aucune erreur.
L'ensemble des anciens tests a été relancé à cause du changement d'interface.
Tests Streamlit : émulation de l'API UI, **pas un rendu réel dans Chrome**.

## Limites et suite
La recette complète de l'interface dans Chrome demeure à effectuer sur une version candidate.
La branche n'est pas fusionnée ; la version `main` déployée demeure inchangée.
Le mode Google réel reste en lecture seule ; aucune écriture applicative n'a été exécutée sur le planning.
