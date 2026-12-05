# Flair — où on en est, et ce qu'il reste

Hackathon « Ahead of Time », samedi 5 décembre 2026, Albert School. État à 12h50.

**Arrêt des projets : 16h00 d'après les diapositives du matin, 17h00 d'après le dossier de
ressources.** À faire confirmer ; d'ici là on vise 16h00.

## Ce qui est fait

| | État |
|---|---|
| Données dans ClickHouse Cloud, compte pour l'équipe | fait, vérifié avec le compte de l'équipe |
| Backtest de Timestral, protocole fixé avant | fait : 0,758 face à « l'an dernier », fourchette 79,8 % |
| Le même backtest sur 8 séries réelles de deux cliniques | fait : 0,689 face à « l'an dernier », fourchette 84,5 % |
| La décision vérifiée sur 36 décisions de vrais bilans seniors | fait : borne « sûre » trop optimiste, 78 % puis 83 % au lieu de 90 % |
| Timestral-209M essayé | fait : mêmes résultats que le 28M, on garde le 28M |
| Recalage de Timestral sur ses erreurs passées, branché dans les agents | fait : 94 % et 50 % à l'aveugle sur 84 décisions réelles |
| Fourchette d'un total de 8 semaines | fait : 78,7 % sur la moitié de vérification |
| Agents : orchestrateur, données, prévision, critique, rédacteur | fait, tournent avec Mistral Large 4 |
| Arrêt et question au vétérinaire quand c'est risqué | fait, vérifié en vrai avec l'incident de capacité |
| Traces Langfuse : agents, appels Mistral, SQL, Timestral, notes, coût | fait, vérifié par l'API |
| Page du vétérinaire : valider ou écarter, bac à sable | fait, testée dans le navigateur |
| Relecture d'une exécution depuis ClickHouse | fait |
| 30 tests | passent |

## Ce qu'il reste avant le rendu

| Quoi | Qui |
|---|---|
| Faire confirmer l'heure limite (16h ou 17h) | Ahmed |
| Vidéo de démo courte, à partir de [DEMO.md](DEMO.md) | collègue design, avec le zip d'illustrations |
| Répéter la démo une fois en entier, chronomètre en main | équipe |
| Rendre : le dépôt, la vidéo, le lien du projet Langfuse | Ahmed |
| Donner l'accès au dépôt (privé) au jury et aux coéquipiers | Ahmed |

Le rendu demande le dépôt : s'il doit être public, `.env`, `.env.team` et `data/` sont ignorés par
git, et aucune donnée de clinique n'y figure.

## Si on a du temps en plus, dans cet ordre

1. **Élargir le test à l'aveugle du recalage** : il passe sur 84 décisions de deux cliniques, c'est
   peu. Il faudrait d'autres cliniques et d'autres années, et la vraie capacité des agendas.
2. **Appeler Timestral depuis le SQL** de ClickHouse, comme le prévoit le kit des organisateurs.
   À demander à un mentor ClickHouse : aujourd'hui Timestral tourne en Python sur des séries lues en SQL.
3. **Un modèle plus petit pour les agents** (les organisateurs le suggèrent) : moins cher, plus rapide.

## Le barème, et où on se situe

| Critère | Points | Notre réponse |
|---|---|---|
| Qualité de la prévision et de la prescription | 25 | backtest tenu à l'écart, rejoué sur du réel, protocole écrit avant, ratés dits clairement. Défaut trouvé sur le réel (78 % au lieu de 90 %), corrigé, vérifié à l'aveugle (94 %) |
| Conception multi-agents | 25 | rôles séparés, passages de relais tracés, arrêt écrit par le code |
| Traces et évaluation | 20 | une trace par exécution, quatre notes dont la décision du vétérinaire, coût par exécution |
| ClickHouse à l'échelle | 15 | 192 séries, 18 432 semaines notées, calibration en SQL. Limite : volume modeste |
| Décision et impact | 15 | « 37 sans risque, 67 à la médiane », ou une question au vétérinaire |

## Comment on en est arrivé là

Le plan de départ était de prévoir la courbe de poids de chaque chat. Le premier essai a montré que
ça ne tenait pas : sur des courbes à trous, Timestral ne battait pas une simple droite (13,9 %
d'erreur contre 8,5 % sur les chats malades, chats simulés). Flair prévoit donc l'activité par
clinique, où Timestral est bon, et cible les chats avec les signaux que Treats a déjà mesurés.
