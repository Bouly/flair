# Démo Flair : 5 minutes, 5 écrans

Tout se fait dans la page, avec le dock en bas. Aucune commande pendant la démo.

## Avant

```bash
uv run python -m flair.server
```

Ouvrir `http://localhost:8600` et, dans un autre onglet, le projet Langfuse.
Dans **Demander** : espèce **Chat**, clinique **E**, compteur à **14**. Sinon, cliquer **Rétablir**.
Dans **Décider** : écrire son nom.

## Le déroulé

| Temps | Écran | Geste | Phrase |
|---|---|---|---|
| 0:00 | **Accueil** | Aucun | « Un chat sur trois meurt dans le mois du diagnostic. Son poids décrochait 21 mois avant. » |
| 0:30 | **Demander** | **Réduire les créneaux**, puis **Lancer les agents** | « La clinique perd des créneaux. On demande aux agents combien de chats rappeler. » |
| 0:45 | **Demander** | Regarder les étapes se cocher | « Mistral Large 4 planifie. Timestral prévoit 84 bilans. Le critique vérifie. » |
| 1:30 | **Demander** | La dernière étape passe au rouge | « La demande dépasse les créneaux. Les agents s'arrêtent et demandent. » |
| 1:45 | **Décider** | Ouvrir la campagne de la clinique E, **Valider la campagne** | « Sans incident : 37 chats à rappeler sans risque, 67 à la médiane. Rien ne part sans le vétérinaire. » |
| 2:30 | **Décider** | Ouvrir « Clinique E, chien » | « Même chaîne pour le chien senior, diabète et Cushing : 22 chiens sans risque, 47 à la médiane. » |
| 2:45 | **Agents** | Ouvrir l'exécution `prop-d35a7f64`, puis **Ouvrir la trace Langfuse** | « Le plan, le SQL, la prévision, le coût : tout est tracé. Trois centimes par exécution. » |
| 3:45 | **Preuves** | Lire les trois chiffres | « Sur de vraies cliniques : 31 % d'erreur en moins. Le nombre sûr tenait 78 % du temps. On a corrigé : 94 %, testé à l'aveugle. » |
| 4:30 | **Preuves** | Montrer « Ce qui reste » | « La démo tourne sur des cliniques simulées. Les mesures, elles, sont réelles. » |

À la fin : **Demander**, cliquer **Rétablir**.

## Les trois phrases à ne pas rater

1. **Prévoir, puis prescrire.** Timestral donne le nombre, les agents donnent la décision.
2. **Les agents s'arrêtent quand c'est risqué.** C'est dans le code, pas dans le modèle.
3. **On a trouvé un défaut sur le réel et on l'a corrigé.** 78 %, puis 94 %, test à l'aveugle.

## Si ça casse

- **L'exécution ne finit pas** : **Agents**, ouvrir l'exécution `prop-e2fcdf50`. C'est le même incident, déjà enregistré.
- **La page ne répond plus** : recharger. Tout est dans ClickHouse.

## Repères

| | Exécution | Proposition |
|---|---|---|
| Normale, clinique E | `run-432bfed714` | `prop-d35a7f64` |
| Incident, clinique E | `run-3b0ccf38cc` | `prop-e2fcdf50` |
| Chien, clinique E | lancée depuis la page | `prop-aed72b78` |

Langfuse : https://cloud.langfuse.com/project/cmxabkrbd002xad0gxemkmm1n
