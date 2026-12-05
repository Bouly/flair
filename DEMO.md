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
| 0:30 | **Chat** | Cliquer **Combien de chats rappeler ?** | « On pose la question. Mistral Large 4 planifie, Timestral prévoit, le critique vérifie. » |
| 1:30 | **Chat** | Lire la réponse | « 37 propriétaires à rappeler, ça tient 9 fois sur 10. » |
| 1:45 | **Chat** | Déplier **Timestral prévoit**, puis **Trace Langfuse** | « Chaque étape se déplie : la prévision, le SQL, le coût. Deux centimes par question. » |
| 2:30 | **Chat** | Cliquer **Et si la clinique perd des créneaux ?** | « La demande dépasse les créneaux. Les agents s'arrêtent et demandent. C'est dans le code. » |
| 3:15 | **Décider** | Ouvrir « Clinique E, chat », **Valider** | « Rien ne part sans le vétérinaire. » |
| 3:30 | **Décider** | Ouvrir « Clinique E, chien » | « Même chaîne pour le chien senior, diabète et Cushing : 22 propriétaires à rappeler. » |
| 3:45 | **Preuves** | Lire les trois chiffres | « Sur de vraies cliniques : 31 % d'erreur en moins. Le nombre sûr tenait 78 % du temps. On a corrigé : 94 %, testé à l'aveugle. » |
| 4:30 | **Preuves** | Montrer « Ce qui reste » | « La démo tourne sur des cliniques simulées. Les mesures, elles, sont réelles. » |

La perte de créneaux ne vaut que pour sa question : la page rétablit la capacité toute seule.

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
| Chat, normale, clinique E | `run-62136f4544` | `prop-7c841829` |
| Chat, incident, clinique E | `run-397ed0a4b5` | `prop-2474ce55` |
| Chien, clinique E | `run-25954d2a75` | `prop-46ead251` |

Langfuse : https://cloud.langfuse.com/project/cmxabkrbd002xad0gxemkmm1n
