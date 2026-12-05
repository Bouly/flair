# Flair — texte à lire, slide par slide

Présentation du hackathon Ahead of Time, 5 décembre 2026. 15 slides, 5:00 au total. Mis à jour sur l’application du 5 décembre après-midi (écrans Accueil, Chat, Décider, Preuves ; clinique de Paris).

Le deck : https://claude.ai/artifact/HxpmDe5ATv22VY43rFihYz. Le même texte est dans les notes de l’orateur de chaque slide.

## Le déroulé

| Slide | Titre | Chrono | Durée |
|---|---|---|---|
| 1 | Couverture | 0:00 → 0:10 | 10 s |
| 2 | Le problème | 0:10 → 0:30 | 20 s |
| 3 | Les signaux | 0:30 → 0:45 | 15 s |
| 4 | Flair, en trois temps | 0:45 → 1:05 | 20 s |
| 5 | Le premier essai, raté | 1:05 → 1:25 | 20 s |
| 6 | Le changement d’échelle | 1:25 → 1:40 | 15 s |
| 7 | L’architecture | 1:40 → 2:05 | 25 s |
| 8 | La démo : on pose la question | 2:05 → 2:40 | 35 s |
| 9 | La décision, avec sa fourchette | 2:40 → 3:05 | 25 s |
| 10 | Le cas risqué : les agents s’arrêtent | 3:05 → 3:25 | 20 s |
| 11 | Rien ne part sans le vétérinaire | 3:25 → 3:50 | 25 s |
| 12 | Le même Flair pour le chien | 3:50 → 4:05 | 15 s |
| 13 | Les preuves | 4:05 → 4:35 | 30 s |
| 14 | Les limites | 4:35 → 4:50 | 15 s |
| 15 | Fin | 4:50 → 5:00 | 10 s |

Le texte est écrit pour un débit calme, autour de 150 mots par minute. Répétez-le une fois chronomètre en main.

## Deux façons de faire les slides 8 à 13

- **Sans quitter les slides :** les slides 8, 10 et 11 montrent de vraies captures de l’application. Lisez le texte tel quel.
- **En direct dans l’application :** à la slide 8, passez sur `http://localhost:8600` et suivez les gestes notés sous chaque slide (ce sont ceux de `DEMO.md`). Dites le même texte, puis revenez aux slides à la slide 13 (les preuves) ou 14.

## Avant de monter sur scène

- Lancer l’application : `uv run python -m flair.server`, puis ouvrir `http://localhost:8600`. Aucune autre commande pendant la démo.
- Ouvrir le projet Langfuse dans un autre onglet.
- Poser la question une fois juste avant (Chat, « Insuffisance rénale du chat ») : cela donne une conversation de secours dans l’Historique.
- Les nombres à l’écran font foi. Ceux du script : chat 84 bilans (60 à 97) pour 112 créneaux, 37 et 67 propriétaires ; cas risqué 72 créneaux ; chien 45 bilans (34 à 54) pour 64 créneaux, 22 et 47 ; environ 0,02 $ par question.

## Les trois phrases à ne pas rater

1. **Prévoir, puis prescrire.** (slide 4)
2. **Les agents s’arrêtent quand c’est risqué. C’est dans le code, pas dans le modèle.** (slide 10)
3. **On a trouvé un défaut sur le réel et on l’a corrigé : 78 %, puis 94 %, test à l’aveugle.** (slide 13)

## 1. Couverture — 0:00 → 0:10 (10 s)

**À l’écran :** Logo flair, slogan, le chien et le chat devant le coucher de soleil.

> Bonjour, nous sommes l’équipe Flair. Flair, c’est le flair du chien appliqué aux données d’une clinique vétérinaire : on sent la maladie avant qu’elle ne se voie.

## 2. Le problème — 0:10 → 0:30 (20 s)

**À l’écran :** « Un chat sur trois meurt dans le mois qui suit le diagnostic. »

> Un chat sur trois meurt dans le mois qui suit le diagnostic de son insuffisance rénale. Ce n’est pas qu’on ne sait rien faire : on sait la ralentir. C’est qu’on la découvre trop tard. Ce chiffre vient des études de Treats, sur 868 chats.

**Geste :** Laisser une seconde de silence après la première phrase.

## 3. Les signaux — 0:30 → 0:45 (15 s)

**À l’écran :** 21 mois · 73 % · 55 %.

> Pourtant, le dossier le disait déjà. Le poids décroche vingt et un mois avant le diagnostic. Trois fois sur quatre, la biologie était déjà anormale quatre mois avant. Il manque la suite : combien d’animaux rappeler, et la clinique aura-t-elle la place ?

## 4. Flair, en trois temps — 0:45 → 1:05 (20 s)

**À l’écran :** Timestral prévoit. Mistral Large 4 propose. Le vétérinaire décide.

> C’est ce que fait Flair, en trois temps. Timestral prévoit l’activité de la clinique sur huit semaines, avec une fourchette. Mistral Large 4 et ses agents proposent combien de propriétaires rappeler, et lesquels d’abord. Et le vétérinaire décide : rien ne part sans lui. Prévoir, puis prescrire.

## 5. Le premier essai, raté — 1:05 → 1:25 (20 s)

**À l’écran :** Fond noir. 13,9 % contre 8,5 %.

> On commence par ce qui a raté. Notre première idée : prévoir la courbe de poids de chaque chat. Avec quinze pesées en six ans, Timestral fait moins bien qu’une simple droite : 13,9 % d’erreur contre 8,5. On l’a mesuré ce matin, on vous le dit, et on a changé d’échelle.

**Geste :** Ne pas s’excuser : c’est le passage qui donne du crédit au reste.

## 6. Le changement d’échelle — 1:25 → 1:40 (15 s)

**À l’écran :** Prévoir par clinique. Cibler par animal. 192 · 8 · 381.

> Une clinique, elle, produit des séries denses et saisonnières : ce pour quoi Timestral est fait. Donc on prévoit par clinique, et on cible par animal. Dans ClickHouse : 192 séries hebdomadaires, huit cliniques, six ans d’historique. Des cliniques simulées, on l’annonce.

## 7. L’architecture — 1:40 → 2:05 (25 s)

**À l’écran :** Un orchestrateur, quatre agents, un humain.

> Ce qu’on a construit aujourd’hui. Mistral Large 4 orchestre : il écrit le plan, sans calculer aucun nombre. L’agent de données écrit du SQL en lecture seule. L’agent de prévision appelle Timestral. Le critique vérifie, avec trois verdicts : ok, prudence, ou demander à l’humain, et là tout s’arrête. Le rédacteur prépare la proposition. Et le vétérinaire valide. Tout est tracé dans Langfuse : deux centimes par question.

## 8. La démo : on pose la question — 2:05 → 2:40 (35 s)

**À l’écran :** L’écran Chat : la question, les cinq étapes cochées, la réponse 37 · 67 · 84.

> La démo. Clinique de Paris. Dans le chat, on clique « Insuffisance rénale du chat ». Mistral Large 4 fait son plan. Timestral prévoit huit semaines : 84 bilans attendus, entre 60 et 97. L’agent de données lit ClickHouse. Le critique donne son feu vert. Et le rédacteur propose : 37 propriétaires à rappeler. Chaque étape se déplie : la prévision, le SQL, la trace Langfuse.

**Geste :** En direct : passer à l’application (http://localhost:8600), écran Chat, cliquer « Insuffisance rénale du chat », déplier « Timestral prévoit » puis « Trace Langfuse ». Sinon, commenter la capture.

## 9. La décision, avec sa fourchette — 2:40 → 3:05 (25 s)

**À l’écran :** 37 · 67, et la jauge 60 – 84 – 97 face aux 112 créneaux.

> La réponse, avec sa fourchette. Timestral attend 84 bilans, entre 60 et 97, pour 112 créneaux. Donc : rappeler 37 propriétaires sans risque, la clinique aura assez de places neuf fois sur dix. Ou jusqu’à 67, avec un risque sur deux de manquer de places. Et la liste dit quels chats rappeler d’abord, et pourquoi.

## 10. Le cas risqué : les agents s’arrêtent — 3:05 → 3:25 (20 s)

**À l’écran :** L’écran Chat marqué « Arrêt » : le critique dit stop, une question part au vétérinaire.

> Maintenant, le cas risqué : un vétérinaire est absent, il ne reste que 72 créneaux pour 84 bilans prévus. Le critique dit stop. Aucune campagne n’est proposée : une question part au vétérinaire. Les agents s’arrêtent quand c’est risqué, et c’est dans le code, pas dans le modèle.

**Geste :** En direct : Chat, bouton Historique, ouvrir une conversation marquée « Arrêt ».

## 11. Rien ne part sans le vétérinaire — 3:25 → 3:50 (25 s)

**À l’écran :** L’écran Décider : 37 · 67 · 84, la courbe, les boutons Valider et Écarter.

> Rien ne part sans le vétérinaire. Dans l’écran Décider, il voit la proposition, la courbe, la fourchette, et il valide ou il écarte. Même validés, les messages restent dans un bac à sable. Et les nombres viennent de Timestral et d’un calcul, jamais du modèle de langage : si le texte d’un agent ne les reprend pas, il est remplacé.

**Geste :** En direct : écran Décider, ouvrir « Paris, chat », cliquer Valider.

## 12. Le même Flair pour le chien — 3:50 → 4:05 (15 s)

**À l’écran :** 45 · 22 · 47.

> Et la même chaîne d’agents marche pour le chien senior, diabète et Cushing. 45 bilans prévus pour 64 créneaux : 22 propriétaires à rappeler sans risque, jusqu’à 47 au maximum. Il suffit de le dire dans la question.

**Geste :** En direct : écran Décider, ouvrir « Paris, chien ».

## 13. Les preuves — 4:05 → 4:35 (30 s)

**À l’écran :** −31 % · 78 % · 94 %.

> Les preuves, sur de vraies cliniques. Sur les séries réelles de deux cliniques, Timestral fait 31 % d’erreur en moins que « comme l’an dernier ». Mais on a trouvé un défaut : le nombre sûr ne tenait que dans 78 % des cas, au lieu de 90. On a recalé Timestral sur ses propres erreurs. Résultat, testé à l’aveugle sur 84 décisions jamais vues : 94 %.

**Geste :** En direct : écran Preuves, lire les trois chiffres.

## 14. Les limites — 4:35 → 4:50 (15 s)

**À l’écran :** Ce qu’on ne prétend pas.

> Ce qu’on ne prétend pas. Les cliniques de la démo sont simulées ; les mesures, elles, sont réelles, mais le test reste petit : deux cliniques, une année. Le taux de réponse est une hypothèse. La suite : brancher Flair sur les douze cliniques de Treats.

## 15. Fin — 4:50 → 5:00 (10 s)

**À l’écran :** Le coucher de soleil en plein écran, flair, « Merci. »

> Flair ne remplace pas le vétérinaire : il lui donne de l’avance. On sent la maladie avant qu’elle ne se voie. Merci.

**Geste :** Rester sur cette slide pendant les questions.

## Si le temps manque ou si la démo casse

- **Une minute de moins :** sautez les slides 6 et 12, et dites la slide 14 en une phrase : « démo simulée, mesures réelles, test encore petit ».
- **L’exécution ne finit pas :** Chat, bouton Historique, ouvrir une conversation marquée « Campagne » ou « Arrêt ». Ou restez sur les captures des slides.
- **La page ne répond plus :** rechargez. Tout est dans ClickHouse.
- **Une question sur les données :** les cliniques de la démo sont simulées, calibrées sur les études de Treats ; les trois chiffres des preuves viennent de séries réelles de deux cliniques, et la règle de réussite était écrite avant.
