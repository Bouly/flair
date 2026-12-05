# Démo Flair : 5 minutes, 4 écrans

Tout se fait dans la page, avec le dock en bas. Aucune commande pendant la démo.

## Avant

```bash
uv run python -m flair.server
```

Ouvrir `http://localhost:8600` et, dans un autre onglet, le projet Langfuse.

## Le déroulé

| Temps | Écran | Geste | Phrase |
|---|---|---|---|
| 0:00 | **Accueil** | Aucun | « Un chat sur trois meurt dans le mois du diagnostic. Son poids décrochait 21 mois avant. » |
| 0:30 | **Chat** | Cliquer **Insuffisance rénale du chat** | « On pose la question. Mistral Large 4 planifie, Timestral prévoit, le critique vérifie. » |
| 1:30 | **Chat** | Lire la réponse | « 44 chats à risque détectés, 37 à rappeler en priorité. Voici lesquels, et pourquoi. » |
| 1:45 | **Chat** | Déplier **Timestral prévoit**, puis **Trace Langfuse** | « Chaque étape se déplie : la prévision, le SQL, le coût. Deux centimes par question. » |
| 2:30 | **Chat** | **Historique**, ouvrir la conversation marquée **Arrêt** | « La demande dépasse les créneaux. Les agents s'arrêtent et demandent. C'est dans le code. » |
| 3:15 | **Décider** | Ouvrir « Paris, chat », **Valider** | « Rien ne part sans le vétérinaire. » |
| 3:30 | **Décider** | Ouvrir « Paris, chien, diabète » | « Même chaîne pour le chien : diabète et Cushing ont chacun leur liste. » |
| 3:45 | **Preuves** | Lire les trois chiffres | « Sur de vraies cliniques : 31 % d'erreur en moins. Le nombre sûr tenait 78 % du temps. On a corrigé : 94 %, testé à l'aveugle. » |
| 4:30 | **Preuves** | Montrer « Ce qui reste » | « La démo tourne sur des cliniques simulées. Les mesures, elles, sont réelles. » |

## Les trois phrases à ne pas rater

1. **Prévoir, puis prescrire.** Timestral donne le nombre, les agents donnent la décision.
2. **Les agents s'arrêtent quand c'est risqué.** C'est dans le code, pas dans le modèle.
3. **On a trouvé un défaut sur le réel et on l'a corrigé.** 78 %, puis 94 %, test à l'aveugle.

## Si ça casse

- **L'exécution ne finit pas** : **Chat**, bouton **Historique**, ouvrir une conversation marquée **Campagne** ou **Arrêt**. Tout y est déjà enregistré.
- **La page ne répond plus** : recharger. Tout est dans ClickHouse.

## Repères

| | Exécution | Proposition |
|---|---|---|
| Insuffisance rénale du chat, Paris | `run-e6fc9ac3f0` | `prop-6334909a` |
| Diabète du chien, Paris | `run-1b698914e9` | `prop-d84f7b4b` |
| Cushing du chien, Paris | `run-aa9d950b30` | `prop-1090ab7c` |
| Arrêt des agents (chat, Paris) | `run-0160a9b81e` | `prop-58f6d8d6` |

Langfuse : https://cloud.langfuse.com/project/cmxabkrbd002xad0gxemkmm1n
