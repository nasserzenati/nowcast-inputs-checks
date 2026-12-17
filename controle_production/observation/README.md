# Contrôles en observation sur les livraisons de Daniel (depuis le 16.12.2026)

Chaque semaine, les contrôles tournent sur la livraison de production de Daniel en **simple observation**. Ils produisent un rapport, et rien n'est bloqué, corrigé ni remplacé : le modèle continue de lire les fichiers originaux. Les contrôles encore en réglage avec le Prof. Genoud restent éteints jusqu'à la décision du banc. Il s'agit de Z1 (`unusual_zero`), R10 (`long_repeat`) et W (`windows_in_periods`). `passage_observation.py` refuse de tourner si l'un d'eux est allumé.

## Chaque semaine (depuis `controle_production/`)

1. **Ranger la livraison** (zip du dossier `output` et `nowcast_data_output.csv`, téléchargés par Selma) :
   `python3 livraison.py --zip ~/Downloads/<zip> --sortie ~/Downloads/<nowcast_data_output>.csv`
   - La commande vérifie d'abord la livraison : un seul mardi, quatre fichiers, séries du catalogue, sortie qui contient la semaine, lignes passées inchangées. Elle refuse en cas de problème.
   - Ensuite seulement, elle range les fichiers dans `sharepoint/nowcasts/` (copie locale) et en garde une copie datée dans `sharepoint/livraisons/AAAA-MM-JJ/`.
   - Elle note les empreintes dans `sharepoint/livraisons/registre.csv`.
   - `--verifier-seulement` fait les vérifications sans rien écrire.
2. **Passer les contrôles** : `python3 passage_observation.py`. La commande lance les contrôles d'entrée, la comparaison avec la collecte publique et les contrôles de sortie, puis met à jour le bilan.
3. **Lire les rapports** de la semaine dans `rapports/` : `check_`, `sources_check_` et `outputs_check_…_production`.
4. **Écrire les verdicts** dans `journal_revue.csv` (error, real change, known issue ou false alarm). Claude propose un verdict avec sa preuve, et Selma tranche.
5. **Noter le temps de lecture** dans la colonne `reading_minutes` de `observation/bilan_hebdo.csv`, puis relancer `python3 passage_observation.py --bilan-seulement`.

## Le bilan (`observation/bilan_hebdo.csv`, hors git : données de production)

- Une ligne par semaine, par côté (inputs, sources, outputs) et par contrôle.
- On y trouve le nombre d'alertes, dont les nouvelles, et le nombre de verdicts de chaque sorte. Les alertes sans verdict sont comptées dans `no_verdict`.
- Le bilan est recalculé à chaque passage à partir des rapports et du journal. Seule la colonne `reading_minutes` est tapée à la main, et elle est conservée.
- Il commence le 08.12.2026, premier passage réel sur une livraison de Daniel.
- Ce sont les mesures « en conditions réelles » du TM : alertes justes, fausses alertes et charge de lecture par semaine.
