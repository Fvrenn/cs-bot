# CS2 Skin Tracker

Projet parti de zéro le 2026-12-23. `docs/BRIEF.md` décrit un ancien projet : les références sont `.scratch/v1/spec.md`, `.scratch/v2/spec.md` et `.scratch/v3/spec.md`, avec `GLOSSARY.md` et `docs/adr/`. Commandes : voir `README.md`. Déploiement : `docs/DEPLOY.md`.

## Conventions

- Prix en centimes d'euro entiers, dates en UTC (`TIMESTAMPTZ`), aucun `any` en TypeScript.
- Une courbe ou un calcul n'utilise qu'une seule source et un seul type de prix.
- Vocabulaire du domaine en français, comme dans `GLOSSARY.md` (skin, exemplaire, relevé, cours…).
- Après un changement de l'API : régénérer `frontend/openapi.json` puis `npm run gen:api`.
- Frontend en Next.js 16 : lire `frontend/AGENTS.md` et la doc locale de Next avant de coder.
- Les tests backend vident la base `cs_bot_test` : jamais une autre.
- Jamais d'achat ni de vente automatique : l'utilisateur vend à la main sur CSFloat.
- L'URL d'un webhook Discord est un secret : jamais renvoyée par l'API ni écrite dans les logs.

## Agent skills

### Issue tracker

Tickets en fichiers markdown locaux sous `.scratch/<feature>/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Les cinq labels par défaut (needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix), notés sur une ligne `Status:`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context : un `GLOSSARY.md` et `docs/adr/` à la racine. See `docs/agents/domain.md`.
