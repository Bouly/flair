# Scénario de démo — 5 minutes

Suit les cinq étapes demandées par les organisateurs : la question, le plan de l'orchestrateur,
le SQL et l'appel de prévision, la décision avec sa fourchette, la trace Langfuse.

Une exécution complète prend environ une minute. On lance donc l'exécution en direct **au début**,
on commente une exécution déjà faite pendant qu'elle tourne, et on revient au direct à la fin.

## Avant de commencer

Trois fenêtres ouvertes, dans cet ordre :

1. **Terminal A** (dépôt `flair`), vide.
2. **Terminal B** (dépôt `flair`), vide.
3. **Navigateur**, deux onglets : la page Flair (`uv run streamlit run app.py`) et le projet Langfuse.

Vérifier que la capacité de la clinique E est normale :

```bash
uv run python -m flair.incident --clinic E --reset
```

## 0:00 — Le problème (30 s, sans écran)

« Un chat sur trois meurt dans le mois où on découvre son insuffisance rénale. Pourtant son poids
décroche près de deux ans avant. Les cliniques ont les signaux ; ce qui leur manque, c'est de savoir
combien de chats elles peuvent rappeler sans saturer leur agenda. »

## 0:30 — L'événement injecté, en direct (terminal B)

« Un vétérinaire est absent huit semaines. La clinique E passe de 14 à 9 créneaux de bilan par semaine. »

```bash
uv run python -m flair.incident --clinic E --slots 9
```

```bash
uv run python -m flair.run --clinic E "Le Dr Martin est absent 8 semaines. Combien de propriétaires de chats à risque rénal peut-on rappeler ?"
```

Laisser tourner. Passer au terminal A.

## 0:50 — Une exécution normale, relue depuis ClickHouse (terminal A)

```bash
uv run python -m flair.replay run-432bfed714
```

Tout ce qui s'affiche est lu dans la table `agent_outputs` : rien n'est recalculé.

À montrer, dans l'ordre où ça défile :

1. **Le plan de l'orchestrateur** (Mistral Large 4) : ses étapes, avec l'agent de chacune.
2. **Le SQL** écrit par l'agent de données, et le SQL qui a sorti l'historique.
3. **L'appel de prévision** : `mistralai/Timestral-28M`, la date, et pour les bilans seniors chat
   84 prévus, entre 60 et 97. Ce total est **recalé** : Timestral est rejoué sur ses 19 fenêtres
   passées, et corrigé de ses propres erreurs sur cette série.
4. **La critique** : « prudence », parce que la fourchette de cette série ne contenait que 77 % des
   semaines au backtest au lieu de 80 %. Le critique le dit de lui-même.
5. **La décision avec sa fourchette** : « rappeler 37 propriétaires pour rester sûr même si la
   demande atteint le q90, jusqu'à 67 si elle suit la médiane ».

## 2:00 — Le vétérinaire décide (navigateur, page Flair)

- La courbe de l'année, puis les trois lignes de la prévision.
- Les 37 chats à rappeler d'abord, avec leurs faits (« Poids −11 % en un an », « Créatinine jamais
  recontrôlée »).
- Cliquer **Valider** sans nom : refusé. Mettre un nom, valider : « 37 messages préparés au bac à
  sable, aucun envoi réel ».

Phrase à dire : « Rien ne part. Et une validation écrite par un agent est refusée par le code :
c'est testé. »

## 2:45 — La trace Langfuse (navigateur, onglet Langfuse)

Ouvrir la trace de l'exécution normale (son lien est à la fin de la relecture).

- L'arbre : `flair.run`, puis chaque agent, chaque appel à Mistral, chaque requête ClickHouse,
  l'appel Timestral et son recalage.
- La durée et le coût : environ 0,03 $ par exécution.
- Les notes : verdict du critique, résultat du backtest, coût, et **la décision du vétérinaire**
  qu'on vient de prendre.

## 3:30 — Retour au direct (terminal B)

L'exécution lancée au début est finie. Lire la dernière partie :

- Le critique répond **« demander_humain »** : la demande médiane (84) dépasse les 72 créneaux.
- **Aucune campagne n'est proposée.** La décision est une question au vétérinaire.

Phrase à dire : « Quand c'est risqué, les agents s'arrêtent et demandent. Cet arrêt est écrit par
le code dès que le critique le prononce : le modèle ne peut pas passer outre. »

Remettre la capacité :

```bash
uv run python -m flair.incident --clinic E --reset
```

## 4:15 — Ce qu'on a mesuré, y compris ce qui a raté (terminal A)

```bash
cat results/decision_calibree_reel_aveugle.txt
```

L'histoire à raconter, dans l'ordre :

1. **Sur des séries réelles** de deux cliniques, Timestral fait 31 % d'erreur en moins que « même
   semaine l'an dernier » (`results/backtest_reel.txt`).
2. **Mais la décision ratait.** Sur 36 décisions de vrais bilans seniors, le nombre « sûr » ne
   tenait que dans 78 % des cas au lieu de 90 %, et la médiane était trop basse.
3. **Un plus grand modèle n'y changeait rien** : Timestral-209M donnait les mêmes chiffres.
4. **La correction** : recaler Timestral sur ses propres erreurs passées, série par série.
5. **Vérifiée à l'aveugle** sur 84 décisions de séries réelles jamais regardées, avec la règle écrite
   avant : le nombre « sûr » tient dans 94 % des cas, la médiane tombe juste à 50 %.

À dire sans détour :

- **La démo tourne sur des données simulées** ; les vérifications, elles, sont sur du réel.
- **Le recalage a un prix** : la fourchette s'élargit, donc le nombre « sûr » baisse. Pour la
  clinique B, il tombe à zéro : on ne peut rappeler personne sans risque.
- **La prévision chat par chat ne marchait pas** : sur des courbes de poids à trous, Timestral ne
  battait pas une simple droite. D'où le choix de prévoir par clinique et de cibler par animal.
- **Quatre défauts trouvés en rejouant les exécutions**, tous corrigés et testés.

## Si quelque chose casse

- **L'exécution en direct ne finit pas** : relire l'exécution d'incident déjà enregistrée,
  `uv run python -m flair.replay run-3b0ccf38cc`.
- **Pas de réseau** : les fichiers de `results/` et ce document suffisent pour raconter la démo.

## Identifiants à utiliser

| | Exécution | Proposition |
|---|---|---|
| Normale, clinique E | `run-432bfed714` | `prop-d35a7f64` (37 sans risque, 67 à la médiane) |
| Incident, clinique E | `run-3b0ccf38cc` | `prop-e2fcdf50` (question au vétérinaire) |

Projet Langfuse : https://cloud.langfuse.com/project/cmxabkrbd002xad0gxemkmm1n
