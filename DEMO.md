# Scénario de démo — 5 minutes

Suit les cinq étapes demandées par les organisateurs : la question, le plan de l'orchestrateur,
le SQL et l'appel de prévision, la décision avec sa fourchette, la trace Langfuse.

Une exécution complète prend environ une minute. On lance donc l'exécution en direct **au début**, on
commente une exécution déjà faite pendant qu'elle tourne, et on revient au direct à la fin.

## Avant de commencer

Trois fenêtres ouvertes, dans cet ordre :

1. **Terminal A** (dépôt `flair`), vide.
2. **Terminal B** (dépôt `flair`), vide.
3. **Navigateur**, deux onglets : la page Flair (`uv run streamlit run app.py`) et le projet Langfuse.

Vérifier que la capacité de la clinique B est normale :

```bash
uv run python -m flair.incident --clinic B --reset
```

## 0:00 — Le problème (30 s, sans écran)

« Un chat sur trois meurt dans le mois où on découvre son insuffisance rénale. Pourtant son poids
décroche près de deux ans avant. Les cliniques ont les signaux ; ce qui leur manque, c'est de savoir
combien de chats elles peuvent rappeler sans saturer leur agenda. »

## 0:30 — L'événement injecté, en direct (terminal B)

« Un vétérinaire est absent huit semaines. La clinique B passe de 18 à 12 créneaux de bilan par semaine. »

```bash
uv run python -m flair.incident --clinic B --slots 12
```

```bash
uv run python -m flair.run --clinic B "Le Dr Martin est absent 8 semaines. Combien de propriétaires de chats à risque rénal peut-on rappeler ?"
```

Laisser tourner. Passer au terminal A.

## 0:50 — Une exécution normale, relue depuis ClickHouse (terminal A)

```bash
uv run python -m flair.replay RUN_NORMAL
```

(`RUN_NORMAL` : l'identifiant noté à la fin de ce fichier.) Tout ce qui s'affiche est lu dans la
table `agent_outputs` : rien n'est recalculé.

À montrer, dans l'ordre où ça défile :

1. **Le plan de l'orchestrateur** (Mistral Large 4) : ses étapes, avec l'agent de chacune.
2. **Le SQL** écrit par l'agent de données, et le SQL qui a sorti l'historique.
3. **L'appel de prévision** : `mistralai/Timestral-28M`, la date, et pour les bilans seniors chat
   la médiane 114, entre 91 et 136.
4. **La critique** : « prudence », parce que la fourchette de cette série ne contenait que 67 % des
   semaines au backtest au lieu de 80 %. Le critique le dit de lui-même.
5. **La décision avec sa fourchette** : « rappeler 17 propriétaires pour rester sûr même si la
   demande atteint le q90, jusqu'à 75 si elle suit la médiane ».

## 2:00 — Le vétérinaire décide (navigateur, page Flair)

- La courbe de l'année, puis les trois lignes de la prévision.
- Les 17 chats à rappeler d'abord, avec leurs faits (« Poids −11 % en un an », « Créatinine
  23 mg/L jamais recontrôlée »).
- Cliquer **Valider** sans nom : refusé. Mettre un nom, valider : « 17 messages préparés au bac à
  sable, aucun envoi réel ».

Phrase à dire : « Rien ne part. Et une validation écrite par un agent est refusée par le code :
c'est testé. »

## 2:45 — La trace Langfuse (navigateur, onglet Langfuse)

Ouvrir la trace de `RUN_NORMAL` (son lien est à la fin de la relecture).

- L'arbre : `flair.run`, puis chaque agent, chaque appel à Mistral, chaque requête ClickHouse,
  l'appel Timestral.
- La durée et le coût : environ 0,02 $ par exécution.
- Les notes : verdict du critique, résultat du backtest, coût, et **la décision du vétérinaire**
  qu'on vient de prendre.

## 3:30 — Retour au direct (terminal B)

L'exécution lancée au début est finie. Lire la dernière partie :

- Le critique répond **« demander_humain »** : la demande médiane (114) dépasse les 96 créneaux.
- **Aucune campagne n'est proposée.** La décision est une question au vétérinaire.

Phrase à dire : « Quand c'est risqué, les agents s'arrêtent et demandent. Cet arrêt est écrit par
le code dès que le critique le prononce : le modèle ne peut pas passer outre. »

Remettre la capacité :

```bash
uv run python -m flair.incident --clinic B --reset
```

## 4:15 — Le backtest et ce qui a raté (terminal A)

```bash
cat results/backtest_reel.txt
```

- **Sur des séries réelles** de deux cliniques (8 séries, 768 semaines notées) : Timestral fait 31 %
  d'erreur en moins que « même semaine l'an dernier » et 7 % de moins que « moyenne des 8 dernières
  semaines ». Fourchette : 84,5 % pour 80 % attendus.
- Sur les 192 séries simulées de la démo : 24 % et 12 %, fourchette 79,8 % (`results/backtest.txt`).
- Protocole écrit et commité avant chaque exécution (`PREREG.md`).

À dire sans détour :

- **La démo tourne sur des données simulées** ; seul le backtest a été rejoué sur du réel.
- **Sur les chats seniors, Timestral ne bat pas la moyenne des 8 dernières semaines** (1,01 et 1,03).
  Son gain vient des séries plus grosses.
- **Le nombre « sûr » ne l'est pas assez sur du réel.** Vérifié sur 36 décisions de vrais bilans
  seniors : le total réel reste sous le q90 prévu dans 78 % des cas, 83 % après correction, au lieu
  de 90 % (`cat results/decision_reelle.txt`). On l'a mesuré, on ne l'a pas caché : avant un usage
  réel, la fourchette se règle sur l'historique de chaque clinique.
- **Le plus grand modèle n'y change rien** : Timestral-209M donne les mêmes chiffres que le 28M.
- **La prévision chat par chat ne marchait pas** : sur des courbes de poids à trous, Timestral ne
  battait pas une simple droite. C'est pour ça que Flair prévoit par clinique et cible par animal.
- **Quatre défauts trouvés en rejouant les exécutions**, tous corrigés et testés : une réponse
  finale qui inventait une campagne après un arrêt, une lecture ClickHouse en retard sur l'écriture,
  un orchestrateur qui décrivait ses appels au lieu de les faire, et un agent de prévision qui ne
  gardait que la dernière série demandée.

## Si quelque chose casse

- **L'exécution en direct ne finit pas** : relire l'exécution d'incident déjà enregistrée,
  `uv run python -m flair.replay RUN_INCIDENT`.
- **Pas de réseau** : `results/backtest.txt` et ce fichier suffisent pour raconter la démo.

## Identifiants à utiliser

| | Exécution | Proposition |
|---|---|---|
| `RUN_NORMAL` | `run-0b065bdb08` | `prop-975b2f0b` (17 sans risque, 75 à la médiane) |
| `RUN_INCIDENT` | `run-ec1ec25558` | `prop-259e9618` (question au vétérinaire) |

Projet Langfuse : https://cloud.langfuse.com/project/cmxabkrbd002xad0gxemkmm1n
