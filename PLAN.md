# Flair — plan du hackathon « Ahead of Time »

Samedi 5 décembre 2026, Albert School. **Arrêt des projets à 17h00**, pitchs à partir de 18h00.

## L'idée en une phrase

Flair prévoit la courbe de poids et de créatinine de chaque chat senior, repère ceux qui vont
vers une insuffisance rénale chronique (IRC), propose au vétérinaire quoi faire, et n'agit
jamais sans son accord.

## Pourquoi ça vaut le coup

Chiffres mesurés par Treats sur deux cliniques (868 chats avec une IRC, 2005 → 2026) :

- un tiers des chats meurent dans le mois qui suit le diagnostic : on diagnostique trop tard ;
- le poids décroche environ 21 mois avant le diagnostic (89 % du poids de référence un an avant) ;
- chez 73 % des chats qui avaient eu un bilan, la biologie était déjà anormale 4,4 mois avant.

Treats a déjà une règle en production : « chat de 10 ans ou plus qui a perdu 10 % en un an,
sans bilan ». Elle repère 55 % des futures IRC avec 27 % de faux positifs. Son défaut : elle
attend que la perte **ait eu lieu**.

**Ce que Flair ajoute** : la prévision. On alerte quand la courbe **va** franchir le seuil,
pas quand elle l'a franchi. Le gain se mesure en mois d'avance, à taux de fausses alertes égal.

## Les cinq règles du sujet, et comment on y répond

| Règle | Dans Flair |
|---|---|
| Timestral fait la prévision | Série mensuelle par chat (poids, créatinine), horizon 12 mois, 21 quantiles |
| Les agents décident quoi en faire | Mistral Large 4 lit la prévision et le dossier, propose une action dans une liste fermée |
| Chaque exécution tracée dans Langfuse | Une trace par chat : requêtes ClickHouse, prévision, appel au modèle, proposition |
| Un backtest sur des données jamais vues | Voir « Le backtest » : seuil figé sur la clinique A, mesuré sur la clinique B |
| Rien sans un humain qui dit oui | Liste de travail : le vétérinaire valide ou écarte (motif obligatoire). Rien n'est envoyé |

## Comment ça marche

```
Treats (export pseudonymisé)
        │  poids, analyses, date du diagnostic — aucun nom, aucun client, aucun texte
        ▼
   ClickHouse Cloud ── grille mensuelle par chat (SQL, trous = NaN)
        │
        ▼
   Timestral (en local, CPU) ── quantiles du poids et de la créatinine à 12 mois
        │
        ▼
   Signal de risque ── probabilité de passer sous 90 % du poids de référence,
        │              ou au-dessus de la norme de créatinine, dans l'année
        ▼
   Agent Mistral Large 4 ── une proposition : bilan senior, contrôle à 3 mois, ou rien
        │                    + le message au propriétaire, en brouillon
        ▼
   Vétérinaire ── valide ou écarte. Validé = « prêt à envoyer », simulation seulement
```

Timestral tourne sur la machine : les séries des animaux ne sortent pas vers une API de
prévision. Seul l'agent reçoit un résumé chiffré, sans identité.

### Les données

Une ligne par mesure, clé d'animal tirée au hasard pour l'export :

- `animals` : clé, espèce, sexe, année de naissance, clinique (A ou B) ;
- `weights` : clé, date, poids en kg (valeurs hors 0,5 à 100 kg écartées) ;
- `labs` : clé, date, analyte (créatinine, SDMA, urée, densité urinaire), valeur, borne haute ;
- `outcomes` : clé, date du premier diagnostic d'IRC, date de décès, date de dernière visite.

Périmètre : chats de 9 ans ou plus avec au moins quatre pesées. Les requêtes d'origine sont
dans le dépôt `back` de Treats (`docs/chantiers/laboratoire-de-donnees/requetes/`).

### La prévision

- Grille mensuelle, un mois sans pesée vaut NaN (Timestral accepte les valeurs manquantes).
- Deux variables prévues ensemble quand la créatinine existe, le poids seul sinon.
- Modèle : `Timestral-123M` pour commencer, `Timestral-28M` si c'est trop lent.
- Sortie stockée dans ClickHouse (`forecasts`) : médiane, quantiles 10 et 90, par mois.

### L'agent

- Entrée : âge, courbe, prévision, dernier bilan connu, valeurs rénales.
- Sortie : un JSON validé — action (liste fermée), explication en phrases, brouillon de message.
- Une réponse invalide est rejetée et tracée ; elle ne peut pas être validée.
- L'agent n'a aucun outil qui écrit ou envoie.

### La validation humaine

Une page (Streamlit) : la liste des chats signalés, la courbe avec la bande de prévision, la
proposition de l'agent, deux boutons. « Écarter » demande un motif, comme dans le moteur Treats.
La décision est écrite dans ClickHouse (`decisions`).

## Le backtest

Question : à fausses alertes égales, Flair alerte-t-il plus tôt que la règle actuelle ?

- **Méthode** : pour chaque chat, on se place à des dates passées, on ne montre au modèle que
  ce qui était connu ce jour-là, et on regarde si le chat a eu une IRC dans les 24 mois.
- **Comparés** : Flair (Timestral), la règle Treats (−10 % sur un an), une droite de tendance.
- **Mesures** : sensibilité, taux de fausses alertes, mois d'avance médians sur le diagnostic ;
  et l'erreur de prévision du poids à 6 et 12 mois contre « dernier poids reporté ».
- **Jamais vu** : Timestral n'a pas été entraîné sur ces dossiers (ils sont privés). Le seuil
  d'alerte est réglé sur la clinique A, puis figé dans `PREREG.md` **avant** de lancer la
  mesure sur la clinique B.

Si Timestral ne bat pas la droite de tendance, on le dit tel quel dans le pitch : le résultat
du backtest est ce qu'on montre, quel qu'il soit.

## Planning

| Heure | Quoi | Qui |
|---|---|---|
| 10h45 – 11h30 | Comptes ClickHouse, Langfuse, Mistral ; accord d'Amir sur l'export ; squelette du dépôt ; premier essai de Timestral | Ahmed + Claude |
| 11h30 – 12h30 | Export pseudonymisé, chargement dans ClickHouse, grille mensuelle | |
| 12h30 – 13h00 | Déjeuner ; `PREREG.md` figé et commité | |
| 13h00 – 14h30 | Prévision par chat, backtest, tableau de résultats | |
| 14h30 – 15h45 | Agent Mistral, garde-fou JSON, traces Langfuse | |
| 15h45 – 16h30 | Page de validation | |
| 16h30 – 17h00 | README, scénario de démo, dépôt du projet | |

**Point de décision à 14h00** : si les séries par chat sont trop creuses pour Timestral, on
ajoute une prévision par clinique (nombre de bilans seniors à prévoir par mois) et l'agent
propose le calendrier de la campagne de rappel.

**Ce qu'on coupe si on est en retard**, dans l'ordre : la page (remplacée par une validation
en ligne de commande), la créatinine (poids seul), le brouillon de message.

## Risques

1. **Les données.** Ce sont des dossiers de cliniques. Rien ne sort sans l'accord d'Amir, et
   seulement pseudonymisé : ni nom, ni propriétaire, ni texte libre, ni nom de clinique. Base
   ClickHouse supprimée après le hackathon. Si l'accord n'arrive pas : séries simulées à partir
   des chiffres des études, annoncées comme telles.
2. **Séries creuses.** Un chat a souvent 4 à 10 pesées en plusieurs années. C'est le vrai test
   technique du projet ; le point de 14h00 est là pour ça.
3. **Dépôt public.** Si le rendu demande un dépôt public : `data/` et `.env` sont ignorés par
   git, aucune donnée ne doit y entrer.
4. **Licence des poids Timestral** (MIT modifiée, avec un seuil de chiffre d'affaires) : à lire
   sur la fiche Hugging Face avant toute réutilisation chez Treats.

## Le pitch (3 minutes)

1. Un chat sur trois meurt dans le mois où on découvre son IRC.
2. Pourtant sa courbe de poids le disait deux ans plus tôt.
3. Démo : la liste du matin, un chat, sa courbe prévue, la proposition, le vétérinaire valide.
4. Le backtest : X mois d'avance sur la règle actuelle, sur une clinique jamais vue.
5. Déjà branché sur un vrai logiciel de clinique : ce n'est pas un jouet.

## Outils

Python 3.12 avec `uv`, `timestral`, `clickhouse-connect`, `mistralai`, `langfuse`, `streamlit`.
L'identifiant exact de Mistral Large 4 est à prendre dans la doc Mistral au moment de brancher.
