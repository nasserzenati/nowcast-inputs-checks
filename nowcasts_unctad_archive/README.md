# Archive des nowcasts publics UNCTADstat

Source : https://unctadstat.unctad.org/EN/Nowcasts.html (fichiers publics, téléchargés à la main).
But : garder chaque version publiée des nowcasts, sans jamais l'écraser, pour pouvoir rejouer le passé semaine par semaine.

## Structure

```
raw/AAAA-MM-JJ/            un dossier par mise à jour UNCTAD (date « Last updated » en bas du CSV)
  AAAA-MM-JJ_<nowcast>_<période>.csv   fichier brut, jamais modifié
metadata/
  AAAA-MM-JJ_input_series.csv          liste des séries d'entrée (onglet Metadata), date de la capture
  captures/                            captures d'écran de l'onglet Metadata
derived/
  contributions_long.csv               toutes les contributions, une ligne par semaine et par série
  controles.csv                        résultat des contrôles, fichier par fichier
outils/
  mettre_a_jour.py                     refait le manifest, les contrôles et les fichiers dérivés
manifest.csv                           nom d'origine, date de mise à jour, empreinte SHA-256 de chaque fichier
non_publies.csv                        fichiers gardés mais pas publiés par la CNUCED (hors derived/, app et page)
```

Nowcasts : `merch_vol` (marchandises, volumes), `merch_val` (marchandises, valeurs), `serv` (services), `gdp` (PIB annuel).
Périodes : `2026Q4` pour un trimestre, `2026` pour une année.

## Règles

1. Le dossier porte la date « Last updated » du fichier, pas la date de téléchargement.
2. Un fichier brut n'est jamais modifié ni renommé après archivage. Tout calcul va dans `derived/`.
3. Si une mise à jour existe déjà dans l'archive, on ne la retélécharge pas.
4. Chaque ajout est noté dans `manifest.csv`, avec son empreinte SHA-256.

## Téléchargement automatique (14.12.2026)

`python3 outils/telecharger.py` récupère la dernière publication directement dans les fichiers que lit la page
UNCTADstat (`Nowcasts/index.json`, `dictionary.csv`, un CSV par nowcast et par période). Les fichiers du site sont
gardés tels quels dans `raw/<date>/source/` ; à côté, `raw/<date>/<date>_<nowcast>_<période>.csv` est la même table
au format du bouton « Download » (vérifié le 14.12.2026 : colonnes et valeurs identiques aux fichiers téléchargés à
la main sur toutes les semaines communes), et le manifest le note comme converti. Le PIB n'est pas pris : il n'est
plus affiché sur la page depuis le 03.11.2026, même si son fichier reste en ligne. Il tourne chaque mardi dans
`publication/mettre_a_jour_page.py`. La routine manuelle ci-dessous reste possible.

## Routine du mardi

1. Ouvrir la page Nowcasts. Pour les trois nowcasts trimestriels, télécharger le CSV du trimestre en cours, et aussi celui du trimestre précédent tant qu'il est encore mis à jour. Télécharger le PIB une seule fois : c'est le même fichier, quel que soit le trimestre choisi.
2. Lire la date « Last updated » en bas du fichier, et créer `raw/<date>/` si ce dossier n'existe pas encore.
3. Renommer les fichiers selon `<date>_<nowcast>_<période>.csv`.
4. Lancer `python outils/mettre_a_jour.py` depuis le dossier de l'archive. Le script affiche « Tous les contrôles sont OK. » ou la liste des problèmes.
5. Une fois par mois, refaire la capture de l'onglet Metadata, pour repérer une série ajoutée ou retirée. Enregistrer la nouvelle liste sous `metadata/<date>_input_series.csv` : le script utilise toujours la plus récente.

## Format des fichiers bruts

- Séparateur `;`, virgule décimale.
- Quatre ou cinq lignes de pied de page qui commencent par `#`.
- Colonne `Actual ` avec une espace à la fin : elle est vide tant que le chiffre officiel n'est pas publié.
- Valeurs : nowcast en % ; contributions en points de %. La ligne « Impact of revisions » mesure l'effet des révisions de données déjà publiées.

Lecture en Python :

```python
pd.read_csv(f, sep=";", decimal=",", comment="#")
```

## Contrôles faits le 20.10.2026

- Les colonnes des 10 fichiers correspondent exactement aux séries cochées dans l'onglet Metadata (65 séries).
- Depuis le 10.11, chaque version est contrôlée avec la liste Metadata en vigueur à sa date (colonne « metadata » de derived/controles.csv).
- Chaque semaine, la variation du nowcast est égale à la somme des contributions, à moins de 1e-7 point près (simple arrondi de calcul).
- Aucune semaine où le nowcast bouge sans contribution publiée.
- Le passé n'est pas réécrit : pour le T3 2026, les 16 semaines déjà publiées le 22.09 sont identiques dans la version du 13.10. Chaque fichier contient donc tout l'historique du trimestre.
- Le nowcast d'un trimestre continue d'être mis à jour après la fin du trimestre : le T3 a reçu de nouvelles semaines les 29.09, 06.10 et 13.10.
- Les valeurs affichées sur la page le 20.10 (T3 : 1,40 %, 3,65 %, 1,65 % ; PIB : 3,98 %) correspondent aux fichiers.
- Le fichier PIB téléchargé depuis l'écran T3 est identique, octet pour octet, à celui téléchargé depuis l'écran T4. Il n'est archivé qu'une fois.

## Journal des mises à jour

| Mise à jour UNCTAD | Reçue le | Fichiers | Contrôles |
|---|---|---|---|
| 22.09.2026 | non noté | 3 (T3) | OK |
| 13.10.2026 | 20.10.2026 | 7 | OK |
| 20.10.2026 | 24.10.2026 | 7 (PIB identique depuis T3 et T4) | OK : colonnes conformes, somme des contributions = variation, passé inchangé |
| 27.10.2026 | 28.10.2026 | 7 (PIB identique depuis T3 et T4) | OK |
| 03.11.2026 | 03.11.2026 | 7 (PIB identique depuis T3 et T4) | OK. Les 6 séries CPB et Singapour ont une contribution pour la première fois (silencieuses dans toutes les versions précédentes) ; sources inchangées cette semaine. Restent silencieuses : 5 indices de détail en valeur, services zone euro EZ19, Thaïlande. |
| 10.11.2026 | 10.11.2026 | 6 (onglet PIB absent de la page ce jour-là) | OK. Séries CPB et Singapour toujours connectées (pas de nouvelle publication des sources). Les news de la semaine (Inde, Canada, États-Unis, Corée du Sud, détail Allemagne) correspondent à une mise à jour de l'OCDE publiée le 10.11 après la collecte du matin (vérifié à 12h42 : septembre disponible) ; la collecte l'enregistrera le 11.11. Onglet Metadata recapturé le 10.11 (metadata/2026-11-10_input_series.csv) : plus de colonne PIB, 65 séries inchangées ; les 10 séries qui ne servaient qu'au PIB n'ont plus aucune coche ; une seule coche nouvelle : « Retail trade index, volume, United Kingdom » cochée en Services, mais absente des fichiers Services du 10.11 (contrôle « colonnes » en échec pour ces 2 fichiers, à revoir mardi prochain). |
| 17.11.2026 | 17.11.2026 | 6 (onglet PIB toujours absent) | OK pour la somme des contributions et le passé. Contrôle « colonnes » en échec pour les 2 fichiers Services, comme le 10.11 : « Retail trade index, volume, United Kingdom » cochée en Services mais absente des fichiers. Singapour (octobre, +15,6 %) : +1,35 pt sur le nowcast marchandises en valeur T4 (2,75 → 4,41 %). Les 12 séries avec news ont toutes une nouvelle valeur ou une révision dans la collecte. Fichiers téléchargés par Nasser, rangés par Claude. |
| 24.11.2026 | 24.11.2026 | 6 (onglet PIB toujours absent, 3e semaine) | OK pour la somme des contributions et le passé ; « colonnes » Services en échec comme avant (détail volume R.-U.). Semaine calme : marchandises en valeur T4 4,41 → 4,34 % (Japon +0,10, Corée −0,13, services France −0,05) ; volumes et services sans news. Les 3 séries avec news ont toutes une nouvelle valeur dans la collecte. Fichiers téléchargés par Nasser, rangés par Claude. |
| 01.12.2026 | 01.12.2026 | 3 (T4 seulement : les fichiers T3 sont identiques à ceux du 24.11, non réarchivés ; onglet PIB toujours absent, 4e semaine) | OK pour la somme des contributions et le passé ; « colonnes » Services en échec comme avant (détail volume R.-U.). Marchandises en valeur T4 4,34 → 5,42 % (Inde, octobre +16 % : +1,02 pt) ; volume T4 1,04 → 0,61 % (Inde −0,31, emploi futur Pays-Bas −0,16) ; services T4 −0,49 → −0,51 %. Nouvelle publication CPB (septembre, vue le 26.11, Europe de l'Est et CEI −14,5 %) sans news cette semaine. Onglet Metadata recapturé le 01.12 au soir (metadata/2026-12-01_input_series.csv) : 65 séries, une seule différence avec le 10.11 : « Retail trade index, volume, United Kingdom » n'est plus cochée en Services. Le contrôle « colonnes » du fichier Services T4 du 01.12 passe donc ; les échecs des 10.11, 17.11 et 24.11 restent (liste du 10.11). |
