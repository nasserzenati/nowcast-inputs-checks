# Révisions des données et « Impact of revisions » publié par la CNUCED : premier rapprochement

*Note de travail du 11.11.2026 pour le Travail de Master (pont entre les sous-questions 1 et 3). Données publiques uniquement. Chiffres produits par `alfred/impact_revisions.py`, tableaux dans ce dossier : `impact_revisions_cnuced.csv`, `revisions_par_semaine.csv`, `comparaison_hebdo.csv`.*

## L'idée

Chaque fichier de nowcast publié par la CNUCED contient une colonne « Impact of revisions » : de combien le nowcast a bougé, cette semaine-là, parce que des données déjà connues ont été révisées. On la met en regard des révisions que nous voyons nous-mêmes, semaine par semaine :
- depuis juin, avec ALFRED, mais seulement pour les 4 séries FRED ;
- depuis la semaine du 03.11, avec notre collecte, pour les 65 séries.

La révision est mesurée comme le reçoit le modèle : c'est la variation de la croissance (ou de la différence) des périodes depuis janvier de l'année précédente. On l'exprime en « variations typiques » de la série.

## Ce que publie la CNUCED

- Les révisions bougent le nowcast **presque chaque semaine**, mais peu : depuis juin, elles pèsent 3 % à 11 % des mouvements selon le nowcast. Le reste vient des nouvelles données.
- Leurs plus fortes semaines :

| Semaine | Nowcast | Impact |
|---|---|---|
| 08.09 | Services, T3 | +0,20 pp |
| 06.10 | Marchandises en volume, T3 | −0,14 pp |
| 16.06 | Services, T3 | +0,11 pp |
| 10.11 | Marchandises en volume, T3 | −0,10 pp |
| 27.10 | Marchandises en valeur, T4 | +0,09 pp |

## Premiers rapprochements

1. **08.09, services : le cas le plus net.** Le 03.09.2026, les États-Unis ont révisé leurs exportations de services de janvier à juillet 2026, jusqu'à 1,4 point de croissance pour janvier. C'est la plus forte révision de cette série depuis juin, et la semaine où l'impact des révisions sur les services est le plus fort de toute la période (+0,20 pp sur T3, +0,06 pp sur T4). La coïncidence est frappante. Ce n'est pas une preuve : d'autres séries ont pu être révisées cette semaine-là sans qu'on les voie.
2. **Juin, services : contre-exemple instructif.** Au début de juin, la révision annuelle des exportations de services américaines a été aussi forte, mais elle portait surtout sur 2025. L'impact des révisions sur les services cette semaine-là est resté faible (−0,02 pp). **Hypothèse à tester : ce qui compte pour le nowcast, c'est la révision des périodes récentes, celles de l'année de la cible, pas la taille de la révision en soi.** Pour le TM, cela veut dire qu'un contrôle doit pondérer une révision selon l'âge des périodes touchées.
3. **06.10 et 16.06 : impacts forts sans révision américaine.** La révision venait donc d'une autre série. On ne peut pas savoir laquelle, puisque la collecte n'avait pas commencé. À partir de maintenant, on le verra.
4. **03.11 et 10.11 (65 séries) : résultat mitigé.**
   - Le 10.11, l'impact le plus fort est sur le volume (−0,10 pp en T3), et c'est aussi là que nos révisions sont les plus nombreuses et les plus grandes : confiance des entreprises au Royaume-Uni, exportations de l'Inde.
   - Le 03.11, en revanche, nos révisions sont réparties à peu près également entre volume, valeur et services. Pourtant, l'impact publié n'est visible que sur le volume (+0,03 pp) : il est presque nul pour la valeur et les services. La taille d'une révision ne suffit donc pas à prédire son impact, ce qui va dans le sens de l'hypothèse du point 2.
   - Ces deux semaines restent fragiles : les dates OCDE d'avant le 10.11 sont des bornes hautes à cause du cache. Une révision vue le 10.11 a pu être utilisée plus tôt par la CNUCED.

## Ce que ça apporte au TM

- **Une mesure publique de l'impact des révisions,** semaine par semaine, sans avoir besoin du modèle : c'est un premier repère pour la sous-question 3.
- **Une hypothèse claire :** l'impact dépend de l'âge des périodes révisées, et pas seulement de la taille de la révision. Ça se teste semaine après semaine, et à plus grande échelle avec la réplique `nowcast_lstm`.
- **Une règle pratique pour le rapport hebdomadaire :** classer les révisions selon les périodes qu'elles touchent (année de la cible d'abord).

## Réserves

- 4 séries seulement avant le 03.11, et 2 semaines comparables depuis, dont les dates OCDE sont incertaines. On a des indices, pas des preuves.
- La CNUCED publie un impact total, sans le détail par série : le rapprochement ne peut être que global.
- Le mardi, on ne sait pas à quelle heure la CNUCED prend ses données. Une publication du mardi peut tomber dans la semaine ou dans la suivante.
- On ne sait pas exactement comment la CNUCED calcule cet impact (ajustement saisonnier refait, réestimation du modèle). À demander à Daniel, sous forme de question.

## Suite

Le script se relance chaque mardi après l'archivage des nowcasts. Dès le 17.11, avec des dates OCDE fiables, chaque semaine ajoutera un point de comparaison propre.
