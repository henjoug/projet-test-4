# CANAL-VERIF — canal de vérification distant (version candidate)

Ce dépôt public contient le **code générique** du canal mutualisé. Il ne doit **jamais** contenir les sources, livrables, secrets, résultats détaillés ou données privées des projets consommateurs, y compris dans les commits, logs GitHub Actions et artefacts.

## Workflows actifs

- `.github/workflows/reusable-streamlit.yml` : workflow réutilisable (`workflow_call`) de contrôle Streamlit/Playwright sur un runner GitHub Actions, déclenché dans le contexte du dépôt appelant.
- `.github/workflows/canal-selftest.yml` : recette autonome sur **deux fixtures entièrement fictives**, avec assertions de textes distincts et tests unitaires de la politique d'entrée.
- `channel/browser_smoke.py` : test navigateur sans interaction, capture d'écran ni artefact ; une URL Streamlit Cloud publique est optionnelle.

Le workflow historique qui testait l'ancienne démonstration Streamlit a été retiré du déclenchement GitHub Actions. Les sources de cette démonstration restent dans l'historique du dépôt ; elles ne constituent pas l'interface du canal.

## Conditions de sécurité et limites

Le workflow générique utilise `contents: read`, ne propage pas de secrets, ne persiste pas les identifiants de checkout et ne charge aucun artefact de test. **Ne jamais transmettre d'information confidentielle en paramètre de workflow ou dans les journaux publics.**

Les tests synthétiques ne valident pas à eux seuls l'isolation de plusieurs dépôts consommateurs, la séparation des droits, le transport privé de données ni la recette de bout en bout sur des projets tiers. L'usage généralisé nécessite ces vérifications et une autorisation explicite. **FEU VERT : NON.**
