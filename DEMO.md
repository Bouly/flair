# Scénario de démo — 5 minutes, tout dans le navigateur

Suit les cinq étapes demandées par les organisateurs : la question ou l'événement, le plan de
l'orchestrateur, le SQL et l'appel de prévision, la décision avec sa fourchette, la trace Langfuse.

**Aucune commande pendant la démo.** Tout se fait dans la page Flair, à la direction artistique de
Treats. Le menu est le dock en bas de l'écran : Accueil, Demander, Agents, Décider, Preuves.

## Avant de monter sur scène

Une seule commande, lancée avant, à laisser tourner :

```bash
uv run python -m flair.server
```

Puis, dans le navigateur :

1. Ouvrir la page Flair (`http://localhost:8600`) et, dans un second onglet, le projet Langfuse.
2. Dans le dock, **Demander** : clinique **E**. Le compteur doit afficher 14 créneaux par semaine.
   S'il affiche autre chose, cliquer sur **Rétablir**.
3. Dans le dock, **Décider** : écrire son nom dans le champ de gauche (il sert à valider).
4. Revenir sur **Accueil** : c'est l'écran de départ de la démo.

## 0:00 — Le problème (30 s, sur l'écran d'accueil)

« Un chat sur trois meurt dans le mois où on découvre son insuffisance rénale. Pourtant son poids
décroche près de deux ans avant. Les cliniques ont les signaux ; ce qui leur manque, c'est de savoir
combien de chats elles peuvent rappeler sans saturer leur agenda. »

## 0:30 — Un événement, et les agents en direct (dock : Demander)

« Un vétérinaire est absent huit semaines : la clinique E passe de 14 à 9 créneaux de bilan par semaine. »

1. Cliquer sur **Déclarer l'absence** : le compteur passe à 9, sa barre devient rouge.
2. Cliquer sur **Lancer les agents**.

À gauche, les cinq étapes se cochent une à une. À droite, chaque sortie d'agent s'affiche, pendant
environ une minute. À commenter au fil de l'eau :

- **Le plan de l'orchestrateur** (Mistral Large 4) : ses étapes, avec l'agent de chacune.
- **L'agent de prévision** : `Timestral-28M`, 84 bilans seniors chat prévus, entre 60 et 97. La colonne
  « recalé » dit que Timestral a été corrigé de ses propres erreurs passées sur cette série.
- **Le SQL** écrit par l'agent de données.
- **L'agent critique** : la demande médiane (84) dépasse les 72 créneaux. Il s'arrête.
- **La décision** : aucune campagne, une question au vétérinaire.

Phrase à dire : « Quand c'est risqué, les agents s'arrêtent et demandent. Cet arrêt est écrit par
le code dès que le critique le prononce : le modèle ne peut pas passer outre. »

Cliquer sur **Rétablir** : le compteur revient à 14.

## 1:45 — Le vétérinaire décide (dock : Décider)

Deux éléments attendent : la question qu'on vient de voir, et une proposition faite sans incident.
Sur la proposition :

- La courbe de l'année et la prévision.
- La décision avec sa fourchette : **37 propriétaires à rappeler sans risque, jusqu'à 67 si la
  demande suit la médiane**.
- Les 37 chats à rappeler d'abord, avec leurs faits (« Poids −11 % en un an », « Créatinine jamais
  recontrôlée »).
- Effacer le nom à gauche et cliquer **Valider la campagne** : refusé. Remettre le nom, valider :
  « 37 messages préparés au bac à sable, aucun envoi réel ».

Phrase à dire : « Rien ne part. Et une validation écrite par un agent est refusée par le code :
c'est testé. »

## 2:45 — La trace (dock : Agents, puis Langfuse)

Choisir dans la liste l'exécution de la clinique E qui porte la proposition `prop-d35a7f64`. Tout est
relu dans ClickHouse, rien n'est recalculé. Descendre jusqu'en bas : jetons, coût, puis cliquer sur
**Ouvrir la trace Langfuse**.

Dans Langfuse :

- L'arbre : `flair.run`, puis chaque agent, chaque appel à Mistral, chaque requête ClickHouse,
  l'appel Timestral et son recalage.
- La durée et le coût : environ 0,03 $ par exécution.
- Les notes : verdict du critique, résultat du backtest, coût.

## 3:45 — Les preuves, y compris ce qui a raté (dock : Preuves)

L'histoire à raconter, en suivant la page de haut en bas :

1. **Sur des séries réelles** de deux cliniques, Timestral fait 31 % d'erreur en moins que « même
   semaine l'an dernier ».
2. **Mais la décision ratait.** Sur 36 décisions de vrais bilans seniors, le nombre « sûr » ne
   tenait que dans 78 % des cas au lieu de 90 %.
3. **Un plus grand modèle n'y changeait rien** : Timestral-209M donnait les mêmes chiffres.
4. **La correction** : recaler Timestral sur ses propres erreurs passées, série par série.
5. **Vérifiée à l'aveugle** sur 84 décisions de séries réelles jamais regardées, avec la règle écrite
   avant : le nombre « sûr » tient dans 94 % des cas, la médiane tombe juste à 50 %.

À dire sans détour (c'est le bloc « Ce qui reste » de la page) :

- **La démo tourne sur des cliniques simulées** ; les vérifications, elles, sont sur du réel.
- **Le recalage a un prix** : la fourchette s'élargit, donc le nombre « sûr » baisse.
- **La prévision chat par chat ne marchait pas** : d'où le choix de prévoir par clinique.
- **Le test à l'aveugle est petit** : deux cliniques, une année.

## Si quelque chose casse

- **L'exécution en direct ne finit pas** : dans le dock, **Agents**, choisir l'exécution de la
  clinique E marquée `prop-e2fcdf50` : c'est le même incident, déjà enregistré.
- **La page ne répond plus** : recharger l'onglet du navigateur. Les exécutions passées restent
  dans ClickHouse.
- **Pas de réseau** : les fichiers de `results/` et ce document suffisent pour raconter la démo.

## Les deux exécutions de référence

| | Exécution | Proposition |
|---|---|---|
| Normale, clinique E | `run-432bfed714` | `prop-d35a7f64` (37 sans risque, 67 à la médiane) |
| Incident, clinique E | `run-3b0ccf38cc` | `prop-e2fcdf50` (question au vétérinaire) |

Projet Langfuse : https://cloud.langfuse.com/project/cmxabkrbd002xad0gxemkmm1n

En secours : l'ancienne page (`uv run streamlit run app.py`, mêmes fonctions sans l'habillage), ou
la ligne de commande (`flair.run`, `flair.replay`, `flair.incident`, voir le README).
