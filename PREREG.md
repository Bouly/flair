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
