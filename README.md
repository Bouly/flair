# Flair

Voir venir l'insuffisance rénale du chat : **Timestral prévoit** l'activité de la clinique, des
**agents Mistral proposent** qui rappeler et combien, **le vétérinaire décide**.

Projet de la piste libre du hackathon « Ahead of Time » (Mistral × ClickHouse, Paris, 5 décembre 2026).

- Scénario de démo : [DEMO.md](DEMO.md)
- Protocole du backtest, fixé avant de le lancer : [PREREG.md](PREREG.md)
- Projet Langfuse : https://cloud.langfuse.com/project/cmxabkrbd002xad0gxemkmm1n

## Le problème

Un chat sur trois meurt dans le mois qui suit le diagnostic d'insuffisance rénale chronique, alors
que son poids décroche environ 21 mois avant (études de Treats sur deux cliniques, 868 chats). Les
cliniques ont déjà les signaux qui désignent les chats à risque. Ce qui leur manque : savoir combien
de propriétaires rappeler sans saturer leurs créneaux de bilan.

## Ce que fait Flair

Pour une clinique et les 8 semaines à venir :

1. **Prévoir** la demande de bilans seniors, avec une fourchette (Timestral).
2. **Vérifier** cette prévision avant d'agir : fourchette, backtest de la série, fraîcheur des
   données, capacité.
3. **Proposer** une campagne de rappel des chats les plus à risque, avec ses deux nombres :
   celui qui reste sûr si la demande atteint le q90, et celui qui parie sur la médiane.
4. **Attendre** le vétérinaire. Rien n'est envoyé ; une proposition validée va au bac à sable.

Exemple réel (clinique B) : Timestral prévoit 114 bilans seniors chat (entre 91 et 136) pour 144
créneaux. Proposition : **rappeler 17 propriétaires sans risque de saturer, jusqu'à 75 si la demande
suit la médiane**.

Avec un vétérinaire absent (96 créneaux), la demande médiane dépasse la capacité : **les agents
s'arrêtent, ne proposent aucune campagne et posent la question au vétérinaire**.

## Les agents

```
Mistral Large 4 — orchestrateur : écrit son plan, confie chaque étape, rend la décision
   │
   ├─ agent_donnees     écrit une requête SQL ; lecture seule, garde-fou, exécutée en readonly
   ├─ agent_prevision   lit l'historique en SQL, appelle Timestral, enregistre chaque prévision
   ├─ agent_critique    contrôles chiffrés + avis ; peut durcir le verdict, jamais l'adoucir
   └─ agent_redacteur   prépare la campagne et le message ; la proposition attend un humain
                                    │
ClickHouse : données, prévisions, sorties d'agents, journal des décisions      Langfuse : tout
```

Les nombres viennent de Timestral et de `flair/plan.py`. Le modèle de langage choisit, explique et
rédige. Trois garde-fous le tiennent :

- une recommandation qui ne reprend pas les nombres du plan est remplacée par la phrase type ;
- dès que le critique répond « demander_humain », l'arrêt est enregistré par le code et le modèle
  n'est plus consulté ;
- une validation doit venir d'un humain nommé : une « validation » écrite par un agent est refusée.

## Les règles du hackathon

| Règle | Dans Flair |
|---|---|
| Timestral fait la prévision | `flair/forecast.py`, `mistralai/Timestral-28M` sur CPU. Les autres méthodes ne servent que de références à battre |
| Tout atterrit dans ClickHouse | `clinic_weekly`, `forecasts` (date et modèle), `agent_outputs`, `proposal_events`, `backtests` |
| Tout apparaît dans Langfuse | une trace par exécution : agents, appels Mistral, requêtes ClickHouse, appel Timestral, notes, coût |
| Un backtest sur une fenêtre jamais vue | `flair/backtest.py`, protocole dans `PREREG.md`, résultat ci-dessous |
| Rien ne touche le monde réel sans humain | `flair/approval.py` et la page `app.py` ; les messages vont au bac à sable |
| Dire ce qui est nouveau | tout le code de ce dépôt a été écrit pendant l'événement |

Timestral est appelé depuis Python, sur des séries lues en SQL dans ClickHouse. Il ne tourne pas
à l'intérieur du SQL.

## Résultats

**Backtest** — 192 séries hebdomadaires, 12 origines, 18 432 semaines notées, horizon 8 semaines,
sur les 52 dernières semaines :

| | Erreur relative | Séries où Timestral est meilleur |
|---|---|---|
| Face à « même semaine l'an dernier » | 0,758 | 100 % |
| Face à « moyenne des 8 dernières semaines » | 0,876 | 93 % |

La fourchette q10-q90 contient 79,8 % des semaines (attendu : 80 %). Détail par famille de séries
dans `results/backtest.txt`.

**Fourchette d'un total de 8 semaines** — additionner les q90 de chaque semaine donnait une
fourchette trop large (99 % des totaux réels). Un paramètre réglé sur la première moitié du backtest
donne 78,7 % sur la seconde (`results/calibration.json`). Réglage fait après avoir vu le backtest ;
c'est écrit dans `PREREG.md`.

**Coût et durée** — environ 0,03 $ et 1 à 1 min 30 par exécution.

## Ce qui n'a pas marché, et les limites

- **Toutes les données sont simulées** (`flair/clinics.py`, `flair/cats.py`). Le backtest prouve que
  la chaîne mesure correctement, pas la justesse sur de vraies cliniques. Des séries simulées avec
  une saison régulière sont plus faciles que la réalité.
- **La prévision chat par chat a été essayée en premier et abandonnée.** Sur des courbes de poids à
  trous (16 pesées en 6 ans), Timestral faisait 13,9 % d'erreur sur les chats malades contre 8,5 %
  pour une droite de tendance (`uv run python -m flair.smoke`). D'où le choix de prévoir par
  clinique et de cibler par animal avec les signaux déjà mesurés par Treats.
- **Le taux de réponse aux rappels (40 %) est une hypothèse**, à remplacer par celui de la clinique.
- **La liste des chats à risque est simulée** de façon trop favorable : elle ne dit rien de la
  justesse réelle du ciblage.
- **Petites séries** : les diagnostics rénaux par clinique (2 à 5 par semaine) sont dominés par le
  hasard ; le critique le signale.
- **Défauts trouvés en rejouant l'incident, corrigés et testés** : une réponse finale qui inventait
  une campagne après un arrêt ; une lecture ClickHouse faite avant que l'écriture soit répliquée ;
  un orchestrateur qui décrivait ses appels en texte au lieu de les faire.

## Lancer

```bash
uv sync
uv run pytest -q
```

Avec un fichier `.env` rempli (modèle : `.env.example`) :

```bash
uv run python -m flair.load          # tables et données simulées dans ClickHouse
uv run python -m flair.backtest      # backtest, écrit dans results/ et dans ClickHouse
uv run python -m flair.run --clinic B
uv run python -m flair.replay        # relit la dernière exécution depuis ClickHouse
uv run streamlit run app.py          # la page du vétérinaire
```

Aucune donnée ni aucune clé n'est commitée.

## Pour l'équipe : accéder aux données

Les données sont dans ClickHouse Cloud, base `flair`. Demande à Ahmed le fichier d'accès de
l'équipe (compte `flair_team`), enregistre-le sous le nom `.env` à la racine du dépôt, puis :

```bash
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
| `flair.proposal_events` | journal des propositions : proposée, question, validée, écartée, bac à sable |

Le compte `flair_team` lit et écrit dans la base `flair`, et rien d'autre. Ajouter `FINAL` après
`clinic_weekly`, `clinic_capacity` et `cats_at_risk` dans les requêtes.

## Ce qui a été écrit pendant le hackathon

Tout le code de ce dépôt. Les chiffres sur l'insuffisance rénale et les signaux de risque viennent
d'études faites par Treats avant l'événement, sur ses propres données ; aucune de ces données n'est
dans ce dépôt ni dans ClickHouse.
