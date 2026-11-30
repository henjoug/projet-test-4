# Projet test 4 — LOG-002 — validation locale des tests UI T23–T25 (Chat 010)

Date : 30 novembre 2026 (Europe/Paris).
Statut : tests automatisés locaux vérifiés ; recette Chrome complète non effectuée.

## Sources vérifiées

- Archive initiale `Projet_test_4_prototype_Streamlit_V0_3.zip`, conservée dans le dossier Google Drive du projet.
- Correction V0.4 `main/app.py`, reconstruite selon le diff exact du commit `7fb41cc77277b5b9e1d4243a5640f9d75feb41de`.
- Suite de tests candidate `test/ui-actions-v0-4-chat009/tests/test_ui_smoke.py`, créée au Chat 009.
- Empreintes Git blob vérifiées sur les sept fichiers Python : `app.py` = `9f0b1efa3f3ca4a0ea1ffd0563196ac5a1bb8882`, `tests/test_ui_smoke.py` = `aecdaf97dce042dc79bdc7a58c9f12623e20744f`, autres modules/tests identiques aux blobs du dépôt GitHub.
- La suite T23–T25 a été intégrée au `main` dans le commit `8a0e92abd1b50d07cd735f8ebc7d792114121913` (lecture du blob GitHub après écriture conforme).

## Commandes exécutées et résultats

Environnement local : Python 3.13.5, pytest disponible.

```text
python -m pytest -q
..............................                                           [100%]
30 passed in 0.09s
python -m compileall -q app.py models.py planning_store.py task_service.py tests
COMPILE=OK
```

T23 : formulaire de création simulée → nouvelle tâche fictive `LOG-002` en JSON, sans écriture réelle.
T24 : formulaire de journal → ancien historique H intégralement préservé et note ajoutée.
T25 : tentative de prise en charge d'une tâche déjà `Fait` → erreur attendue, état JSON inchangé.
T01–T22 et les autres tests de régression : tous réussis dans la suite de 30 tests.

## Tentative de CI isolée

Un workflow GitHub Actions a été tenté sur la branche provisoire, sans modifier `main`. La tentative `46513635650` a été classée `failure` sans détail des étapes ni journaux disponibles. **Ce résultat ne constitue pas une exécution pytest échouée ; la cause technique du workflow n'est pas confirmée.** Le workflow expérimental a été supprimé ensuite de la branche, sans suppression des tests ni altération de l'historique Git.

## Limites restantes

- Tests automatisés réalisés avec une API Streamlit factice : **pas de preuve de rendu navigateur Chrome**, ni de la version actuellement servie par Streamlit Community Cloud.
- La correction V0.4 filtres/fiche et les parcours complets A:L, H/K, création, transitions et erreurs restent à vérifier dans une véritable session navigateur.
- Le mode Google Sheets de l'application est en lecture seule ; aucune écriture applicative réelle n'a été autorisée ni effectuée.
- La tâche LOG-002 reste **À vérifier**. L'alerte `ALT-20261130-LOG002-02` est ouverte dans le planning ; ne pas la reproduire sans fait nouveau.

## Transmission

La suite de 30 tests est sur `main` ; ne pas la réexécuter sans changement pertinent. Prochaine preuve utile : recette Chrome V0.4, notamment concordance filtres/tableau/fiche et disparition de la fiche lorsqu'aucun résultat n'est trouvé. Après une preuve de recette, actualiser le Planning `Projet test 4`, sans affecter les autres onglets.
