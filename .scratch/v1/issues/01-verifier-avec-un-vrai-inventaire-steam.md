Status: ready-for-human

# Vérifier l'import avec un vrai inventaire Steam

La fixture `backend/tests/fixtures/steam_inventory_730.json` a été construite à la main d'après le format connu de `/inventory/{steamid}/730/2` : aucun vrai Steam ID n'était disponible.

- Renseigner un vrai Steam ID dans le profil et vérifier l'import (nombre d'objets, noms, icônes).
- Remplacer la fixture par un extrait réel, anonymisé (aucun Steam ID ni asset ID réel dans le dépôt public).
- Vérifier que `count=1000` et la pagination `start_assetid` sont acceptés, et noter la limite de requêtes observée.
- Vérifier si les phases de Doppler sont reconnaissables dans la réponse (sinon elles restent regroupées).
