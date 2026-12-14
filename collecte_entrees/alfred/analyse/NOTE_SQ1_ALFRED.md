# Révisions passées de 4 séries d'entrée (ALFRED) : premiers résultats pour la sous-question 1

*Note de travail du 11.11.2026, pour le Travail de Master. Données publiques uniquement : ALFRED, de la Fed de Saint-Louis. Chiffres produits par `alfred/analyser_revisions.py`, tableaux dans ce dossier.*

## Ce qui a été fait

Les 4 séries d'entrée des nowcasts que la collecte prend sur FRED ont un historique complet de leurs versions dans ALFRED. Pour chaque valeur publiée, ALFRED donne le jour où elle a été publiée et le jour où elle a été remplacée.

| Code | Série | Historique des versions | Périodes analysées |
|---|---|---|---|
| AMXDNO | Commandes de l'industrie, États-Unis | depuis 06.2011 | 185 |
| AMTMVS | Livraisons de l'industrie, États-Unis | depuis 06.2011 | 185 |
| BOPSEXP | Exportations de services, États-Unis | depuis 01.1997 | 358 |
| RSXFS | Ventes du commerce de détail, États-Unis (série de remplacement) | depuis 06.2001 | 304 |

**Convention.** La croissance d'une période est mesurée comme dans le code de la CNUCED (`growthr` : x(t) / x(t-1) − 1), avec les deux valeurs en vigueur le même jour. Une révision est la variation de cette croissance, en points de pourcentage (pp). Seules comptent les périodes publiées pour la première fois après le début de l'historique, pour lesquelles la « première publication » est connue.

## Résultats

**1. Réviser est la règle, pas l'exception.** Plus de 99 % des périodes ont été révisées au moins une fois. Une période connaît en médiane 9 valeurs (AMXDNO, AMTMVS), 11 (BOPSEXP) ou 16 (RSXFS).

**2. Taille des révisions de la croissance mensuelle** (moyenne des valeurs absolues, en pp) :

| | AMTMVS | AMXDNO | BOPSEXP | RSXFS |
|---|---|---|---|---|
| 1re → 2e publication | 0,16 | 0,27 | 0,36 | 0,23 |
| 1re → 12 mois après | 0,22 | 0,50 | 0,80 | 0,39 |
| 1re → aujourd'hui | 0,39 | 0,67 | 0,87 | 0,43 |
| Croissance moyenne (valeur absolue) | 0,92 | 1,80 | 1,05 | 0,98 |
| Révision / croissance (« bruit sur signal ») | 0,43 | 0,37 | 0,83 | 0,44 |
| Croissance qui change de signe entre la 1re publication et aujourd'hui | 8 % | 6 % | 21 % | 8 % |

- Les révisions ne sont pas petites par rapport au signal : de 37 % à 83 % de la croissance moyenne.
- Les exportations de services sont les plus révisées : une fois sur cinq, la croissance publiée d'abord a le mauvais signe.
- Le biais est faible (de −0,06 à +0,14 pp entre la 1re publication et aujourd'hui) : les révisions ne vont pas systématiquement dans un sens.

**3. Le calendrier explique une grande partie des révisions.** Chaque série a une révision annuelle, qui révise d'un coup plus d'un an de périodes :
- commandes et livraisons : en mai-juin ;
- exportations de services : en juin ;
- commerce de détail : de mars à mai.

Ces dates sont connues à l'avance. Ce sont exactement des « paramètres externes » au sens du pré-projet : elles permettent de savoir qu'une révision est attendue.

**4. Les révisions sont plus grandes en période de choc.** La révision moyenne à 12 mois augmente nettement pour les périodes de 2020, et elle reste un peu plus élevée en 2021-2025 qu'en 2011-2019 pour trois des quatre séries.

| | AMTMVS | AMXDNO | BOPSEXP | RSXFS |
|---|---|---|---|---|
| 2011-2019 | 0,22 | 0,38 | 0,55 | 0,32 |
| 2020 | 0,33 | 0,92 | 1,48 | 0,58 |
| 2021-2025 | 0,19 | 0,64 | 0,59 | 0,43 |

**5. Une révision mesurée sur le niveau trompe : il faut la mesurer sur la croissance.** On peut compter les révisions « plus grandes qu'une variation mensuelle typique de la série » de deux façons :

| | AMTMVS | AMXDNO | BOPSEXP | RSXFS |
|---|---|---|---|---|
| Écart mesuré sur le niveau | 17,6 % | 13,8 % | 32,3 % | 14,3 % |
| Écart mesuré sur la croissance | 0,1 % | 2,3 % | 6,7 % | 0,7 % |
| dont hors révisions annuelles (en nombre) | 1 | 0 | 75 | 13 |

Une révision annuelle décale souvent tout le niveau d'une série (par exemple +7 % pour les livraisons le 12.05.2023), mais change peu ses croissances. Or c'est la croissance que reçoit le modèle. Une règle fondée sur le niveau donne donc surtout de fausses alertes.

Une règle « médiane/MAD » appliquée aux révisions elles-mêmes déclare anormales de 5 % à 17 % d'entre elles. C'est beaucoup trop pour un contrôle utile : les révisions ont des queues épaisses, et le seuil doit être réglé série par série.

**5 bis. Quelle part d'une révision annuelle passe dans la croissance ?** (`alfred/revisions_annuelles.py`, tableaux `revisions_annuelles*.csv`)

La croissance d'un mois change à peu près de la différence entre l'écart de niveau de ce mois et celui du mois d'avant. Ce qui passe dans la croissance, c'est donc l'irrégularité de la révision d'un mois à l'autre, pas son ampleur.

| Part de l'écart de niveau qui passe dans la croissance (médiane) | AMTMVS | AMXDNO | BOPSEXP | RSXFS |
|---|---|---|---|---|
| Révisions courantes (1 à 4 mois récents) | 1,0 | 1,0 | 1,0 | 1,0 |
| Révisions annuelles, 24 derniers mois | 0,21 | 0,51 | 0,43 | 0,24 |
| Révisions annuelles avec au moins un mois révisé de plus d'une variation typique | 0 sur 13 | 5 sur 13 | 24 sur 29 | 7 sur 25 |

- **Une révision courante passe entièrement dans la croissance :** elle touche un ou deux mois récents, et l'écart de niveau est un écart de croissance.
- **Une révision annuelle passe à 20-50 %, c'est-à-dire qu'elle perd la moitié à quatre cinquièmes de son ampleur.** Exemple : le 25.04.2025, le commerce de détail a été abaissé de 2,1 % en moyenne sur 399 périodes, mais seulement 8 % de cet écart est passé dans la croissance.
- **Mesurer sur la croissance ne suffit pourtant pas à éviter les fausses alertes lors des révisions annuelles.** Pour les exportations de services, 24 révisions annuelles sur 29 contiennent au moins un mois dont la croissance bouge de plus d'une variation typique. Seul le calendrier (point 3) permet de reconnaître ces révisions comme normales. **Les deux règles sont complémentaires :** mesurer sur la croissance et tenir compte du calendrier.

**Conséquence immédiate :** le rapport hebdomadaire mesurait les révisions sur le niveau. Il les mesure maintenant sur la croissance. Pour la semaine du 10.11, il donne 5 alertes au lieu de 6 : la « large revision » du commerce de détail allemand venait du recalage de l'historique OCDE, pas d'un vrai changement de croissance.

**6. Notre collecte est confirmée par ALFRED.** Pour ces 4 séries, nos valeurs en vigueur sont identiques à celles d'ALFRED sur toutes les périodes, soit 416 ou 417 selon la série. Chaque nouvelle publication est vue le lendemain de sa date ALFRED, ce qui confirme la précision d'un jour. La collecte de 9h30 à Genève passe avant l'heure de publication américaine.

## Ce que ça apporte au Travail de Master

- **Sous-question 1 (erreurs passées) :** une première typologie appuyée sur des chiffres.
  - Révisions ordinaires : fréquentes, d'environ 0,2 à 0,9 pp, sans biais : ce ne sont pas des erreurs.
  - Révisions annuelles : prévisibles par le calendrier.
  - Révisions plus fortes en période de choc.
  - S'y ajoutent les cas réels déjà vus : séries figées sans alerte (CPB du côté de la CNUCED, cache OCDE du côté de la collecte) et choc de reprise du 03.11.
- **Sous-question 2 (détection) :** deux enseignements pour le réglage.
  - Mesurer sur la grandeur que reçoit le modèle.
  - Tenir compte du calendrier des révisions annuelles, sous peine de fausses alertes.
  - Les seuils seront à fixer sur 2010-2019, à tester sur 2021-2025, et 2020 servira de test de résistance, comme prévu dans le pré-projet.
- **Une révision n'est pas une erreur.** Elle ne devient une « révision anormale », au sens du pré-projet, que si elle sort nettement de l'ordinaire pour la série, une fois le calendrier pris en compte.

## Réserves

- Ces résultats portent sur 4 séries américaines, publiées par des agences qui révisent selon un calendrier strict. Ils ne valent pas tels quels pour les séries OCDE, CPB ou asiatiques.
- L'historique commence en 2011 pour les commandes et les livraisons.
- Une « révision annuelle » est définie ici comme une publication qui révise plus de 13 périodes d'un coup. C'est une convention de travail.
- La « variation typique » est l'écart robuste (1,4826 × MAD) des croissances mensuelles, sur toute la série, dans sa dernière version.
- Les impacts sur le nowcast (sous-question 3) restent à mesurer avec la réplique `nowcast_lstm`.
