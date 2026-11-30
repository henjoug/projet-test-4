# Rapport de correction et vérification — LOG-002 — Prototype V0.2

Projet : **Projet test 4** (`sheetId=589883327`). Date : **30 novembre 2026**. Intervention : Chat 003.

## Point de reprise vérifié

Archive source V0.1 récupérée depuis le dossier Google Drive officiel du projet. Le rapport V0.1 atteste 17 tests réussis le 14/11/2026, sans validation de l'interface dans un navigateur. Son contenu est conservé dans `TEST_REPORT_V0_1_ARCHIVE.md`.

## Défaut identifié, correction et portée

Dans `TaskService.set_status`, une preuve nouvelle `evidence_url` écrasait `deliverables_url` (colonne K) au lieu de conserver les références précédentes. Un historique K contenant plusieurs liens était donc perdu pendant la transition simulée. De plus, la fiche Streamlit considérait toutes les lignes de K comme un lien unique, et le contrôle « HTTPS » acceptait des valeurs syntaxiquement invalides telles que `https://`.

V0.2 : `preserve_deliverables` ajoute une nouvelle preuve à K sans remplacement ni doublon ; `deliverable_links` isole les URL HTTPS valides et la fiche affiche chaque lien séparément ; `valid_https_link` exige une structure HTTPS et rejette les espaces, identifiants dans les URL et URL malformées. Le contrôle reste **syntaxique uniquement** ; il ne vérifie pas l'accessibilité distante ni la provenance d'une preuve.

## Tests effectivement exécutés dans l'environnement isolé

Commande : `python -m pytest -q`

Résultat : **22 passed** (30/11/2026).

- T01–T12 et les quatre tests d'intégrité historiques : conservés et toujours réussis.
- T13 : K ancien conservé et nouvelle URL ajoutée sans doublon lors d'une transition de statut : **PASS**.
- T14 : rejet de plusieurs URL HTTPS invalides et conservation exacte du fichier de simulation : **PASS**.
- T15 : extraction de plusieurs liens valides de K, ordre préservé et doublons ignorés : **PASS**.
- T16 : exécution du parcours principal de `app.py` contre un faux module Streamlit et vérification de l'affichage de deux liens distincts : **PASS**.
- T17 : exécution simulée du mode Google lecture seule sans authentification : message d'erreur attendu, aucune création de stockage JSON : **PASS**.

Commande : `python -m compileall -q app.py models.py planning_store.py task_service.py tests`

Résultat : **PASS** (aucune erreur de compilation Python).

Le test T16–T17 représente une **simulation du code d'interface**, pas une navigation avec Streamlit réellement installé ni une vérification visuelle. Aucun test métier antérieurement réussi n'a été relancé pour résoudre un ancien blocage d'installation ; la suite complète a été exécutée pour vérifier l'absence de régression après modification du code métier.

## Limites encore présentes

- Le package `streamlit` est absent de l'environnement, comme précédemment documenté ; le lancement effectif par `streamlit run app.py` et le rendu navigateur restent **NON TESTÉS**.
- Connexion Google réelle non authentifiée ; mode Google de ce prototype uniquement en lecture, et jamais utilisé pour écrire dans le Planning.
- Les URL sont validées structurellement, pas par requête HTTPS. Une déclaration d'opérateur ne vaut pas une validation externe.
- Persistance locale JSON non transactionnelle entre plusieurs processus, démo mono-opérateur.
- Version V0.2 **provisoire et non adoptée officiellement**. Le statut LOG-002 doit rester « À vérifier » tant qu'une vérification UI indispensable n'a pas été réalisée.

## Transmission

Conserver V0.1 et sa preuve historique. Pour la suite : utiliser un environnement avec Streamlit installé et lancer l'interface réelle ; vérifier lecture des listes, filtres, fiche H/K, création simulée, changement de statut et erreurs. Ne pas répéter de tests déjà prouvés sans modification du code ou des conditions. Aucun changement de schéma A:L ni d'un autre onglet. Ne pas connecter le mode écriture Google sans autorisation distincte.
