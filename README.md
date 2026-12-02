# CANAL-VERIF — canal de vérification distant (version candidate)

Ce dépôt public contient le **code générique** du canal mutualisé. Il ne doit **jamais** contenir les sources, livrables, secrets, résultats détaillés ou données privées des projets consommateurs, y compris dans les commits, logs GitHub Actions et artefacts.

## Page de suivi Streamlit (publique, sans données de projet)

Les deux entrées `app.py` (déploiement Streamlit Cloud) et `models.py` (fixture de statut) affichent la même page publique d'état du canal. `app.py` délègue uniquement à `render_channel_status` ; l'ancien prototype est conservé dans l'historique Git et n'est plus exécuté par cette entrée. Le déploiement effectif de cette page sur Streamlit Cloud doit être vérifié séparément. Elle permet d'ouvrir les auto-tests GitHub Actions des fixtures fictives, sans champ de saisie, import de fichiers, connexion à Drive, journal de projet ou déclenchement de tests privés. Une éventuelle URL de déploiement n'est pas une preuve que le service privé est activé.

**Parcours disponible aujourd'hui :** ouvrir la page Streamlit, suivre le lien GitHub Actions, puis lire le résultat des jobs `fixture-a`, `fixture-b`, `fixture-status` et `contract`. Les tests restent publics et synthétiques. **Parcours non disponible :** envoyer une application ou des résultats confidentiels d'un projet consommateur. Aucun projet externe ne peut invoquer le workflow réutilisable en mode exécution réelle.

**Contrôle de veille Cloud (public uniquement)** : le smoke navigateur peut cliquer sur le bouton exact de réveil de Streamlit Community Cloud seulement si la page publique de statut `https://projet-test-4.streamlit.app/` l'affiche, sans formulaire, dépôt externe, donnée privée ou capture. Cette action ne prouve ni la disponibilité permanente du Cloud ni l'ouverture du canal aux consommateurs. Toute autre URL et toute redirection hors de cet hôte sont exclues de cette interaction.

## Workflows actifs

- `.github/workflows/reusable-streamlit.yml` : workflow réutilisable (`workflow_call`) de contrôle Streamlit/Playwright sur un runner GitHub Actions, déclenché dans le contexte du dépôt appelant.
- `.github/workflows/canal-selftest.yml` : recette autonome sur **deux fixtures entièrement fictives**, avec assertions de textes distincts et tests unitaires de la politique d'entrée.
- `channel/browser_smoke.py` : test navigateur sans interaction, capture d'écran ni artefact ; une URL Streamlit Cloud publique est optionnelle.

Le workflow historique qui testait l'ancienne démonstration Streamlit a été retiré du déclenchement GitHub Actions. Les sources de cette démonstration restent dans l'historique du dépôt ; elles ne constituent pas l'interface du canal.

## Verrou temporaire v0.8 : appels uniquement fictifs

Le workflow réutilisable **refuse les appels de tout dépôt extérieur** avant le moindre checkout. Même dans le dépôt central, il n'exécute que les fixtures synthétiques officielles A/B, avec chemins, libellés et dépendances prédéfinis ; le test Cloud et les tests pytest de projet sont désactivés pour ce mode. Il n'existe **aucune interface active permettant de transférer ou tester le code privé stocké dans Drive**. La présence d'une entrée workflow_call ne signifie donc pas que le canal est ouvert aux projets consommateurs.

Le stockage privé, les autorisations et les résultats des jeux de test Drive A/B sont consignés dans la documentation privée du projet (référence CANAL-VERIF), **pas dans ce dépôt**. Une future ouverture à des projets réels exige la mise en place et la recette d'un moteur isolé disposant d'un transport Drive authentifié, sans transmission de contenus privés à GitHub Actions.

## Limite des entrées privées simultanées (prototype)

Le composant expérimental `PrivateDriveBroker` borne les espaces de réception actifs avec `max_active_stages` (4 par défaut, de 1 à 32) **et** limite chaque projet à `max_active_stages_per_tenant` (1 par défaut, configurable entre 1 et la limite globale). Un même projet ne peut donc pas monopoliser les quatre emplacements d'un processus ; un autre projet garde sa capacité tant que le plafond global n'est pas atteint. Les excès sont refusés avant toute lecture Drive. La capacité globale et la capacité du projet sont restituées après sortie normale, exception de lecture, refus de quota ou erreur du consommateur. **Cette protection n'est valable que dans un processus** : elle ne remplace pas un quota distribué, une isolation par conteneur, un hôte privé, une authentification OAuth indépendante ou la purge après arrêt brutal. Les tests associés utilisent exclusivement des données fictives.

## Restitution privée des résultats — prototype de composant

`channel/private_results.py` prépare un envoi **depuis un hôte privé de confiance**, vers un dossier Google Drive déterminé par une configuration propre à chaque projet. Le compte rendu est limité à un statut (`pass`, `fail`, `error`) et aux deux compteurs numériques ; aucun journal, code, capture, détail de test ni message d'erreur ne peut entrer dans ce format. Le nom de fichier est aléatoire, l'API Google Drive doit confirmer le dossier parent et le type JSON. L'adaptateur refuse tout envoi sous GitHub Actions. La clé d'accès Google est fournie par l'hôte privé par projet, **jamais par GitHub**.

**Limite fondamentale :** seules des réponses simulées sont testées ; aucune écriture Drive réelle ni authentification OAuth multi-comptes n'a été effectuée. Un composant d'envoi n'est pas un hébergement privé, un exécuteur isolé ou une preuve de traitement de bout en bout. L'accès par projet, la sandbox des workloads et la purge après crash restent à démontrer avant toute activation.

## Récupération prudente des fichiers temporaires (expérimental)

Le broker marque désormais chaque répertoire temporaire de réception avec un marqueur générique sans donnée utilisateur. `channel/stage_recovery.py` propose `recover_abandoned_stages(root, confirm_exclusive_startup=True)` **uniquement sur un hôte POSIX privé**, à son redémarrage exclusif, tous les workers étant arrêtés. La récupération ne touche que les dossiers `canal-private-*` anciens d'au moins une heure, avec marqueur exact, permissions propriétaires et contenu strictement limité au marqueur et à `payload.bin`. Une entrée inconnue ou ambiguë bloque le nettoyage, au lieu de risquer une suppression extérieure. Le mode GitHub Actions est interdit.

**Limites :** aucun hôte privé n'est encore installé, l'exclusivité de démarrage n'est pas prouvée techniquement, les répertoires jamais marqués nécessitent une intervention séparée, et la récupération ne garantit ni effacement sécurisé des supports, ni purge après crash dans toutes les circonstances. Tests automatisés sur fichiers entièrement fictifs seulement ; aucune donnée réelle ni Drive contacté.

## Conditions de sécurité et limites

Le workflow générique utilise `contents: read`, ne propage pas de secrets, ne persiste pas les identifiants de checkout et ne charge aucun artefact de test. **Ne jamais transmettre d'information confidentielle en paramètre de workflow ou dans les journaux publics.**

Les tests synthétiques ne valident pas à eux seuls l'isolation de plusieurs dépôts consommateurs, la séparation des droits, le transport privé de données ni la recette de bout en bout sur des projets tiers. L'usage généralisé nécessite ces vérifications et une autorisation explicite. **FEU VERT : NON.**

## Contrat de préparation d'une sandbox privée (expérimental)

`channel/sandbox_contract.py` construit **uniquement un plan de commande** pour un futur hôte POSIX privé utilisant Podman rootless. Il refuse GitHub Actions, les processus hôtes privilégiés, un état Podman qui ne confirme pas rootless, les images non épinglées par empreinte SHA-256 et les stages privés non conformes (permissions, marqueur, liens symboliques, taille). Le plan demande un conteneur sans réseau, rootfs en lecture seule, capacités supprimées, limites CPU/mémoire/processus et montage d'un seul fichier de stage en lecture seule. Les tests sont fictifs et **ne lancent aucun conteneur**.

**Il ne s'agit ni d'un exécuteur opérationnel ni d'une attestation de sécurité.** La donnée `trusted_host_info` ne doit venir que d'un contrôle réalisé par le service privé sur l'hôte réel : un appelant malveillant pourrait la falsifier. Restent notamment à résoudre : installation et contrôle réel de Podman rootless, approvisionnement et audit de l'image vérificatrice, protection contre les changements de chemin entre inspection et montage, arrêt forcé et purge après crash, confinement des sorties/logs et gestion privée des résultats. Aucun accès aux consommateurs ni feu vert n'est autorisé par ce composant.

## Sonde rootless locale de l'hôte privé (expérimental)

`channel/host_preflight.py` récupère lui-même, depuis le **service privé local**, les informations du moteur Podman avant de construire un plan via `build_verified_local_podman_plan`. La sonde interdit GitHub Actions, refuse l'utilisateur root, force `--remote=false`, n'utilise ni shell ni paramètres consommateur et isole les variables d'environnement autorisées. Seule une réponse JSON de `podman info` indiquant précisément `host.security.rootless=true` est acceptée ; les erreurs et délais dépassés sont refusés sans exposer les détails d'hôte. La proposition de lancement utilise également `--remote=false`.

**Limites :** les tests mockent Podman ; aucun conteneur ni hôte privé réel n'a été testé ou déployé. Un compte hôte compromis pourrait fausser la sonde. Le montage reste vulnérable aux substitutions de fichiers entre inspection et lancement tant que l'hôte n'a pas scellé la source ; aucune garantie IAM/OAuth, image, confinement effectif, gestion des sorties ou nettoyage après crash. **FEU VERT : NON.**
