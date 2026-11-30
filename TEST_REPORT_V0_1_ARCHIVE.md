# Rapport de tests — LOG-002 — Prototype V0.1

Date : 14 novembre 2026. Projet : **Projet test 4**, `sheetId=589883327`.

## Tests effectivement exécutés

Commande : `python -m pytest -q`

Résultat observé : **17 passed in 0.09s**.

| Cas V0.2 | Exécution en simulation | Résultat |
|---|---|---|
| T01 | Lecture des 12 colonnes A:L exactes | PASS |
| T02 | Rejet des schémas 9 et 11 colonnes (paramétré) | PASS (2 cas) |
| T03 | Filtres statut/ID sans écriture | PASS |
| T04 | Création de deux ID distincts avec date/heure Paris | PASS |
| T05 | Refus de création avec ID dupliqué | PASS |
| T06 | Prise en charge À faire → En cours | PASS |
| T07 | Refus de ré-entrée En cours non justifiée | PASS |
| T08 | Deux ajouts à H avec conservation exacte du préfixe | PASS |
| T09 | Refus de Fait sans preuve et acceptation avec preuve déclarée | PASS |
| T10 | Révision devenue obsolète ; refus de l'écriture | PASS |
| T11 | Échec Google simulé propagé, données locales préservées | PASS |
| T12 | Protection de la ligne d'en-têtes et de l'identité de projet ; adaptateur Google non écrivant | PASS |

Tests additionnels : immutabilité A:E, rejet de suppression de l'historique, rejet d'un autre onglet, rejet de création de tâches à description identique (**4 PASS**).

Commande : `python -m compileall -q app.py models.py planning_store.py task_service.py`

Résultat : **PASS**, aucune erreur de syntaxe.

## Tests non effectués et limites

- **Démarrage Streamlit et navigation UI non vérifiés** : le package `streamlit` n'est pas disponible dans cet environnement, et une tentative `pip install` a échoué par absence de résolution DNS. Le code est présent et compilé, mais un test de rendu dans un environnement équipé reste nécessaire.
- **Connexion Google réelle non testée** : l'adaptateur Google en lecture seule n'a pas été authentifié ni exécuté contre le planning. Aucun essai d'écriture réelle n'a été effectué.
- Preuve HTTPS : le contrôle est fondé sur une déclaration opérateur, sans requête externe de validation du lien.
- Persistance JSON locale : atomique au remplacement de fichier, mais pas transactionnelle entre plusieurs processus.

**Verdict :** cœur métier et tests simulés T01–T12 validés ; **livraison provisoire à vérifier pour l'interface Streamlit et l'intégration Google**. Ne pas déclarer l'application complète validée.
