"""Small synthetic production folder for the unit tests (no real data needed).

Layout copied from the production pipeline: nowcast_data_update/helper/catalog.csv,
nowcast_data_update/output/<week>_database{,_sa,_tf}.csv and <week>_log.csv, update_unctad_nowcasts/parameters.csv and
output/nowcast_data_output.csv. Four series: a level series (lvl), a survey balance (bal), a quarterly series (qtr),
all in one model, plus a forecast series (fc_x). Eight weekly databases, every Tuesday from 2025-01-07; the
monthly series get a new month (2024-12) in the week of 2025-02-04 (NOUVEAU_MOIS) and the forecast changes every week.
"""
import os
import numpy as np
import pandas as pd

SEMAINES = [d.strftime("%Y-%m-%d") for d in pd.date_range("2025-01-07", periods=8, freq="7D")]
NOUVEAU_MOIS = "2025-02-04"


def series_completes():
    rng = np.random.default_rng(0)
    mois = pd.date_range("2010-01-01", "2025-03-01", freq="MS")
    lvl = 100 * np.cumprod(1 + 0.003 + 0.01 * rng.standard_normal(len(mois)))
    bal = np.round(5 * rng.standard_normal(len(mois)), 1) + np.linspace(-10, 10, len(mois))
    qtr = pd.Series(50 * np.cumprod(1 + 0.004 + 0.008 * rng.standard_normal(len(mois))), index=mois)
    qtr[~qtr.index.month.isin([3, 6, 9, 12])] = np.nan
    fc = 1000 + np.cumsum(1 + 3 * rng.standard_normal(len(mois)))
    return pd.DataFrame({"date": mois, "lvl": lvl, "bal": bal, "qtr": qtr.values, "fc_x": fc})


def base_semaine(complet, semaine):
    """What the database of a week holds: monthly series up to two months before the week, quarterly up to the last
    quarter ended three months before, forecasts up to the week's month."""
    w = pd.Timestamp(semaine)
    d = complet.copy()
    fin = (w - pd.DateOffset(months=2)).replace(day=1)
    d.loc[d.date > fin, ["lvl", "bal"]] = np.nan
    d.loc[d.date > (w - pd.DateOffset(months=3)).replace(day=1), "qtr"] = np.nan
    d.loc[d.date > w.replace(day=1), "fc_x"] = np.nan
    return d[d.date <= w.replace(day=1) + pd.DateOffset(months=1)]


def ecrire(d, chemin):
    d = d.copy()
    d["date"] = d.date.dt.strftime("%Y-%m-%d")
    d.to_csv(chemin, index=False)


def fabriquer(racine, modifier=None):
    """Writes the folder; modifier(semaine, nom_fichier, DataFrame) may change a file before it is written."""
    nc = os.path.join(racine, "nowcasts")
    sortie = os.path.join(nc, "nowcast_data_update", "output")
    os.makedirs(sortie, exist_ok=True)
    os.makedirs(os.path.join(nc, "nowcast_data_update", "helper"), exist_ok=True)
    os.makedirs(os.path.join(nc, "update_unctad_nowcasts", "output"), exist_ok=True)
    cat = pd.DataFrame({
        "code": ["lvl", "bal", "qtr", "fc_x"], "name": ["Level series", "Balance series", "Quarterly series", "Forecast"],
        "country": ["A", "A", "B", "C"], "frequency": ["m", "m", "q", "m"], "publication_lag": [1, 1, 2, 0],
        "units": ["index"] * 4, "source": ["src1", "src1", "src2", "src3"], "cumulative": [False] * 4,
        "sa": [False] * 4, "transformation": ["growthr", "50_chg", "growthr", "growthr"],
        "url": ["", "", "", ""], "download_group": [1, 1, 2, 3]})
    if modifier:
        cat = modifier(None, "catalog", cat)
    cat.to_csv(os.path.join(nc, "nowcast_data_update", "helper", "catalog.csv"), index=False)
    pd.DataFrame({"target_variable": ["x_world", "x_vol_world2", "x_servs_world", "gdp_world"],
                  "explanatory_variables": ["lvl,bal,qtr,fc_x", "lvl,bal", "lvl,qtr", "lvl,fc_x"]}).to_csv(
        os.path.join(nc, "update_unctad_nowcasts", "parameters.csv"), index=False)
    complet = series_completes()
    for k, s in enumerate(SEMAINES):
        brut = base_semaine(complet, s)
        brut.loc[brut.fc_x.last_valid_index(), "fc_x"] += 0.1 * k  # the forecast is updated every week
        sa = brut.copy()
        tf = brut.copy()
        # the pipeline's formulas (transform_data.r): growth on the row grid, step 3 for the quarterly series, 50_chg
        # for the balance (14.12.2026: checked by IN-19)
        for c in ["lvl", "fc_x"]:
            tf[c] = brut[c] / brut[c].shift(1) - 1
        tf["qtr"] = brut["qtr"] / brut["qtr"].shift(3) - 1
        tf["bal"] = ((brut["bal"] / 2 + 50) - (brut["bal"] / 2 + 50).shift(1)) / 100
        log = pd.DataFrame({"code": ["lvl", "bal", "qtr", "fc_x"], "download_group": [1, 1, 2, 3],
                            "status": [f"Took 0.1 minutes on {s}"] * 4})
        for nom, d in [("database", brut), ("database_sa", sa), ("database_tf", tf)]:
            if modifier:
                d = modifier(s, nom, d)
            ecrire(d, os.path.join(sortie, f"{s}_{nom}.csv"))
        if modifier:
            log = modifier(s, "log", log)
        log.to_csv(os.path.join(sortie, f"{s}_log.csv"), index=False)
    lignes = []
    rng = np.random.default_rng(1)
    niveau = {"x_world": 0.02, "x_vol_world2": 0.01, "x_servs_world": 0.015, "gdp_world": 0.03}
    params = {"x_world": ["lvl", "bal", "qtr", "fc_x"], "x_vol_world2": ["lvl", "bal"], "x_servs_world": ["lvl", "qtr"],
              "gdp_world": ["lvl", "fc_x"]}
    for s in SEMAINES:
        for t, entrees in params.items():
            periode = "2025-12-01" if t == "gdp_world" else "2025-03-01"
            news = {e: 0.0005 * rng.standard_normal() for e in entrees}
            niveau[t] += sum(news.values())
            lignes += [{"date_forecast": s, "target_period": periode, "target": t, "series": "nowcast",
                        "full_series_name": "Nowcast", "value": niveau[t]},
                       {"date_forecast": s, "target_period": periode, "target": t, "series": "revisions",
                        "full_series_name": "Impact of revisions", "value": 0.0}]
            lignes += [{"date_forecast": s, "target_period": periode, "target": t, "series": e, "full_series_name": e,
                        "value": v} for e, v in news.items()]
    out = pd.DataFrame(lignes)
    if modifier:
        out = modifier(None, "output", out)
    out.to_csv(os.path.join(nc, "update_unctad_nowcasts", "output", "nowcast_data_output.csv"), index=False)
    return nc
