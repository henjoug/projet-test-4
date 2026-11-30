> **Version V0.4 corrective (30/11/2026), non validée en recette navigateur.** Correction du décalage entre filtres et fiche de tâche, en conservant les sécurités de V0.3. Le déploiement automatique de `main` est à confirmer dans Chrome.

# Projet test 4 — Prototype de suivi des tâches IA V0.4

**Statut : correctif V0.4 intégré sur `main` (simulation JSON), déploiement navigateur à vérifier, aucune écriture applicative dans Google Sheets.** [Ouvrir l’application](https://projet-test-4.streamlit.app/). Le 30/11/2026, l’utilisateur a confirmé son ouverture et son fonctionnement dans Google Chrome. Cette déclaration ne constitue pas une recette fonctionnelle indépendante de tous les écrans.

Ce prototype Streamlit répond à la tâche `LOG-002`, selon le document de spécification V0.2. Cette version est une correction incrémentale de V0.2, pas une reconstruction du projet. Il utilise **exactement les douze colonnes A:L** et **le nom de l'onglet** pour identifier le projet. Le mode local crée un fichier `demo_store.json` avec **des données fictives**, et n'ouvre jamais le planning officiel pour écrire. Aucun autre projet n'est traité.

## Installer et lancer

Python **3.11+** :

```bash
python -m venv .venv
source .venv/bin/activate    # Sous Windows : .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Par défaut : « Simulation locale ». L'application crée `demo_store.json` au premier lancement. Conserver ce fichier pour retrouver les modifications simulées, ou le supprimer pour réinitialiser le jeu de démonstration. Ne jamais remplacer un fichier de production par ce JSON. **Attention au déploiement public : le fichier JSON est commun aux sessions servies par le même processus, sans isolation par utilisateur et sans garantie de persistance au redémarrage. Ne saisir que des données fictives non sensibles.**

## Fonctions

- Lecture, recherche ID/texte, filtres statut/responsable, fiche complète et journal H intégral.
- Création de tâche simulée avec ID `LOG-NNN` unique, date/heure Europe/Paris, déposeur `Chat NNN`, statut initial `À faire`.
- Prise en charge `À faire → En cours`, commentaire append-only, transitions motivées et exigence de preuve pour `Fait`.
- Conflits détectés par empreinte SHA-256 de la ligne lors d'une mise à jour locale ; ceci **ne constitue pas une transaction atomique multi-processus**.
- Blocage des modifications A:E et vérifications du schéma à douze colonnes.
- **V0.2 : conservation append-only de K via le service métier**, même lorsque l'opérateur fournit une nouvelle preuve HTTPS pour une transition vers « Fait » ; rejet des liens HTTPS structurellement invalides ; présentation séparée des liens de livrables dans la fiche. Cela ne remplace pas la vérification réelle des documents distants.
- **V0.3 : toute preuve URL fournie lors d’une transition doit être syntaxiquement HTTPS, même lorsque le statut cible n’est pas « Fait ». Le stockage local refuse en outre un remplacement direct de la valeur K existante.** Les anciens liens sont conservés sans duplication par la couche métier.
- **V0.4 : le sélecteur de la fiche suit les filtres actifs** (recherche, statut, responsable) ; aucune fiche n'est affichée si aucun résultat n'existe. Deux tests de régression T21–T22 ajoutés.
- Adaptateur Google Sheets **lecture seule optionnel** : nécessite `GOOGLE_CREDENTIALS_PATH`, un compte de service autorisé à lire la feuille et les dépendances Google. Il vise le classeur et l'onglet exacts du projet ; aucune écriture réelle n'est implémentée dans cette version.
- Aucun secret dans le code. Ne jamais placer les jetons, mots de passe ou JSON de service dans le dépôt.

## Tests

```bash
python -m pytest -q
python -m compileall -q app.py models.py planning_store.py task_service.py tests
```

Les tests T01–T12 sont présents (T02 est paramétré sur 9 et 11 colonnes), ainsi que les contrôles T13–T20 de non-régression, validation HTTPS, intégrité de K et parcours simulés de l'interface. **30 tests sur 30 réussis le 30/11/2026 sous Python 3.13.5, à partir des fichiers dont les empreintes Git correspondent exactement à la V0.4 de `main` après intégration de T23–T25 (commit `8a0e92abd1b50d07cd735f8ebc7d792114121913`).** Les 27 tests précédents avaient déjà réussi sur la branche candidate V0.4 ; les trois nouveaux couvrent création simulée, journal H et refus d'une prise en charge invalide. Voir [`TEST_REPORT_V0_4_CHAT010.md`](TEST_REPORT_V0_4_CHAT010.md). `test_ui_smoke.py` remplace les appels Streamlit par un faux module : il teste l'exécution du code des parcours UI, **pas le rendu dans un navigateur**. Les tests utilisent exclusivement des fichiers temporaires et des données fictives. Aucun test Google réel n'est effectué par cette suite.

## Structure

- `app.py` : interface Streamlit, simulation par défaut, actions uniquement locales.
- `models.py` : contrat A:L, statuts, exceptions, modèle `Task`.
- `planning_store.py` : persistance locale JSON, contrôle d'empreinte et adaptateur Google en lecture seule.
- `task_service.py` : règles métier, horodatages, historique append-only, validations.
- `tests/` : tests d'acceptation et tests d'intégrité.
- `.streamlit/secrets.toml.example` : indication de configuration, sans secret.
- `TEST_REPORT.md` : résultats vérifiés du 30/11/2026 pour V0.3.
- `TEST_REPORT_V0_4_CHAT010.md` : 30 tests automatisés locaux V0.4 réussis ; limites du navigateur et de la CI documentées.
- `TEST_REPORT_V0_1_ARCHIVE.md` et `TEST_REPORT_V0_2_ARCHIVE.md` : rapports précédents préservés.

## Limites et prochaine étape

1. Le mode Google est volontairement **lecture seule**. Toute écriture réelle nécessitera un adaptateur distinct avec contrôles de validation, relecture pré-écriture, réconciliation d'erreur et relecture après écriture. La lecture puis l'écriture Google ne forment pas automatiquement une opération atomique.
2. La preuve HTTPS et l'attestation de validation sont saisies par l'opérateur : elles ne sont **pas vérifiées automatiquement** sur le web par la démo.
3. Les opérations JSON locales ne garantissent pas l'exclusivité entre processus indépendants. Démo mono-opérateur uniquement.
4. Déploiement Streamlit Community Cloud initial effectué sur `main` / `app.py` ; fonctionnement de V0.3 dans Google Chrome déclaré par l’utilisateur le 30/11/2026. La mise à jour vers V0.4 doit être confirmée après redéploiement automatique. La recette indépendante complète (affichage, filtres, fiche A:L, H/K, création, transitions, erreurs) n'est pas attestée. Une tentative de consultation externe automatisée n'a pas permis d'accéder à l'interface ; ce résultat ne démontre pas que l'application est en panne.
5. Le document V0.2 est un cadrage fonctionnel, pas un plan directeur définitivement approuvé.

**Sources :** [Planning — Projet test 4](https://docs.google.com/spreadsheets/d/1ILOcgtQjYnmHzg7GBXZ-wcBaeBTldXJ8WbrgYhK2tko/edit#gid=589883327) ; [spécification V0.2](https://docs.google.com/document/d/1pAuB00NBCFGyd685eFSQyAYRbdP1PgiYO28yHauxI3I/edit).
