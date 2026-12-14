# Application de suivi des données d'entrée des nowcasts CNUCED

Application locale (Streamlit) qui affiche les sorties des scripts de `collecte_entrees/`. Interface en anglais. Rien n'est publié en ligne.

## Lancer

Double-clic sur `Lancer_app.command`, ou dans le Terminal :

```
cd ~/Desktop/CNUCED_TM/app_controle
streamlit run app.py
```

L'application s'ouvre dans le navigateur (adresse `localhost`). Pour l'arrêter : Ctrl+C dans le Terminal, ou fermer sa fenêtre.

Paquets nécessaires : voir `requirements.txt` (streamlit, plotly, pandas).

## Fichiers

| Fichier | Rôle |
|---|---|
| `app.py` | Point d'entrée : liste des onglets et barre latérale. |
| `donnees.py` | Tous les chemins et toutes les lectures de fichiers, plus le lancement des trois scripts autorisés. |
| `vues/this_week.py` | Page d'accueil : rapport de la semaine, alertes, lancement du rapport. |
| `vues/series.py` | Une série à la fois : fiche, valeurs et versions passées, arrivées et révisions, contributions aux nowcasts. |
| `style.py` | Habillage : feuille de style (valable en mode clair et en mode sombre) et petits composants d'affichage (en-tête, cartes d'indicateurs, tableau, fiche, note). Aucune donnée n'y est lue. |
| `assets/` | Logo et icône de l'application. |
| `vues/nowcasts.py` | Nowcasts publiés : dernière valeur, évolution semaine par semaine, contributions par série (8 séries, « Other », « Impact of revisions »), choix de la version publiée. |
| `vues/data.py` | Accès aux jeux de données et à leurs changements : séries d'entrée (changements par version, carte des révisions, comparaison de deux versions, valeurs à une date, téléchargements), fichiers de nowcasts publiés (fichier brut, changements entre deux publications), liste officielle Metadata (coches qui changent). Les téléchargements sont générés dans le navigateur. |
| `vues/calendar.py` | Calendrier des publications : à venir et passées, arrivée dans la collecte, utilisation dans les nowcasts, retards surlignés. Lit `tableau_de_bord/calendrier_publications.csv` (17 séries, calendrier saisi à la main). Bouton « Refresh calendar » qui relance `tableau_de_bord.py`. |
| `vues/audit.py` | Audit des 65 séries : statut, nowcasts alimentés, poids, fraîcheur ; filtres par statut et par nowcast, tri par poids, séries plus utilisées grisées. Lit le dernier `audit_series_<date>.csv`. |
| `vues/collection.py` | Santé de la collecte : bilan de chaque journée, détail par jour et par passage, dernier passage de chaque série, messages d'erreur. Lit `archive/journal.csv`. |
| `vues/briefing.py` | Page « My work so far » : présentation à l'équipe en 8 étapes : périmètre, origine des données (lue dans le catalogue et le dictionnaire), contrôles hebdomadaires, lecture des nowcasts, tests et résultats avec leur statut, points à demander, besoins, plan des prochaines semaines. Liens vers les pages qui montrent chaque point, détails repliés. |
| `vues/workplan.py` | Avancement du plan de stage : une carte par objectif (échéance, livrables faits ou en cours), un tableau par objectif (fait, manque, prochaine étape, lien vers la page de l'app), tableau modifiable pour mettre à jour. Lit et écrit `avancement_workplan.csv`. |
| `.streamlit/config.toml` | Couleur d'accent (bleu de l'ONU `#009EDB`), barre d'outils réduite. |

Le dossier des pages s'appelle `vues/` et non `pages/` : Streamlit traite un dossier `pages/` à sa façon, ce qui cassait le rechargement direct d'une page.

Chaque série a sa propre adresse : `http://localhost:8501/series?id=<id de la série>`, et `data?set=series&id=<id>` pour ses versions et ses téléchargements. La page Data s'ouvre aussi directement sur `data?set=nowcasts` ou `data?set=metadata`.

À l'ouverture (une fois par session du navigateur), si `archive/journal.csv` ou le dossier daté le plus récent de `archive/` est plus récent que `base_versions.csv`, l'application lance `construire_base_versions.py` avant d'afficher les pages.

## Règles

- L'application ne modifie aucun script. Elle écrit dans `app_controle/` (avancement du plan de travail) et, par l'actualisation (au démarrage si un fichier dérivé est périmé, ou avec le bouton « Refresh all data »), elle lance les scripts autorisés de `SCRIPTS_AUTORISES` dans `donnees.py` : `nowcasts_unctad_archive/outils/mettre_a_jour.py`, `collecte_entrees/construire_base_versions.py`, `rapport_controle.py`, `actualiser_audit.py`, `construire_dictionnaire.py` et `tableau_de_bord/tableau_de_bord.py`. Ces scripts écrivent dans leurs propres dossiers. Elle ne lance jamais `collecter.py`.
- Elle ne lit jamais les fichiers de clés (`.cle_omc`, `.cle_fred`).
- Les indicateurs de « This week » sont lus dans la section « Summary » du rapport, les alertes dans `alertes_<date>.csv`. La page Data compte les changements d'une série à partir de `base_versions.csv` : ces comptes concordent avec la colonne `changements` de `journal.csv`.
- La gravité d'une alerte reprend la table `GRAVITE` de `rapport_controle.py` (copiée dans `donnees.py`). Si cette table change dans le script, la mettre à jour ici aussi.

## État d'avancement

1. This week : fait.
2. Series : fait.
3. Nowcasts : fait.
4. Calendar : fait.
5. Series audit : fait.
6. Collection health : fait.

Les six pages du brief sont construites. Les deux boutons de lancement des scripts (page This week) ont été essayés le 10.11.2026 : la base, le rapport et les alertes réécrits sont identiques aux fichiers d'avant. Reste à essayer par Nasser : le double-clic sur `Lancer_app.command` dans le Finder (le script lui-même démarre bien l'application).

## Évolutions du 11.11.2026 (section 9 du brief)

- Page « Data », entre Nowcasts et Calendar : fait.
- Base de versions reconstruite à l'ouverture quand la collecte est plus récente : fait.
- Bouton « Refresh calendar » : fait et essayé le 11.11.2026.
- Vérifications de la section 9.4 : tenues (IPI Allemagne au 11.11 : 1 nouvelle période et 34 révisions, comme le journal ; historique téléchargé identique aux lignes de la base pour les 65 séries ; merch_vol 2026Q4 du 03.11 au 10.11 : une semaine ajoutée, passé inchangé ; Metadata du 20.10 au 10.11 : PIB 19 coches puis 0, détail Royaume-Uni ajouté en Services).

Fraîcheur des données : à chaque affichage, `verifier_fraicheur()` (dans `donnees.py`) compare les dates de modification des fichiers lus et vide le cache si l'un d'eux a été réécrit en dehors de l'application (collecte, script lancé dans le Terminal). Ajouté le 11.11.2026 : sans cela, une base reconstruite hors de l'application restait affichée dans son ancienne version.

## Origine des séries (24.11.2026)

- Page **Series** : nouvelle section « Where this series comes from » : source nommée par la CNUCED et son code (catalogue 2024), fournisseur où la série est réellement collectée, jeu de données, code, correspondance avec la CNUCED, réserve éventuelle, liens vers le site du fournisseur et vers le fichier utilisé par la collecte. Le sous-titre de la page indique « From <fournisseur> ».
- Page **Data**, vue « All series » : nouvelle colonne « Collected from ».
- Tout est lu dans `catalogue_series.csv` et `data_dictionary.csv` (fonction `origine_serie` de `donnees.py`, table `FOURNISSEURS`). Sauvegardes : `../app_controle_sauvegardes/*.avant_sources_2026-11-24.bak`.

## Page Workplan (29.11.2026)

- Nouvelle page **Workplan** : où j'en suis sur les 3 objectifs du plan de stage et ce qu'il manque. Données dans `avancement_workplan.csv` (une ligne par livrable : objectif, livrable, statut Done / In progress / Not started, fait, manque, prochaine étape, page de l'app qui le montre).
- Mise à jour : directement dans le fichier, ou dans « Update the progress » en bas de la page (bouton Save).

## Page Briefing (29.11.2026)

- Nouvelle page **My work so far** (fichier `vues/briefing.py`), juste après This week : déroulé de la présentation à l'équipe, une section par étape (sans durée affichée, l'écran peut être partagé). Les chiffres sur les données sont relus dans les fichiers ; ceux des tests viennent de `replique_nowcast/NOTE_REPLIQUE.md` et sont écrits dans `vues/briefing.py` (à mettre à jour à la main).

## Actualisation automatique (01.12.2026)

- À l'ouverture (une fois par session), l'app vérifie si un fichier dérivé est plus ancien que ses données (`donnees.a_actualiser`) : nouveaux fichiers de nowcasts dans `raw/`, nouvelle collecte, rapport de la dernière semaine absent, calendrier, audit ou dictionnaire en retard. Si oui, elle relance dans l'ordre (`donnees.tout_actualiser`, environ 10 secondes) : `mettre_a_jour.py` (archive), `construire_base_versions.py`, `rapport_controle.py --date <dernière version>`, `tableau_de_bord.py` (calendrier), `actualiser_audit.py`, `construire_dictionnaire.py`.
- Bouton **Refresh all data** dans la barre latérale : la même chose, à la demande. La barre latérale affiche aussi la date du calendrier et de l'audit.
- Calendrier : losange bordé de vert quand la collecte a vu la publication le jour même où les nowcasts l'ont utilisée.

## Calendrier étendu (01.12.2026)

- `tableau_de_bord/calendrier_officiel.csv` : 73 dates ajoutées le 01.12.2026 (enquêtes de la Commission européenne, Census, ministère des Finances japonais, Enterprise Singapore, Istat, INEGI, IBGE, ONS, Statistique Canada, Banque de France, CPB). Le calendrier couvre 42 séries sur 65.
- `tableau_de_bord/calendrier_sources.csv` : pour les 23 autres séries, ce qu'on sait de leur calendrier (pas de date fixe, source arrêtée, à compléter), affiché dans le menu « other series » de la page Calendar.
