# Collecte des séries d'entrée publiques

But : garder chaque semaine une copie des 65 séries publiques qui alimentent les nowcasts de la CNUCED (liste de l'onglet Metadata), pour pouvoir étudier plus tard les révisions et les erreurs, version par version.

## Lancer

```
pip install requests pandas openpyxl
python collecter.py
```

Automatiquement chaque jour (voir plus bas), ou à la main. Durée : quelques minutes (environ 25 requêtes).

Si des sources ont échoué, les relancer le même jour sans toucher au reste :

```
python3 collecter.py --completer --only cpb singstat
```

## Collecte automatique, tous les jours à 21h30 (depuis le 24.10.2026)

Installation, une seule fois : `bash installer_collecte_quotidienne.sh` (arrêt : `bash desinstaller_collecte_quotidienne.sh`).
Si le Mac dort à 21h30, la collecte se fait au réveil ; s'il est éteint, elle saute ce jour-là (les nouvelles valeurs seront prises le lendemain).
Chaque série n'est enregistrée que si elle a changé depuis sa dernière version : le journal note « inchangée » sinon.
Journal d'exécution : `logs/collecte.log`. Un jour sans ligne dans `archive/journal.csv` = collecte non faite.

## Ce que le script produit

```
archive/
  AAAA-MM-JJ/
    brut/<série>.csv|json|xlsx   réponse de la source, telle quelle
    series/<série>.csv           période ; valeur
    comparaison.csv              nouvelles périodes, valeurs révisées, périodes disparues depuis la collecte précédente
  journal.csv                    une ligne par série et par collecte : statut, dernière période, empreinte, changements
```

Une collecte du même jour n'est jamais écrasée. Une source en panne n'arrête pas les autres : elle apparaît en « échec » dans le journal.
Une série qui arrive raccourcie (elle s'arrête plus tôt que la version enregistrée, ou elle est vide) apparaît en « suspecte » (depuis le 22.12.2026) : la version précédente reste en vigueur, la réponse reçue est gardée à part dans `AAAA-MM-JJ/suspectes/`, la série est redemandée à chaque passage et l'alerte de panne la signale. Si la source a vraiment raccourci sa série : `python3 collecter.py --accepter <id>`. Cas réel : les exportations de services de la zone euro le 18.12.2026 (9 mois perdus, la source de repli s'arrêtait en 12.2025 ; ce repli est supprimé).

## Le catalogue (catalogue_series.csv)

Une ligne par série : nom CNUCED, source, méthode de collecte, code, adresse, statut de vérification.
Les codes viennent du dépôt public de la CNUCED `github.com/dhopp1-UNCTAD/nowcast_data_update` (catalogue des séries, juillet 2024), mis à jour quand la source a changé, puis vérifiés en ligne le 24.10.2026.

| Méthode | Séries | Remarque |
|---|---|---|
| oecd | 41 | API SDMX de l'OCDE, une requête par groupe de pays (limite ~60 requêtes/heure) |
| cpb | 6 | le lien du fichier change chaque mois : trouvé sur la page CPB, sinon `--cpb-url` |
| fred | 4 | API officielle de FRED avec la clé gratuite de `.cle_fred` (depuis le 21.12.2026) ; sans clé, ancienne adresse CSV |
| ibge, ons, ecb, eurostat, singstat | 6 | sans clé |
| wto | 1 | via la copie DBnomics, sans clé |
| hk_port, hk_airport | 2 | fichier de l'aéroport : lignes mensuelles, marque # provisoire / § révisé |
| manuel | 6 | 5 indices de commerce de détail en valeur (plus disponibles à l'OCDE) et arrivées touristiques en Thaïlande (Eikon, payant) |

## Pannes du 18-21.12.2026 et alerte de collecte

- **FRED (4 séries : AMXDNO, AMTMVS, RSXFS, BOPSEXP)** : depuis le 19.12, `fred.stlouisfed.org/graph/fredgraph.csv` répond 403 « Access Denied » à tout script (pare-feu du site, quel que soit l'en-tête). Correctif : `fetch_fred` passe par l'API officielle (`api.stlouisfed.org/fred/series/observations`), même code de série, avec la clé déjà utilisée pour ALFRED. Vérifié le 21.12 : valeurs identiques, période par période, au dernier fichier archivé des 4 séries (0 écart). Les messages d'erreur ne contiennent jamais la clé.
- **OMC (merchandise_exports_world)** : panne du 18.12 au 21.12, terminée le 21.12 à 21h30 (la série répond de nouveau, valeurs inchangées). Pendant la panne, l'API officielle répondait 500 à toute requête de données (autres indicateurs, autres pays, sans filtre de période), clé acceptée ; la copie DBnomics aussi. Panne côté OMC : rien n'a été corrigé ici. Aucune source de remplacement : la dernière version valide (17.12, jusqu'à 2026-Q3) est restée en vigueur.
- **Alerte** (`alerte_pannes.py`, lancé à la fin de chaque passage de `collecter.py`) : dès qu'une série a un dernier essai du jour en échec ou « suspecte » (raccourcie), notification macOS à chaque passage, fenêtre à fermer quand une série entre en panne, fichier `ALERTE_COLLECTE.md` (ignoré par git, effacé quand tout refonctionne), bloc « ALERTE » dans `logs/collecte.log` et bloc en tête du rapport hebdomadaire. Collecte absente après 13h30 = panne aussi. Test : `python3 alerte_pannes.py --test`.

## Premier lancement (24.10.2026)

52 séries OK sur 59 automatiques au premier passage, puis 59 sur 59 après corrections : lien du fichier CPB (page « latest »), lecture des lignes mensuelles de l'aéroport de Hong Kong (avec la marque # provisoire / § révisé), zone euro BCE à composition variable (U2, à partir du prochain lancement), SingStat : table M451521 qui remplace M450091 (trouvée avec chercher_singstat.py). Reste : l'OMC via DBnomics s'arrête à 2025-T4 (l'API officielle demande une clé gratuite).

## À vérifier

- BCE : la clé de la CNUCED (zone euro EZ19, jeu BP6) n'est plus mise à jour depuis 02.2023 ; le script utilise le jeu BPS, zone euro EA20. Le script essaie d'abord U2 (composition variable), mais les données reçues s'arrêtent en 12.2025, ce qui correspond à EA20 (I9) : confirmé le 10.11, l'URL U2 renvoie 404 (cette zone n'existe pas dans le jeu BPS).
- IBGE services : 56725 = indice de recettes nominales (comme la CNUCED), 56726 = volume.
- OMC : la copie DBnomics a un trimestre de retard ou plus.

Données publiques uniquement : rien de ce dossier ne provient de la CNUCED.

## Incident du 10.11.2026 : réponses périmées de l'OCDE

Du 24.10 au 10.11, l'API de l'OCDE a renvoyé à la collecte, pour certains groupes de séries, une réponse ancienne gardée en cache (même URL chaque jour). Ces séries apparaissaient « inchangées » alors que l'OCDE avait publié (ex. enquêtes de conjoncture Allemagne/Pologne : octobre disponible, collecte bloquée à septembre). Détecté en comparant la collecte aux news des nowcasts de la CNUCED. Correctif : en-têtes no-cache et date de début de requête variable à chaque passage (les périodes avant 2000-01 sont ensuite écartées). Conséquence : pour les séries OCDE, les dates de première apparition enregistrées avant le 10.11 peuvent être en retard.

## Sources alternatives (depuis le 10.11.2026)

Sept séries que l'ancienne source ne fournit plus (ou seulement payante, ou en retard) sont collectées ailleurs. Six ont le statut « alternative » dans le catalogue : ce ne sont PAS les séries d'origine de la CNUCED. La septième (OMC) est la même série que la CNUCED, prise à une autre adresse.
- Commerce de détail en valeur : France, Italie, Espagne (Eurostat sts_trtu_m) ; États-Unis (FRED RSXFS) ; Canada (Statistique Canada 20-10-0056-01).
- Arrivées de touristes, Thaïlande : fichier Excel du ministère du Tourisme (la catégorie de la page change chaque année : 817 = 2026P).
- Exportations mondiales : API officielle de l'OMC (statut « verified » : même série que la CNUCED). Clé gratuite dans `.cle_omc`, à ne jamais copier dans le code ni dans un dépôt.
Copies des versions précédentes : `collecter_avant_sources_alternatives.py`, `catalogue_series_avant_sources_alternatives.csv`.

## Audit des 65 séries (10.11.2026)

`audit_series_2026-11-10.csv` : une ligne par série. Elle donne la correspondance avec la CNUCED, le statut (active, alternative, plus utilisée), le poids dans les nowcasts depuis juin, les nowcasts alimentés au 20.10 et au 10.11, ainsi que le délai annoncé et le délai observé. Colonnes, règles, résultats et réserves : `audit_series_2026-11-10.md`. Les chiffres principaux ont été recalculés de façon indépendante.

La colonne `nowcasts` du catalogue suit la liste Metadata du 10.11.2026 (« aucun » = plus aucune coche, en général une série qui n'alimentait que le PIB). La liste du 20.10 reste dans l'audit et dans `nowcasts_unctad_archive/metadata/`.

## Base de versions

`python3 construire_base_versions.py` relit toute l'archive et écrit `base_versions.csv`. Le résultat est le même à chaque lancement pour une même archive. Chaque ligne donne une valeur d'une série pour une période, avec sa période de validité : de `debut_validite` (date de la version où elle apparaît) à `fin_validite` (vide = toujours en vigueur). C'est le principe d'ALFRED.
- `type` : initiale (déjà là au début de la collecte), nouvelle (période publiée pendant la collecte), révisée, marque changée.
- `fiabilite_date` : fiable à un jour près, ou borne haute (cache OCDE jusqu'au 10.11, API de l'OCDE injoignable les 26-27.10, changement de source de l'OMC, pas de collecte réussie la veille).
- `provisoire` : renseigné seulement quand la source le marque (Thaïlande « p », aéroport de Hong Kong « # » / « § »).
Contrôles au 10.11 : les 42 nouvelles périodes et les 3 389 révisions correspondent une à une aux fichiers `comparaison.csv` ; les valeurs en vigueur correspondent au dernier fichier de chaque série (65/65). Attention : la plupart des révisions du 28.10 et du 10.11 sont des séries OCDE dont l'historique a été recalé (cache, puis correctif), pas des révisions publiées ce jour-là.

## Rapport de contrôle hebdomadaire (prototype, depuis le 10.11.2026)

Le mardi, après l'archivage des nowcasts du jour (`nowcasts_unctad_archive/outils/mettre_a_jour.py`) :
`python3 rapport_controle.py` (ou `--date AAAA-MM-JJ` pour une autre semaine). Le script reconstruit la base de versions puis écrit dans `rapports/` le rapport (`rapport_controle_<date>.md`, en anglais pour l'équipe) et la liste des alertes (`alertes_<date>.csv`). Il couvre les 7 jours qui se terminent à la date donnée.
Contrôles, uniquement sur les séries qui alimentent encore un nowcast :
- nouvelle valeur : variation atypique (≥ 5 écarts robustes, médiane/MAD) ou erreur d'échelle (niveau ×10 ou ÷10) ;
- révisions des 24 derniers mois : révision de la croissance (et non du niveau, depuis le 11.11.2026) plus grande qu'une variation typique, ou changement de signe de la variation ;
- publication attendue mais pas collectée : date du calendrier officiel passée, ou retard sur le délai habituel de la CNUCED ;
- même valeur sur les 3 dernières périodes, et échec de collecte en fin de semaine ;
- après la mise à jour CNUCED : séries avec des news, et données collectées sans news (avec la date à laquelle les nowcasts les avaient déjà utilisées).
Les alertes sont triées par type, puis par poids de la série dans les mouvements des nowcasts (dernier fichier d'audit). Les seuils sont provisoires (sous-question 2 du TM). Essais : 03.11 (12 alertes) et 10.11 (6 alertes).

## Dictionnaire de données (depuis le 11.11.2026)

`python3 construire_dictionnaire.py` écrit `data_dictionary.csv` (en anglais, une ligne par série, 32 colonnes) à partir du catalogue, de la correspondance, du dernier audit, de la base de versions et de `catalogue_cnuced_2024_extrait.csv`. Ce dernier est un extrait du catalogue public de la CNUCED (`helper/catalog.csv`, juillet 2024) sans les adresses. Les formules des transformations viennent de `src/transform_data.r` du même dépôt.

## Historique ALFRED des séries FRED (depuis le 11.11.2026)

- `python3 alfred/telecharger_alfred.py` (internet, clé dans `.cle_fred`, jamais affichée) télécharge depuis ALFRED toutes les versions publiées des 4 séries FRED (AMXDNO, AMTMVS, BOPSEXP, RSXFS) dans `alfred/donnees/`. D'autres codes FRED peuvent être ajoutés en argument.
- `python3 alfred/analyser_revisions.py` (sans internet) écrit dans `alfred/analyse/` les tableaux et graphiques sur les révisions passées (sous-question 1 du TM). La synthèse et les réserves sont dans `alfred/analyse/NOTE_SQ1_ALFRED.md`.
- Vérification de la collecte : pour ces 4 séries, nos valeurs en vigueur sont identiques à celles d'ALFRED, et chaque arrivée est vue le lendemain de la publication (collecte de 9h30, avant l'heure de publication américaine).
- `python3 alfred/impact_revisions.py` (sans internet, à relancer chaque mardi après l'archivage des nowcasts) met en regard les révisions vues chaque semaine (collecte depuis le 03.11, ALFRED depuis juin pour les 4 séries FRED) et la colonne « Impact of revisions » des nowcasts de la CNUCED. Synthèse : `alfred/analyse/NOTE_IMPACT_REVISIONS.md`.
- `python3 alfred/revisions_annuelles.py` (après `analyser_revisions.py`) mesure, pour chaque révision annuelle et courante des séries ALFRED, quelle part de l'écart de niveau passe dans la croissance.
- `python3 alfred/revisions_collecte.py` décrit les révisions vues par la collecte pour les 65 séries, selon la transformation de la CNUCED (taux de croissance ou différence). Synthèse pour les séries en différence : `alfred/analyse/NOTE_REVISIONS_DIFFERENCES.md`. Depuis le 12.11.2026, le résumé du rapport hebdomadaire donne aussi le nombre de valeurs révisées qui changent une croissance ou une différence d'au moins un dixième de variation typique.

## Règles du rapport hebdomadaire (16.11.2026)

Règles revues après les tests de la réplique et le test 3
(`rapports/test3_fausses_alertes.md`). Ancienne version : `rapports/rapport_controle_avant_regles_2026-11-16.py.bak`.

- **Variation atypique** : alerte dès |z| ≥ 3 (au lieu de 5). À 5, aucune erreur discrète qui compte n'était signalée ; à 3, environ une fausse alerte toutes les 10 semaines sur les séries du nowcast en valeur.
- **Liste de vérification de la semaine** : les 5 éléments les plus inhabituels (nouvelles valeurs par |z|, lots de révisions par taille), sans seuil. Section 2 du rapport.
- **Série muette** : alerte quand une série cochée dans la Metadata n'a eu aucune contribution dans un nowcast depuis 10 semaines (15 pour une série trimestrielle). Section 4 du rapport.
- **Révisions annuelles attendues** : une révision vue pendant la fenêtre de révision annuelle de sa source (`calendrier_revisions_annuelles.csv`, paramètre externe) n'est pas signalée ; elle est marquée « Expected (annual revision) » dans la section 7. Fichier à compléter au fil des sources (4 séries américaines pour l'instant, d'après ALFRED).
- Les seuils restent provisoires : à revoir avec la typologie des vraies erreurs.

## Audit actualisé chaque semaine (01.12.2026)

- `actualiser_audit.py [--date AAAA-MM-JJ] [--verifier]` : écrit `audit_series_<date>.csv` à partir du dernier audit. Recalcule les poids depuis juin (par nowcast, part, rang, hors semaine du 03.11), les semaines avec news, le plus gros mouvement, la dernière période collectée et la fraîcheur des séries mensuelles. Le reste (statut, correspondance, arrivées, intégrations) est repris du dernier audit. `--verifier` recalcule l'audit du 10.11 et le compare à l'original : 0 écart sur les poids, les rangs, les périodes et la fraîcheur.
- `construire_dictionnaire.py` : la colonne de fraîcheur porte la date de l'audit utilisé (`freshness_vs_unctad_lag_<JJ_MM_AAAA>`).
- `rapport_controle.py`, section 8 : « already in the nowcasts on … » seulement si la dernière contribution est postérieure au jour où la collecte a vu la nouvelle valeur (avant, la nouvelle publication CPB de septembre était présentée à tort comme déjà utilisée).

## Sources de secours (02-03.12.2026) : règle d'usage

Colonnes `backup_source`, `backup_code`, `backup_status`, `backup_test` du catalogue, testées par `tester_sources_secours.py`.

**Règle : une source de secours ne remplace jamais automatiquement la source d'origine.**
- Ni la collecte (`collecter.py`) ni les contrôles ne lisent ces colonnes pour aller chercher des données à la place de l'original.
- Elles servent à documenter (dictionnaire de données, page Series de l'app) et, plus tard, à comparer l'original et le secours (alerte si les deux divergent).
- Passer une série sur sa source de secours est une décision humaine : on modifie à la main `method`, `code`, `url` du catalogue, on garde l'ancienne source dans `notes`, et on l'écrit dans le journal de ce README.
- Ce n'est pas la même chose que les 6 « sources alternatives » (`status = alternative`, 10.11.2026), choisies à la main parce que l'original n'existe plus.

Statuts : `validé` (corr. >= 0,9, même dernière période sauf mention), `proche` (0,7-0,9 ou base différente), `complément` (pas un substitut, signal en plus), vide (pas de secours testé).
