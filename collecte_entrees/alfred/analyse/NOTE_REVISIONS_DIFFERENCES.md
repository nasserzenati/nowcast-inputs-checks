# Révisions des 13 séries transformées en différence (`50_chg`) : étape (b)

*Note de travail du 12.11.2026 pour le Travail de Master. Données publiques uniquement : notre collecte, du 24.10 au 12.11.2026. Script `alfred/revisions_collecte.py`, tableau `revisions_collecte.csv`.*

## Les séries

13 des 65 séries sont des enquêtes de conjoncture : soldes d'opinion (carnets de commandes, perspectives d'emploi, confiance), publiés à une décimale. La CNUCED ne les transforme pas en taux de croissance, mais en différence d'un mois à l'autre. Son code calcule (x / 2 + 50), puis la variation divisée par 100, ce qui revient à (x(t) − x(t−1)) / 200. Un solde peut être négatif ou proche de zéro, et un taux de croissance n'aurait donc pas de sens.

Avec une différence, c'est un décalage du niveau qui disparaît (+5 points sur tous les mois), et non une multiplication.

## Ce que montre la collecte

- 12 séries sur 13 ont été révisées au moins une fois, à une seule date chacune (03.11 ou 10.11). Les carnets de commandes américains, publiés en nombres entiers, n'ont pas été révisés.
- **Ce sont presque toujours des révisions d'arrondi.** En médiane, 100 % des valeurs révisées bougent de ±0,1 point, soit une unité de la dernière décimale publiée. Elles remontent souvent jusqu'en 2000-2005 : 177 périodes pour les carnets de commandes à l'export français, 129 pour les perspectives d'emploi allemandes.
- **Leur effet sur ce que reçoit le modèle est minuscule :** au plus 0,06 à 0,19 variation typique, sauf une exception.
- **L'exception : les carnets de commandes à l'export français de septembre 2026,** passés de −12,4 à −10,6 (+1,6 point de différence, soit 0,42 variation typique). C'est la seule vraie révision du groupe.
- **Pas d'effet d'atténuation, contrairement aux révisions annuelles américaines :** la part de l'écart qui passe dans la différence est d'environ 1,0. Des ±0,1 dispersés au hasard passent entièrement dans les différences, mais ils sont si petits que ça ne compte pas.
- Explication probable, à vérifier : le recalcul de l'ajustement saisonnier sur tout l'historique à chaque nouvelle enquête, puis l'arrondi à une décimale.

Pour comparaison, les 24 séries en taux de croissance révisées pendant la même période n'ont presque jamais de révisions d'arrondi, et des révisions plus grandes en variations typiques : médiane 0,16, maximum 1,58 pour la confiance des entreprises au Royaume-Uni.

## Ce que ça change

1. **Le nombre de valeurs révisées trompe.** Pour la semaine du 10.11, le rapport comptait 2 381 valeurs révisées, mais seulement 47 changent une croissance ou une différence d'au moins un dixième de variation typique. Pour la semaine du 03.11 : 1 008 valeurs, dont 68. Le rapport hebdomadaire affiche maintenant les deux chiffres.
2. **Un contrôle ne doit jamais se fonder sur le nombre de périodes révisées,** mais sur la taille de la révision de la grandeur reçue par le modèle, rapportée à la variation typique de la série. C'est déjà ce que fait la règle « large revision ».
3. **Pour les séries en différence,** le seuil en variations typiques suffit : aucune n'a déclenché d'alerte, et la seule vraie révision (France, +1,6) est bien la plus grande du groupe.

## Réserves

- Il n'y a qu'une date de révision par série, et elle tombe au moment du recalage OCDE après le cache. La révision vue peut cumuler plusieurs mises à jour.
- Ces séries n'ont pas d'historique de versions public comparable à ALFRED. Il faudra laisser tourner la collecte pour voir leur rythme réel de révision.
