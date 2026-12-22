# Checks (inputs, outputs, comparison of two sources)

- `controle_hebdo.py`: input checks of the weekly databases (`--source public` or `--source production`).
- `controle_sorties.py`: output checks of the nowcasts and their weekly news.
- `comparer_sources.py`: the same series from two sources (values, dating, timeliness).
- `suivi_alertes.py`: alerts followed from week to week, review log.
- `propositions.py`, `copie_corrigee.py`: correction proposals and the corrected copy (never applied automatically).
- `config_controles.json`: every threshold. Change a value there, never in the code, then rerun the tests.
- `catalogue_controles.csv`: the list of checks (id, dimension, status).
- `banc_public/`: evaluation bench on public data; `tests/`: unit tests on fabricated data
  (`python3 -m unittest discover -s tests`).
