# CANAL-VERIF — outils de vérification distante

Ce dépôt public contient uniquement l'outillage générique. Le canal fournit et maintient les outils ; chaque projet choisit, exécute et analyse ses propres tests, dans son propre environnement autorisé. Aucun envoi central d'applications ni restitution centrale des rapports. Aucun secret, source privée, résultat privé ou donnée de projet dans ce dépôt, ses logs ou ses artefacts.

## Utilisation autonome

1. Choisir un environnement d'exécution autorisé par le projet : runner GitHub Actions du projet uniquement si les sources, entrées et résultats peuvent légalement y être traités, ou environnement privé déjà disponible. Un dépôt public et ses logs ne sont pas un espace privé. Ne jamais publier des sources privées pour obtenir un runner gratuit.
2. Réutiliser une copie de `channel/browser_smoke.py` provenant d'une révision vérifiée. Installer Playwright/Chromium et Streamlit dans cet environnement (selon ses autorisations). Le projet garde ses sources, lance son application et ses tests lui-même.
3. Exemple sur une fixture fictive uniquement :
   ```sh
   python -m pip install streamlit playwright
   python -m playwright install chromium
   python -m streamlit run app.py --server.headless=true --server.address=127.0.0.1 --server.port=8501
   # Dans un autre processus, une fois le serveur prêt :
   python channel/browser_smoke.py --url http://127.0.0.1:8501/ --mode local --expected-text "CANAL-VERIF"
   ```
   Le contrôle vérifie le rendu, l'absence d'exception Streamlit et un libellé exact facultatif. Code retour 0 = contrôle réussi, 1 = échec. Il ne teste pas toutes les fonctionnalités de l'application. Le projet choisit ses tests complémentaires. Ne pas utiliser de libellé privé sur un runner public.
4. Le projet conserve ses preuves et rapports dans son propre stockage privé autorisé. Le script ne transfère rien vers le canal ni vers Drive. Le projet décide du traitement des résultats et des corrections.

Un runner GitHub distant peut fonctionner ordinateur éteint si le projet dispose déjà de l'environnement et des autorisations nécessaires. L'outillage ne crée aucun hébergement privé ni ne garantit la gratuité d'un runner privé. Le workflow central refuse les dépôts extérieurs ; copier l'outil générique n'autorise pas à modifier le canal.

## Auto-tests du canal

- `.github/workflows/canal-selftest.yml` : fixtures fictives A/B, contrat, statut local via `app.py` et contrôle Cloud public.
- `.github/workflows/reusable-streamlit.yml` : auto-tests centraux uniquement ; refus des appels externes avant checkout, permissions de lecture, pas de secrets hérités ni d'artefacts.
- `channel/browser_smoke.py` : outil générique autonome. Le mode cloud accepte uniquement des racines HTTPS Streamlit Cloud ; ne l'utiliser que sur une application publique autorisée. Aucun formulaire, screenshot ou téléchargement. Le réveil automatique éventuel est réservé à la page publique du canal.

Page publique : https://projet-test-4.streamlit.app/. Exécutions : https://github.com/henjoug/projet-test-4/actions/workflows/canal-selftest.yml. Le contrôle automatisé du rendu Cloud reste à valider ; HTTP 200 seul ne prouve pas le rendu.

## Composants historiques

Les composants expérimentaux de courtier Drive, restitution centralisée, récupération de stages et Podman restent conservés sans activation. Ils ne sont ni des prérequis à l'utilisation autonome des outils, ni des services disponibles. Leurs tests synthétiques restent en place. L'historique Git conserve les descriptions précédentes.
