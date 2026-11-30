# Rapport de correction — LOG-002 — Prototype V0.3 (provisoire)

Projet : Projet test 4 ; onglet Google Sheets `589883327` ; date : 30 novembre 2026 ; intervention : Chat 004.

## Source et périmètre

V0.3 créée à partir de l'archive V0.2 existante, sans réécrire V0.1 ni V0.2. Correction dans le code de simulation uniquement ; aucune écriture via le prototype dans Google Sheets. Le modèle conserve les douze champs A:L. Les précédents rapports sont archivés séparément dans le ZIP.

## Anomalies observées avant correction

1. `TaskService.set_status()` ne contrôlait la syntaxe HTTPS d'`evidence_url` que pour les transitions vers `Fait`. Une transition vers `À vérifier` ou `Bloqué` pouvait donc ajouter un lien HTTP ou malformé à K malgré le contrat « liens vérifiés ».
2. `LocalJSONStore.commit()` contrôlait que H restait append-only mais n'imposait pas le même principe à K. Une écriture directe avec la bonne révision pouvait remplacer toutes les références précédentes de K.

## Corrections

- Contrôle de la syntaxe HTTPS pour **chaque URL non vide**, sur **toutes les transitions** de statut, avant écriture. Le critère supplémentaire de validation déclarée reste exigé pour `Fait`.
- Protection de la persistance : lorsque K contient déjà des références, la nouvelle valeur doit conserver l'intégralité de l'ancienne chaîne et ajouter une continuation délimitée ; le remplacement est refusé. L'ordre et les sauts de ligne historiques sont préservés.
- Version d'interface et README identifiées `V0.3` ; aucune fonctionnalité extérieure au périmètre n'a été ajoutée.

## Contrôles exécutés

- `python -m pytest -q` → **25 passed** ; les 22 tests antérieurs ont été relancés parce que les modules métier et de stockage ont changé, et 3 nouveaux tests de non-régression ont été ajoutés :
  - T18 : URL malformée refusée lors d'une transition autre que `Fait`, octets du fichier inchangés ;
  - T19 : remplacement direct de K refusé par le stockage ;
  - T20 : ancien séparateur final de K préservé lors d'un ajout valide.
- `python -m compileall -q app.py models.py planning_store.py task_service.py tests` → **réussi**.
- Archive ZIP relue et son intégrité SHA-256 vérifiée après sa création.

## Limites et reprise

- `streamlit` n'est pas installé dans l'environnement de la présente intervention ; test d'interface réel, rendu navigateur, boutons et formulaires sous Streamlit : **NON TESTÉS**. Les T16/T17 restent des simulations d'API Streamlit. La tentative d'installation de la session antérieure avait échoué pour un problème réseau ; aucune nouvelle tentative identique inutile n'a été faite.
- Google Sheets réel : adaptateur de lecture seule ; aucune authentification/recette réelle effectuée ; aucune écriture autorisée par le prototype.
- Le contrôle des URL HTTPS demeure uniquement syntaxique : il ne garantit ni accessibilité ni véracité des preuves.
- Persistance locale JSON explicitement mono-opérateur, sans transaction interprocessus.
- Statut recommandé pour LOG-002 : `À vérifier`. Recette UI réelle nécessaire avant adoption officielle. La version V0.3 est expérimentale.
