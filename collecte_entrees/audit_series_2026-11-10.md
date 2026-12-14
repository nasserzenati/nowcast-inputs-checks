# Audit des 65 séries d'entrée, au 10.11.2026

Fichier : `audit_series_2026-11-10.csv` (sep « ; », UTF-8, 65 lignes, 48 colonnes). Il contient une ligne par série du catalogue de la collecte, triée par statut puis par poids. Il réunit le tableau de correspondance avec la CNUCED et trois analyses : le poids, le statut et les délais. Chaque analyse a été faite séparément. Les chiffres principaux ont ensuite été recalculés de façon indépendante depuis les données brutes : tout concorde, et trois arrondis au 4e chiffre décimal ont été corrigés.

## Colonnes, par bloc

**Identité et correspondance**
- `id`, `serie`, `grouping`, `frequence`.
- `correspondance`, `source_cnuced_2024`, `code_cnuced_2024`, `notre_methode`, `notre_code`, `transformation_cnuced` : reprises de `correspondance_series_cnuced.csv`.

**Statut**
- `statut` : active, reconnectée, alternative ou plus utilisée. La règle est donnée plus bas.
- `statut_detail` : le détail, par exemple « active jusqu'à la version du 27.10 (PIB…) » ou « silencieuse ».
- `statut_source` : état de la série d'origine de la CNUCED (publiée, arrêtée à la source, figée, payante).

**Nowcasts alimentés**
- `nowcasts_au_2026-10-20`, `nowcasts_au_2026-11-10` : les coches de l'onglet Metadata à chaque date.
- `changement_liste` : ce qui a changé entre les deux dates.
- `presente_dans_fichiers_2026-11-10` : les nowcasts dont un fichier du 10.11 contient la colonne de la série.
- `incoherence_liste_fichiers_2026-11-10` : signale un écart entre la Metadata et les fichiers.

**Poids**, en points de pourcentage depuis le 01.06.2026 : somme des valeurs absolues des contributions, hors « Impact of revisions ».
- `poids_total_pp`, `part_total_pct`, `part_dans_son_nowcast_principal_pct`, `rang_total`.
- `poids_volume_pp`, `poids_valeur_pp`, `poids_services_pp`, `poids_pib_pp` : le poids par nowcast.
- `poids_hors_semaine_2026-11-03_pp` : le poids sans le choc de reprise du 03.11.
- `semaines_avec_news` : nombre de couples semaine × fichier avec une contribution.
- `vintages_avec_contribution`, `premiere_semaine_news`, `derniere_semaine_news`.
- `plus_gros_mouvement_pp`, `date_plus_gros_mouvement`, `nowcast_plus_gros_mouvement`.

**Délais**
- `delai_annonce_cnuced_mois` : délai du catalogue CNUCED 2024.
- `derniere_periode_collectee`, `periode_attendue_au_2026-11-10`, `retard_par_rapport_au_delai_cnuced`.
- `dates_annoncees_source` : tirées du calendrier officiel du tableau de bord.
- `nb_arrivees_observees`, `arrivees` : sous la forme « période→date [fiabilité] ».
- `delai_reel_median_jours` : jours entre la fin de la période et l'arrivée.
- `ecart_annonce_vs_reel_jours`.
- `integrations` : sous la forme « période→semaine CNUCED [base] ».
- `delai_integration_jours` : semaine CNUCED moins arrivée en collecte. Une valeur négative veut dire que la CNUCED avait la donnée avant nous.
- `date_premiere_version`, `date_derniere_version`, `commentaire`.

## Règle du statut (le premier critère vrai l'emporte)
1. **Plus utilisée** : aucune coche au 10.11. Ce sont surtout des séries qui n'alimentaient que le PIB, retiré de la page le 10.11.
2. **Alternative** : la série d'origine n'est plus publiée librement, et nous collectons une source publique de remplacement depuis le 10.11.
3. **Arrêtée** : série d'origine arrêtée, figée ou payante, sans remplacement. Aucun cas.
4. **Silencieuse** : aucune contribution depuis juin, sans autre explication. Aucun cas : les 7 séries silencieuses sont classées en 1 ou en 2, et `statut_detail` le précise.
5. **Reconnectée** : première contribution le 03.11.
6. **Active** : tous les autres cas.

## Résultats principaux
- **Statut** : 43 actives, 7 reconnectées (les 6 séries CPB et Singapour), 5 alternatives, 10 plus utilisées.
  - L'indice de détail en valeur de la France compte parmi les « plus utilisées » : il n'est plus coché nulle part au 10.11.
- **Poids** : 29,05 pp au total depuis juin, et 1,93 pp pour les révisions.
  - 58 séries ont un poids, 7 n'en ont aucun : les 5 indices de détail en valeur, la zone euro EZ19 et la Thaïlande.
  - Les 5 premières séries font 51,1 % du total.
  - La semaine du 03.11 pèse à elle seule 7,99 pp, dont 7,41 pour les 7 séries reconnectées.
  - Sans cette semaine, les exportations de marchandises dominent : Inde 3,90 pp, Royaume-Uni 3,20, Corée 1,95, France 1,20.
- **Nowcasts alimentés** :
  - Au 10.11, la Metadata n'a plus de colonne PIB.
  - « Retail trade index, volume, United Kingdom » est cochée en Services, mais absente des fichiers Services du 10.11. C'est la seule incohérence entre la liste et les fichiers.
  - La colonne `nowcasts` du catalogue de la collecte suit encore la liste du 20.10, avec 19 écarts.
- **Fraîcheur** au 10.11, par rapport au délai CNUCED :
  - 54 séries à jour.
  - 6 en avance d'une période. Pour la Thaïlande, le délai de référence est celui de la série Eikon d'origine, pas forcément celui du MOTS.
  - 1 en retard : le détail Japon en volume (dernière période 2026-06).
  - 1 arrêtée : la zone euro EZ19, dont la dernière période est 2025-12.
  - 3 sans objet : les séries OCDE « incl. forecasts », dont le fichier contient des prévisions jusqu'en 2027-T4 sans les distinguer des données observées.
- **Délais réels** :
  - Entre le 24.10 et le 10.11, 42 nouvelles périodes sont arrivées, dans 36 séries.
  - Seules 4 sont datées à un jour près : 3 FRED et 1 IBGE. Elles arrivent 35 à 37 jours après la fin du mois, le lendemain de la date annoncée, et la CNUCED les intègre 4 à 6 jours plus tard.
  - Les 38 autres sont des bornes hautes : 30 dues au cache OCDE, 6 au cache et à la panne, 2 au changement de source de l'OMC.
  - Sur 32 appariements en borne haute, 16 semaines CNUCED précèdent notre arrivée. La donnée était donc disponible plus tôt que ce que la collecte a vu.
- **Publiées mais absentes au 10.11**, ni dans la collecte ni dans un nowcast : IPI Allemagne 2026-09, exportations France 2026-09 et exportations Corée 2026-10.

## Corrections apportées en assemblant
- **Zone euro EZ19.** Le tableau de correspondance indiquait que nous collections la série U2 (zone à composition variable). Le fichier collecté va de 2013-01 à 2025-12 : la fin en 2025-12 correspond à la série I9 (zone à 20, avant l'entrée de la Bulgarie). Le script essaie bien U2 en premier. Confirmé le 10.11 : l'URL U2 renvoie 404, cette zone n'existe pas dans le jeu BPS. La correspondance est corrigée. Elle reste une question pour l'équipe, mais la série n'alimente plus aucun nowcast au 10.11.
- **Nombre d'alternatives.** Il y en a 6 dans le catalogue de la collecte. L'OMC a changé de source le 10.11 (API OMC au lieu de la copie DBnomics), mais reste `verified`. Dans l'audit, 5 apparaissent en « alternative », la France étant « plus utilisée ».

## Réserves
- La collecte commence le 24.10, et les alternatives le 10.11. Les délais réels reposent donc sur 18 jours, et rien n'est encore observé pour les alternatives.
- Les arrivées OCDE jusqu'au 10.11 sont des bornes hautes à cause d'un incident de cache, et la panne du Mac les 26 et 27.10 ajoute la même réserve. Les dates sont précises à un jour près.
- Une intégration « probable » suppose que la donnée a été publiée après la version précédente de la collecte. L'appariement du commerce de détail allemand 2026-07 (semaine du 01.09) est fragile.
- Le poids additionne des points de nowcasts différents et de deux cibles (T3 et T4). C'est un classement, pas une grandeur économique. Il mesure l'effet des nouvelles données publiées depuis juin, pas l'importance de la série dans le modèle.
- Le PIB n'est plus publié depuis le 10.11. Pour les séries qui n'alimentaient que lui, l'intégration de la dernière période est inconnue.
- Trois liens du calendrier officiel ne correspondent pas à leur période : CPB 06, exportations France 09 et détail Allemagne 09. Les dates elles-mêmes ne sont pas en cause.

## Questions pour l'équipe (à poser oralement, comme des questions)
1. Pourquoi le PIB a-t-il disparu de la page, et pourquoi le détail en volume du Royaume-Uni est-il coché en Services sans figurer dans les fichiers ?
2. L'équipe veut-elle remplacer les indices de détail en valeur arrêtés et la série EZ19 ? Nous avons des candidats publics.
3. Les données gratuites du MOTS seraient-elles utiles pour remplacer la série Eikon de la Thaïlande ?
