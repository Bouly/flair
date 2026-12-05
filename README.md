# Flair

Voir venir l'insuffisance rénale du chat avant le diagnostic : Timestral prévoit la courbe,
un agent Mistral propose l'action, le vétérinaire décide.

Projet du hackathon « Ahead of Time » (Mistral × ClickHouse, Paris, 5 décembre 2026).

Le plan est dans [PLAN.md](PLAN.md).

## Lancer

```bash
uv sync
uv run pytest -q
uv run python -m flair.smoke   # premier essai de Timestral, sur des chats simulés
```

Les clés vont dans `.env` (modèle : `.env.example`). Aucune donnée n'est commitée.

## Pour l'équipe : accéder aux données

Les données sont dans ClickHouse Cloud, base `flair`. Demande à Ahmed le fichier d'accès de
l'équipe (compte `flair_team`), enregistre-le sous le nom `.env` à la racine du dépôt, puis :

```bash
uv sync
uv run python -c "from flair import store; print(store.connect().query('SELECT count() FROM flair.clinic_weekly').result_rows)"
```

Le port est 443 : le wifi du hackathon bloque le port 8443 habituel de ClickHouse.

| Table | Contenu |
|---|---|
| `flair.clinic_weekly` | 192 séries hebdomadaires (8 cliniques × 24 séries), de janvier 2021 à novembre 2026 |
| `flair.clinic_capacity` | créneaux de bilan senior par semaine et par clinique |
| `flair.cats_at_risk` | 381 chats signalés, classés par score, avec leurs faits |
| `flair.backtests` | chaque semaine notée du backtest : valeur réelle, q10, médiane, q90, références |
| `flair.forecasts` | chaque prévision faite par un agent, avec sa date et le modèle |
| `flair.agent_outputs` | chaque sortie d'agent, avec l'identifiant de sa trace Langfuse |
| `flair.proposal_events` | journal des propositions : proposée, validée, écartée, bac à sable |

**Toutes ces données sont simulées** (`flair/clinics.py`, `flair/cats.py`). Le compte `flair_team`
lit et écrit dans la base `flair`, et rien d'autre. Ajouter `FINAL` après `clinic_weekly`,
`clinic_capacity` et `cats_at_risk` dans les requêtes.

## Ce qui a été écrit pendant le hackathon

Tout le code de ce dépôt. Les chiffres cités dans le plan viennent d'études faites par Treats
avant l'événement.
