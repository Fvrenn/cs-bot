Status: ready-for-agent

# Test navigateur de bout en bout et relecture visuelle

Le brief demande un test de bout en bout : connexion, inventaire, page skin. Aujourd'hui, le parcours est couvert par les tests d'intégration de l'API, mais aucun test ne pilote un navigateur, et l'interface n'a pas été relue visuellement (l'extension Chrome n'était pas connectée).

- Ajouter un test Playwright : inscription, saisie du Steam ID (Steam simulé), inventaire, page skin avec courbes.
- Le lancer en CI avec `docker compose`.
- Relire l'interface en clair et en sombre, sur ordinateur et sur mobile.
