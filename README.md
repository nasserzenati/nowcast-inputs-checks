# Automated checks of the input data of the UNCTAD trade nowcasts

Weekly checks of the data that go into the UNCTAD nowcasts of world trade (merchandise values and volumes, services)
and of world GDP, and of the nowcasts that come out. Work by Nasser Zenati during an internship at UNCTAD (Statistics,
Data and Digital Service), also used for a Master thesis (HES-SO).

This repository holds the code and **public data only**: the series as published by their sources, the nowcast files
published on [UNCTADstat](https://unctadstat.unctad.org/EN/Nowcasts.html), and an evaluation bench rebuilt from public
data. Nothing from the internal production pipeline is included.

## What it does
- **Collects** the 65 public input series of the nowcasts every day and keeps every version (`collecte_entrees/`).
- **Checks the inputs** before the weekly update (`controle_production/controle_hebdo.py`): download failures, late
  or stopped series, series silent in the nowcasts, repeated values, impossible values, unit and scale errors (x10,
  x100, x1000), unusual new values (robust z of 5 or more), large revisions, rescaled histories, file structure.
  Each alert is a question for a person, with a severity and a proposed replacement value; the originals are never
  changed, and a corrected copy is written only for safe fixes (unit errors, impossible values).
- **Checks the outputs** (`controle_production/controle_sorties.py`): nowcast not published, large weekly change, a
  nowcast moved by one input, news that do not add up, frozen nowcast, level out of range, one input dominating a
  quarter, share of the nowcast resting on stale inputs.
- **Compares two sources** of the same series (`controle_production/comparer_sources.py`), which is the only way to see
  a series dated one month off.
- **Ranks** each week the 5 items most likely to move the nowcasts (size x weight of the series).
- **Shows** everything in a Streamlit app (`app_controle/`).

## Install and run
```
python3 -m pip install -r requirements.txt        # pandas 2.2 to 3.x
cd collecte_entrees && python3 collecter.py && cd ..   # first collection (the archive is not in the repository)
cd controle_production
python3 -m unittest discover -s tests             # unit tests on fabricated data
python3 sources/exporter_collecte_publique.py --rebuild   # public collection in the layout the checks read
python3 controle_hebdo.py --source public          # input checks -> rapports/
python3 controle_sorties.py --source public        # output checks on the published files -> rapports/
cd ../app_controle && python3 -m streamlit run app.py
```
The production source (`--source production`) needs the UNCTAD pipeline folder, which is not in this repository.
API keys (FRED, WTO) are read from `collecte_entrees/.cle_fred` and `.cle_omc` if present; they are never committed.

## Folders
| Folder | What it holds |
|---|---|
| `collecte_entrees/` | Daily collection of the 65 public series, version base, weekly report (first prototype), data dictionary |
| `controle_production/` | The checks (inputs, outputs, comparison), their thresholds (`config_controles.json`), tests, public bench |
| `controle_production/banc_public/` | Evaluation bench on public data 2009-2025 (error injection, threshold curves), iteration 2 of the thesis |
| `nowcasts_unctad_archive/` | Weekly archive of the nowcast files published on UNCTADstat |
| `tableau_de_bord/` | Release calendar of the input series |
| `replique_nowcast/` | Replica of the merchandise-value model with `nowcast_lstm`, to see how an input error moves the nowcast |
| `app_controle/` | Streamlit app |

## Known limits
- **Slow drift is not found** from one series alone (a drift of 1.5 typical changes a month over 6 months: 26-42% at
  2-3% of clean series flagged); only a second source shows it.
- **Medium jumps are found about half the time**: a new value off by 5 typical changes is flagged at robust z = 5 in
  37-64% of cases on the public bench. The weekly ranked list is there for the modest errors that matter.
- **A one-month dating shift** is found only by comparing two sources.
- **Thresholds are provisional**: the final tuning follows the thesis protocol, on public data 2010-2019.
- **Most alerts on the production data come from the data** (a series later than usual), not from the download code
  failing. For the public collection, the download errors are read from its own daily log and shown first. When the
  production pipeline is rebuilt, each download error should be reported directly.
- Code comments and some working notes are in French.
