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

## Ce qui a été écrit pendant le hackathon

Tout le code de ce dépôt. Les chiffres cités dans le plan viennent d'études faites par Treats
avant l'événement.
