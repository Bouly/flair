# Protocole du backtest, fixé avant de le lancer

Écrit et commité le 5 décembre 2026, **avant** la première exécution de `flair.backtest`.
L'ordre des commits fait foi.

## Ce qui est mesuré

Timestral prévoit-il l'activité hebdomadaire d'une clinique mieux que les deux réflexes d'un
responsable de clinique : « comme la même semaine l'an dernier » et « comme ces deux derniers
mois » ?

## Données

- Les 192 séries hebdomadaires de `clinic_weekly` (8 cliniques × 24 séries), du 04/01/2021 au
  23/11/2026. **Ce sont des séries simulées** (`flair/clinics.py`, graine 20261205).
- Timestral n'a pas pu les voir : elles ont été générées aujourd'hui.
- Aucun réglage n'est fait sur la période de test. Il n'y a rien à régler : le modèle est
  utilisé tel quel (zéro-shot), avec tout l'historique d'avant l'origine comme contexte.

## Découpage

- Période de test : les 52 dernières semaines.
- 12 origines, une toutes les 4 semaines, de la semaine n−52 à la semaine n−8.
- À chaque origine : prévision des 8 semaines suivantes, en ne montrant que le passé.
- Soit 192 × 12 = 2 304 prévisions et 18 432 semaines notées.

## Modèle et références

- Modèle : `mistralai/Timestral-28M` (variable `TIMESTRAL_MODEL`), sur CPU.
- Référence 1, « saisonnière » : la valeur de la même semaine 52 semaines plus tôt.
- Référence 2, « récente » : la moyenne des 8 dernières semaines connues.

## Mesures

- **Mesure principale : erreur absolue relative** = somme des erreurs absolues de Timestral ÷
  somme des erreurs absolues de la référence saisonnière, sur toutes les séries. Sous 1,
  Timestral est meilleur.
- Part des séries où Timestral fait mieux que chaque référence.
- MASE : erreur absolue ÷ erreur de la référence saisonnière sur l'historique d'avant le test.
- Couverture : part des semaines où la valeur réelle tombe entre q10 et q90 (attendu : 80 %).
- Perte quantile pondérée (WQL) sur les 21 quantiles.

## Règle de verdict

- « Timestral meilleur » si l'erreur relative est sous 0,95 face aux **deux** références.
- « Pas de différence » entre 0,95 et 1,05 face à l'une des deux.
- « Timestral moins bon » si elle dépasse 1,05 face à l'une des deux.

Le résultat est publié tel quel, y compris par famille de séries, y compris s'il est mauvais.

## Limite connue d'avance

Des séries simulées avec une saison régulière sont plus faciles que de vraies séries. Ce
backtest prouve que la chaîne mesure correctement ; il ne prouve pas la justesse sur de vraies
cliniques. Le même protocole sera rejoué tel quel sur des agrégats réels s'ils sont disponibles.

## Ajout du 5 décembre, après le premier résultat (non prévu au protocole)

Le protocole ci-dessus note chaque semaine. La décision, elle, porte sur un **total de 8 semaines**.
Additionner les q90 de chaque semaine donne une fourchette trop large pour ce total : sur le
backtest, elle contient 99 % des totaux réels au lieu de 80 %.

`flair/calibrate.py` règle donc un seul paramètre, la dépendance entre semaines, sur les 6
premières origines du backtest, et le vérifie sur les 6 dernières : la fourchette du total
contient alors 78,7 % des totaux réels (78,2 % sur la partie de réglage). Résultat dans
`results/calibration.json`.

Ce réglage a été fait **après** avoir vu le résultat du backtest, sur les mêmes données. Il ne
change aucune prévision de Timestral ni aucun chiffre du backtest : il ne touche qu'à la façon
d'additionner les fourchettes.

## Backtest sur des séries réelles — fixé le 5 décembre à 12h55, avant de le lancer

Avec l'accord de Treats, le même protocole est rejoué sur des comptages hebdomadaires réels de deux
cliniques, notées R1 et R2. Ce sont des nombres de consultations par semaine : aucun dossier, aucun
animal, aucun client.

- **Séries** : pour chaque clinique, consultations de chats, de chiens, de chats de 10 ans et plus,
  de chiens de 8 ans et plus. Soit 8 séries.
- **Période** : du 07/01/2019 au 14/09/2026, soit 402 semaines.
- **Pourquoi s'arrêter au 14/09/2026** : la clinique R1 a changé de logiciel la semaine suivante, et
  son nombre de consultations par semaine double d'un coup (environ 60 à 150 pour les chats). C'est un
  changement de façon de compter, pas d'activité. Les deux cliniques sont coupées à la même date.
  Cette coupure a été décidée en regardant les séries brutes, avant tout backtest.
- **Ce qui reste dans l'historique, tel quel** : le creux du printemps 2020, une rupture de niveau
  chez R1 début 2023, et des semaines à zéro (fermetures) chez R2.
- **Découpage, références, mesures, règle de verdict** : identiques à ceux du haut de ce document
  (52 dernières semaines en test, 12 origines, horizon 8 semaines, erreur relative face aux deux
  références, verdict à 0,95 et 1,05).
- **Modèle** : `mistralai/Timestral-28M`, zéro-shot. Il n'a pas pu voir ces données : elles sont privées.

Le résultat sera publié tel quel dans `results/backtest_reel.txt`, à côté de celui des séries simulées.

## Vérification de la décision sur des bilans réels — fixé le 5 décembre à 13h00, avant de la lancer

La décision de Flair dit : « rappeler N propriétaires reste sûr même si la demande atteint le q90 ».
On vérifie cette phrase sur de vrais bilans.

- **Séries** : nombre hebdomadaire de consultations avec un bloc « Bilan sanguin », pour les chats
  de 10 ans et plus (R1 et R2) et les chiens de 8 ans et plus (R1). Du 07/01/2019 au 14/09/2026.
  Les chiens seniors de R2 sont écartés d'avance : 1,2 bilan par semaine, trop peu pour décider.
- **Prévision** : même protocole que plus haut (12 origines sur les 52 dernières semaines, 8 semaines
  d'horizon, `Timestral-28M`). Soit 36 décisions.
- **Fourchette du total** : la formule de `flair/plan.py`, avec la dépendance entre semaines déjà
  réglée sur les séries simulées (0,05). **Elle n'est pas réglée de nouveau sur ces données.**
- **Capacité** : Treats n'enregistre pas de nombre de créneaux. Hypothèse : la capacité par semaine
  est le 90e centile des 52 semaines qui précèdent l'origine, c'est-à-dire ce que la clinique a déjà
  su absorber. C'est une hypothèse, pas une mesure.

Ce qui est mesuré :

1. **La borne sûre tient-elle ?** Part des décisions où le total réel est resté sous le q90 prévu.
   Attendu : 90 %.
2. **La médiane est-elle au milieu ?** Part des décisions où le total réel est resté sous la médiane
   prévue. Attendu : 50 %.
3. **Les créneaux libres** : écart moyen, en créneaux, entre les créneaux libres prévus à la médiane
   et ceux réellement restés libres.

Règle de verdict, sur les 36 décisions : « la borne sûre tient » à 85 % ou plus ; « trop optimiste »
sous 80 % ; « à la limite » entre les deux.

Limite connue d'avance : 36 décisions dont les fenêtres se chevauchent, c'est un petit échantillon.

### Résultat de cette vérification, et correction annoncée avant de la tester (13h05)

Résultat, publié tel quel dans `results/decision_reelle_premier_essai.txt` : le total réel est resté
sous le q90 prévu dans **78 %** des 36 décisions (attendu 90 %), sous la médiane dans 39 % (attendu
50 %). Verdict selon la règle fixée : **« trop optimiste »**. Dans 8 décisions sur 36, le plan
« sûr » aurait compté sur plus de créneaux libres qu'il n'en est resté.

Explication probable : la dépendance entre semaines (0,05) a été réglée sur des séries simulées, où
chaque semaine se trompe indépendamment. Sur de vraies séries, quand la clinique monte en charge,
toutes les semaines se trompent dans le même sens.

Correction testée, annoncée ici avant de la calculer :

- régler cette dépendance sur les **96 totaux des séries de consultations réelles** (source `reel`) :
  d'autres séries que les bilans, mêmes cliniques, même période ;
- refaire la vérification sur les **36 décisions de bilans**, avec cette valeur, sans autre changement ;
- même règle de verdict. Le résultat va dans `results/decision_reelle.txt`, à côté du premier.

Ce n'est plus un test à l'aveugle : c'est une deuxième tentative, sur la même période, après avoir
vu la première échouer.

## Timestral-209M contre Timestral-28M — fixé le 5 décembre à 13h10, avant de lancer le 209M

Question : le plus grand modèle corrige-t-il les deux défauts vus sur le réel, une médiane trop
basse et une borne « sûre » trop optimiste ?

- **Mêmes séries, même protocole**, seul le modèle change : les 8 séries de consultations réelles,
  les 3 séries de bilans réels, puis les 36 décisions.
- **Fourchette du total** : la dépendance entre semaines reste à 0,10, la valeur réglée avec le 28M
  sur les consultations réelles. Elle n'est pas réglée de nouveau pour le 209M.
- **On adopte le 209M pour Flair** seulement si, sur les 36 décisions, le total réel reste sous le
  q90 prévu dans 85 % des cas ou plus **et** si son erreur sur les bilans réels est inférieure à
  celle du 28M. Sinon on garde le 28M, plus léger.
- Les résultats du 209M vont dans des fichiers à part (`results/*_209M.*`) ; ceux du 28M ne sont
  pas écrasés.

### Résultat de la comparaison 28M / 209M

| | Timestral-28M | Timestral-209M |
|---|---|---|
| Consultations réelles, face à « l'an dernier » | 0,689 | 0,689 |
| Consultations réelles, face à « moyenne des 8 dernières semaines » | 0,926 | 0,926 |
| Bilans réels, face à « l'an dernier » | 0,721 | 0,723 |
| Bilans réels, face à « moyenne des 8 dernières semaines » | 0,950 | 0,953 |
| Erreur absolue totale sur les bilans | 843,7 | 846,2 |
| Décisions où le total réel reste sous le q90 (attendu 90 %) | 83 % | 83 % |
| Décisions où le total réel reste sous la médiane (attendu 50 %) | 39 % | 39 % |

Selon la règle fixée avant : **on garde le 28M**. Le 209M n'atteint pas 85 % et son erreur n'est pas
plus faible. Il ne corrige ni la médiane trop basse ni la borne « sûre » trop optimiste : le défaut
ne vient pas de la taille du modèle.

## Correction de la médiane trop basse — méthode et test fixés le 5 décembre à 13h20, avant de coder

Constat sur le réel : la médiane de Timestral est trop basse (le total réel n'est dessous que 39 %
du temps) et la borne « sûre » tient 78 à 83 % au lieu de 90 %. Un plus grand modèle n'y change rien.

### La méthode : recaler Timestral sur ses propres erreurs passées

Tous les nombres viennent de Timestral. On ne fait que le corriger avec ce qu'il a lui-même raté
sur la même série, en n'utilisant que le passé connu au moment de la décision.

Au moment de décider pour une série, sur 8 semaines :

1. On rejoue Timestral sur les **19 fenêtres de 8 semaines déjà écoulées** juste avant (sans
   chevauchement), chaque fois en ne lui montrant que ce qui précédait la fenêtre.
2. Pour chaque fenêtre : rapport = total réel ÷ total médian prévu.
3. **Biais** = médiane des rapports des **6 fenêtres les plus récentes**, borné entre 0,7 et 1,4.
   Médiane corrigée = médiane de Timestral × biais.
4. **Fourchette** : on divise les 19 rapports par le biais ; la borne haute est le 18e plus petit
   de ces 19 rapports corrigés, la borne basse le 2e plus petit (règle conforme pour 90 % et 10 %).
   q90 corrigé = médiane corrigée × borne haute ; q10 corrigé = médiane corrigée × borne basse.

Ces cinq nombres (19, 6, 0,7, 1,4, et les rangs 18 et 2) sont fixés ici et ne seront pas retouchés.

### Le test

- **Jeu de mise au point** : les 36 décisions de bilans réels, déjà vues et déjà ratées deux fois.
  Un bon résultat ici ne prouve rien à lui seul.
- **Contrôle** : les 192 séries simulées, pour vérifier que la correction ne casse pas ce qui marchait.
- **Test à l'aveugle** : des séries réelles **jamais extraites ni regardées jusqu'ici**, tirées des
  deux mêmes cliniques et extraites seulement une fois le code écrit : bilans sanguins des chats et
  chiens non seniors, consultations des chatons et chiots de moins d'un an. Une série à moins de
  2 par semaine en moyenne est écartée, sur cette seule règle. Même période, mêmes 12 origines.

### Règle d'adoption, jugée sur le test à l'aveugle seulement

On branche la correction dans Flair si, sur les décisions à l'aveugle :

- le total réel reste sous le q90 corrigé dans **85 à 97 %** des cas (attendu 90 %) ;
- et sous la médiane corrigée dans **35 à 65 %** des cas (attendu 50 %) ;
- et si, sur les séries simulées, la fourchette corrigée contient au moins 75 % des totaux.

Sinon on ne la branche pas, et on publie quand même les trois résultats.

### Résultat de la correction

| | Timestral brut | Recalé | Attendu |
|---|---|---|---|
| **Test à l'aveugle** (7 séries réelles, 84 décisions) : total réel sous le q90 | 89 % | **94 %** | 90 % |
| Test à l'aveugle : total réel sous la médiane | 50 % | **50 %** | 50 % |
| Jeu de mise au point (36 décisions de bilans seniors) : sous le q90 | 83 % | 94 % | 90 % |
| Jeu de mise au point : sous la médiane | 39 % | 67 % | 50 % |
| Contrôle simulé (174 séries, 2 088 décisions) : dans la fourchette q10-q90 | 83 % | 84 % | 80 % |

Les trois conditions de la règle d'adoption sont remplies : **la correction est branchée dans Flair**.

Ce que ce résultat ne dit pas :

- Sur les séries du test à l'aveugle, Timestral brut était déjà presque juste (89 % et 50 %) et le
  biais mesuré y est proche de 1. Le test montre que le recalage ne dégrade rien et resserre la borne
  « sûre » vers le haut ; il ne redémontre pas à lui seul la correction de la médiane, visible
  seulement sur le jeu de mise au point.
- Sur le jeu de mise au point, le recalage sur-corrige un peu la médiane (67 % au lieu de 50 %).
- L'erreur de la médiane augmente légèrement (13,2 % → 14,0 % à l'aveugle) : le recalage rend la
  fourchette plus juste, pas la prévision centrale plus précise.
- Une série a été écartée par la règle des 2 par semaine : les bilans de chiens adultes de R2 (1,5).
