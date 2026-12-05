# Flair

Voir venir trois maladies avant les signes : **l'insuffisance rénale du chat**, **le diabète du
chien** et **la maladie de Cushing du chien**. **Timestral prévoit** l'activité de la clinique, des
**agents Mistral désignent** les animaux à rappeler, **le vétérinaire décide**.

Projet de la piste libre du hackathon « Ahead of Time » (Mistral × ClickHouse, Paris, 5 décembre 2026).

- Scénario de démo, tout dans le navigateur : [DEMO.md](DEMO.md)
- Protocole du backtest, fixé avant de le lancer : [PREREG.md](PREREG.md)
- Projet Langfuse : https://cloud.langfuse.com/project/cmxabkrbd002xad0gxemkmm1n
- Vidéo 1 : https://youtu.be/2bZ8MfgBD34
- Vidéo 2 : https://youtu.be/XT-ODxZE__0

## Le problème

Ces trois maladies se voient venir dans le dossier de l'animal, bien avant le diagnostic, mais
personne ne le relit à temps.

| Maladie | Animal | Ce qui l'annonce (études de Treats) |
|---|---|---|
| Insuffisance rénale chronique | Chat senior | Le poids décroche environ 21 mois avant le diagnostic ; une valeur rénale anormale jamais recontrôlée. Un chat sur trois meurt dans le mois qui suit le diagnostic (deux cliniques, 868 chats) |
| Diabète | Chien senior | Une soif excessive, notée 7 fois plus souvent avant un diabète ; une glycémie anormale jamais recontrôlée |
| Maladie de Cushing | Chien senior | Un appétit augmenté, noté 11 fois plus souvent avant un Cushing ; une soif excessive |

Les cliniques ont déjà ces signaux. Ce qui leur manque : savoir quels animaux rappeler, et combien
sur les semaines à venir.

## Ce que fait Flair

On pose la question dans un chat (« Combien de propriétaires de chats à risque d'insuffisance rénale
faut-il rappeler ? »). Pour une clinique et les 8 semaines à venir, les agents :

1. **Prévoient** la demande de bilans seniors, avec une fourchette (Timestral).
2. **Vérifient** cette prévision avant d'agir : fourchette, backtest de la série, fraîcheur des
   données, capacité de la clinique.
3. **Désignent** les animaux à risque de la maladie demandée et proposent combien en rappeler en
   priorité, en commençant par les plus à risque.
4. **Attendent** le vétérinaire. Rien n'est envoyé ; une proposition validée va au bac à sable.

La réponse donne trois nombres et une liste. Exemple, clinique de démo (simulée), insuffisance
rénale du chat : **44 chats à risque détectés, 37 à rappeler en priorité**, 84 bilans prévus par
Timestral (entre 60 et 97). Pour chaque animal de la liste : son niveau de risque, sa courbe de poids
sur trois ans et les faits qui le désignent (« poids -30 % en un an, créatinine 24 mg/L il y a 3
mois, jamais recontrôlée »).

**Trois maladies, la même chaîne.** La maladie se lit dans la question. Chez le chien, diabète et
Cushing ont chacun leur liste : glycémie non recontrôlée ou soif excessive pour le diabète, appétit
augmenté ou soif excessive pour Cushing. La soif excessive précède les deux, donc un chien peut
figurer dans les deux listes. Les deux partagent la même prévision de bilans seniors chien (45
prévus, entre 34 et 54), donc le même nombre à rappeler en priorité (22) ; ce qui change, ce sont
les chiens désignés.

**Le nombre à rappeler vient de la prévision.** Il est calculé pour que la clinique puisse recevoir
les animaux rappelés même si la demande est haute. Si la demande prévue dépasse déjà la capacité,
**les agents s'arrêtent, ne proposent aucune campagne et posent la question au vétérinaire**.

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

- une recommandation qui ne reprend pas le nombre du plan est remplacée par la phrase type ;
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
| Rien ne touche le monde réel sans humain | `flair/approval.py` et la vue Décider du front ; les messages vont au bac à sable |
| Dire ce qui est nouveau | tout le code de ce dépôt a été écrit pendant l'événement |

Timestral est appelé depuis Python, sur des séries lues en SQL dans ClickHouse. Il ne tourne pas
à l'intérieur du SQL.

## Résultats

**Backtest** — même protocole sur deux jeux de séries : 12 origines, horizon 8 semaines, sur les 52
dernières semaines. Sous 1, Timestral fait moins d'erreur que la référence.

| | Séries simulées | Séries réelles |
|---|---|---|
| Séries, semaines notées | 192 séries, 18 432 semaines | 8 séries, 768 semaines |
| Face à « même semaine l'an dernier » | 0,758 (meilleur sur 100 % des séries) | 0,689 (meilleur sur 100 %) |
| Face à « moyenne des 8 dernières semaines » | 0,876 (meilleur sur 93 %) | 0,926 (meilleur sur 75 %) |
| Fourchette q10-q90 (attendu : 80 %) | 79,8 % | 84,5 % |

Les séries réelles sont des nombres de consultations par semaine de deux cliniques Treats, notées
R1 et R2, de 2019 à septembre 2026 : chats, chiens, chats de 10 ans et plus, chiens de 8 ans et plus.

**Là où Timestral n'apporte rien** : sur les consultations de chats seniors, la série la plus proche
du sujet de Flair, il fait un peu moins bien que la simple moyenne des 8 dernières semaines (1,01
chez R1, 1,03 chez R2). Son gain vient des séries plus grosses et de la comparaison à l'an dernier.

Détail dans `results/backtest.txt` et `results/backtest_reel.txt`.

**La décision vérifiée sur de vrais bilans seniors : la borne « sûre » est trop optimiste.**
Sur 36 décisions (bilans sanguins hebdomadaires des chats et chiens seniors de R1 et R2), le total
réel devait rester sous le q90 prévu 9 fois sur 10.

| | Total réel sous le q90 prévu (attendu 90 %) | Verdict fixé d'avance |
|---|---|---|
| Avec la fourchette réglée sur les séries simulées | 78 % | trop optimiste |
| Après correction, réglée sur les consultations réelles | 83 % | à la limite |

Le total réel n'est sous la médiane prévue que dans 39 % des cas (attendu 50 %) : sur ces séries qui
montent, Timestral prévoit trop bas. Sur les bilans eux-mêmes, il ne bat pas nettement la moyenne des
8 dernières semaines (0,950 ; verdict « pas de différence »). La capacité des cliniques est une
hypothèse (90e centile des 52 semaines précédentes), Treats n'enregistrant pas de créneaux.

Détail dans `results/decision_reelle_premier_essai.txt`, `results/decision_reelle.txt` et
`results/backtest_reel_bilans.txt`. Les deux essais et leur ordre sont décrits dans `PREREG.md`.

**La correction : recaler Timestral sur ses propres erreurs passées** (`flair/calibrated.py`). Au
moment de décider, Timestral est rejoué sur les 19 fenêtres de 8 semaines déjà écoulées de la série ;
le biais et la fourchette du total sont tirés de ce qu'il a lui-même raté. Tous les nombres restent
ceux de Timestral. Méthode, constantes et règle d'adoption écrites avant de coder.

| | Timestral brut | Recalé | Attendu |
|---|---|---|---|
| **Test à l'aveugle**, 84 décisions sur 7 séries réelles jamais regardées : sous le q90 | 89 % | **94 %** | 90 % |
| Test à l'aveugle : sous la médiane | 50 % | **50 %** | 50 % |
| Les 36 décisions de bilans seniors qui avaient raté : sous le q90 | 83 % | 94 % | 90 % |
| Les mêmes : sous la médiane | 39 % | 67 % | 50 % |

La règle d'adoption est remplie : le recalage est branché dans les agents. Il a un prix : la
fourchette s'élargit, donc le nombre « sûr » baisse (zéro pour la clinique B simulée). Détail dans
`results/decision_calibree_*.txt`.

**Un plus grand modèle ne change rien.** Timestral-209M, testé sur les mêmes séries réelles avec la
règle d'adoption fixée avant, donne les mêmes résultats que le 28M à la troisième décimale près
(0,689 et 0,926 sur les consultations ; 83 % sur les décisions). Flair garde le 28M, sept fois plus
léger. Le défaut ne vient pas de la taille du modèle (`results/*_209M.txt`).

**Fourchette d'un total de 8 semaines** — additionner les q90 de chaque semaine donnait une
fourchette trop large (99 % des totaux réels). Un paramètre réglé sur la première moitié du backtest
donne 78,7 % sur la seconde (`results/calibration.json`). Réglage fait après avoir vu le backtest ;
c'est écrit dans `PREREG.md`.

**Coût et durée** — de 0,02 à 0,04 $ et environ une minute par question.

## Ce qui n'a pas marché, et les limites

- **La démo tourne sur des données simulées** (`flair/clinics.py`, `flair/cats.py`) : les cliniques A
  à H (affichées sous des noms de villes dans le front), leur capacité, leurs chats et leurs chiens à
  risque, leurs pesées. Les prénoms des animaux sont donnés par la page. Seul le backtest a été rejoué sur du réel, et sur 8
  séries seulement : c'est peu.
- **Sans recalage, le nombre « sûr » ne l'était pas assez sur de vrais bilans** (78 à 83 % au lieu
  de 90 %). Avec le recalage il tient à 94 %, mais le test à l'aveugle porte sur 84 décisions de deux
  cliniques et d'une seule année : c'est encore peu. Sur les bilans seniors, le recalage sur-corrige
  un peu la médiane (67 % au lieu de 50 %).
- **Le recalage ne rend pas la prévision centrale plus précise** : l'erreur de la médiane augmente
  légèrement (13,2 % à 14,0 %). Il rend la fourchette juste.
- **La capacité réelle n'existe pas dans les données** : celle de la vérification est une hypothèse.
- **Une coupure faite à la main** : les séries réelles s'arrêtent au 14/09/2026, avant un changement
  de logiciel qui double le comptage de R1. Décidé en regardant les séries brutes, avant le backtest.
- **La prévision chat par chat a été essayée en premier et abandonnée.** Sur des courbes de poids à
  trous (16 pesées en 6 ans), Timestral faisait 13,9 % d'erreur sur les chats malades contre 8,5 %
  pour une droite de tendance (`uv run python -m flair.smoke`). D'où le choix de prévoir par
  clinique et de cibler par animal avec les signaux déjà mesurés par Treats.
- **Le taux de réponse aux rappels (40 %) est une hypothèse**, à remplacer par celui de la clinique.
- **Les listes d'animaux à risque sont simulées** de façon trop favorable : elles ne disent rien de
  la justesse réelle du ciblage. Pour le chien, seuls les signaux viennent d'études réelles ; le
  poids qui baisse (diabète) ou monte (Cushing) est une hypothèse de simulation.
- **Diabète et Cushing partagent une seule série de prévision** (les bilans seniors chien) : Flair
  ne prévoit pas chaque maladie séparément.
- **Petites séries** : les diagnostics rénaux par clinique (2 à 5 par semaine) sont dominés par le
  hasard ; le critique le signale.
- **Défauts trouvés en rejouant les exécutions, corrigés et testés** : une réponse finale qui
  inventait une campagne après un arrêt ; une lecture ClickHouse faite avant que l'écriture soit
  répliquée ; un orchestrateur qui décrivait ses appels en texte au lieu de les faire ; un agent de
  prévision qui ne gardait que la dernière série demandée, ce qui faisait échouer puis recommencer
  le critique.

## Lancer

```bash
uv sync
uv run pytest -q
```

Avec un fichier `.env` rempli (modèle : `.env.example`) :

```bash
uv run python -m flair.load          # tables et données simulées dans ClickHouse
uv run python -m flair.backtest      # backtest, écrit dans results/ et dans ClickHouse
uv run python -m flair.backtest --source reel   # le même, sur les séries réelles
uv run python -m flair.decision_check           # la décision vérifiée sur de vrais bilans
uv run python -m flair.decision_calibree reel_aveugle   # la même, avec le recalage, à l'aveugle
uv run python -m flair.run --clinic E
uv run python -m flair.run --clinic E --species chien
uv run python -m flair.run --clinic B
uv run python -m flair.replay        # relit la dernière exécution depuis ClickHouse
uv run python -m flair.server        # le front, sur http://localhost:8600 : toute la démo, sans autre commande
```

Le front (`web/index.html`, servi par `flair/server.py`) suit la direction artistique de Treats, avec
le dock du kit en menu. Quatre vues : accueil, chat (on pose la question, les agents répondent, leurs
étapes se déplient, l'historique relit chaque exécution depuis ClickHouse), décider (valider ou
écarter), preuves (backtests et vérifications). La police Satoshi n'est pas commitée : sans elle, la page prend la police du système.
Une version Streamlit plus simple reste disponible (`uv run streamlit run app.py`).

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
| `flair.clinic_weekly` | 192 séries simulées (cliniques A à H, `source = 'simulation'`) et 19 séries réelles (R1 et R2, `source = 'reel'`, `'reel_bilans'` et `'reel_aveugle'`) |
| `flair.clinic_capacity` | créneaux de bilan senior par semaine et par clinique |
| `flair.cats_at_risk` | 381 chats et 320 chiens signalés (`species`), classés par score, avec leurs signaux, leurs faits et leurs pesées |
| `flair.backtests` | chaque semaine notée du backtest : valeur réelle, q10, médiane, q90, références |
| `flair.forecasts` | chaque prévision faite par un agent, avec sa date et le modèle |
| `flair.agent_outputs` | chaque sortie d'agent, avec l'identifiant de sa trace Langfuse |
| `flair.proposal_events` | journal des propositions : proposée, question, validée, écartée, bac à sable |

Le compte `flair_team` lit et écrit dans la base `flair`, et rien d'autre. Ajouter `FINAL` après
`clinic_weekly`, `clinic_capacity` et `cats_at_risk` dans les requêtes.

## Ce qui a été écrit pendant le hackathon

Tout le code de ce dépôt. Les chiffres sur l'insuffisance rénale, le diabète et Cushing, et les
signaux de risque, viennent
d'études faites par Treats avant l'événement, sur ses propres données. Aucun dossier d'animal ou de
client n'est dans ce dépôt ni dans ClickHouse. Seuls des nombres de consultations par semaine de
deux cliniques, sous des noms anonymes, sont dans ClickHouse, avec l'accord de Treats ; ils ne sont
pas dans le dépôt.

## Contributeurs

- Ahmed B. (`@Bouly`)
- Zouhair Tajdine (`@L3awdMan`)
- Anisse Bendrihem (`@mamumi`)
