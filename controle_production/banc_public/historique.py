"""Public weekly history 2009-2025 for the evaluation bench of the Travail de Master (04.12.2026). Public data only.

What a weekly database would have held on each Tuesday, rebuilt from public data:
  - values: the latest values of the public collection (collecte_entrees/base_versions.csv), except the 4 FRED series,
    whose real past versions come from ALFRED (collecte_entrees/alfred/donnees/): for those, the value and the day it
    was published are the real ones;
  - availability: month m of a series is in the database of day w if it was published on or before w. The publication
    day is modelled per series from the public collection (months seen at the source since 24.10.2026, "reliable to
    one day"): m is published in month m + k, on day d, with k and d the series' medians (k kept only if within one
    month of the catalogue lag; otherwise the catalogue lag and day 15). Forecast series (fc_*) are cut at w's month.
Known bias (to state in the TM): outside the 4 ALFRED series the values are today's, not those of the time. Revisions
are therefore absent from the history (except ALFRED), the first values are already revised, and release days are
regular. This favours the checks on new values a little, and makes the revision checks testable only on ALFRED and on
injected revisions. 2020 is kept apart as a stress test (extreme but true values).

Fixed collection (22.12.2026): the collection is cut at a day (config_controles.json, bench.collection_day; or
Historique(jour_collecte=...)), as if it had stopped there: a value collected later does not exist, a value replaced
later is still in force. Without it, each new day of collection changes the values, the publication days and so the
random draws, and a run cannot be repeated. `empreinte` is a hash of the data used, written in every result file.

The history is never written to disk: Historique.base(w) builds one week in memory. The bench (banc.py) shows it to
controle_hebdo.py through empty placeholder files and a reading hook, so the checks run unchanged.
"""
import hashlib, json, os, sys

import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
PROD = os.path.dirname(ICI)
RACINE = os.path.dirname(PROD)
COLLECTE = os.path.join(RACINE, "collecte_entrees")
sys.path.insert(0, os.path.join(PROD, "sources"))
import exporter_collecte_publique as ex  # noqa: E402

ALFRED = {"AMXDNO": "manuf_orders_us_2", "AMTMVS": "manuf_shipments_us", "RSXFS": "rti_val_us", "BOPSEXP": "x_servs_us"}


with open(os.path.join(PROD, "config_controles.json"), encoding="utf-8") as _f:
    JOUR_COLLECTE = json.load(_f).get("bench", {}).get("collection_day", "latest")


def arreter_collecte(base, jour):
    """The version base as it stood at the end of `jour`: later versions left out, those replaced later in force."""
    b = base[base.debut_validite <= jour].copy()
    b.loc[b.fin_validite > jour, "fin_validite"] = ""
    return b


class Historique:
    def __init__(self, jour_collecte=None, avec_alfred=True):
        """jour_collecte: last day of the collection used ("latest": all of it; default: the config)."""
        cat, cor, base, _, code = ex.lire_collecte()
        jour_collecte = jour_collecte or JOUR_COLLECTE
        if jour_collecte != "latest":
            base = arreter_collecte(base, jour_collecte)
        self.catalogue = ex.catalogue(cat, cor, code)
        self.codes = list(self.catalogue.code)
        jour_valeurs = base.debut_validite.max()
        self.jour_valeurs = jour_valeurs  # last day with a new version
        self.jour_collecte = jour_valeurs if jour_collecte == "latest" else jour_collecte
        U = ex.instantane(base, code, self.codes, jour_valeurs)
        U.index = pd.to_datetime(U.index)
        self.U = U.sort_index()
        self.publication = self._publication(base, cor, code)
        # release date of every (month, series) cell, same shape as U
        R = pd.DataFrame(index=self.U.index, columns=self.U.columns, dtype="datetime64[ns]")
        for v in self.U.columns:
            k, d = self.publication[v]
            if k is None:  # forecast series: cut at the week's month
                R[v] = self.U.index
            else:
                R[v] = [(m + pd.DateOffset(months=k)).replace(day=1) + pd.Timedelta(days=d - 1) for m in self.U.index]
        self.R = R
        self.alfred = self._alfred() if avec_alfred else {}  # without: today's values for the 4 FRED series too
        self.cvs = set(self.catalogue.code[self.catalogue.sa == "y"])
        self.empreinte = self._empreinte()

    def _empreinte(self):
        """Hash of what the history is made of: values, publication days, catalogue, ALFRED versions."""
        h = hashlib.sha256()
        for d in [self.U.reset_index(), pd.DataFrame(sorted((v, *map(str, x)) for v, x in self.publication.items())),
                  self.catalogue, *(self.alfred[v] for v in sorted(self.alfred))]:
            h.update(d.to_csv(index=False, float_format="%.10g").encode())
        return h.hexdigest()[:16]

    def _publication(self, base, cor, code):
        lag = dict(zip(cor.id.map(code), cor.publication_lag_mois.astype(int)))
        n = base[(base.type == "nouvelle") & base.fiabilite_date.str.contains("fiable")].copy()
        n["code"] = n.id.map(code)
        n["m"] = [pd.Period(ex.mois(p)[:7], "M") for p in n.periode]
        n["k"] = [(pd.Period(d[:7], "M") - m).n for d, m in zip(n.debut_validite, n.m)]
        n["d"] = pd.to_datetime(n.debut_validite).dt.day
        obs = n.groupby("code").agg(k=("k", "median"), d=("d", "median"))
        out = {}
        for v in self.codes:
            if v.startswith("fc_"):
                out[v] = (None, None)
                continue
            k, d = lag[v], 15
            if v in obs.index and abs(obs.at[v, "k"] - lag[v]) <= 1:
                k, d = int(round(obs.at[v, "k"])), int(round(obs.at[v, "d"]))
            out[v] = (k, max(1, min(d, 28)))
        return out

    def _alfred(self):
        out = {}
        for fred, v in ALFRED.items():
            p = os.path.join(COLLECTE, "alfred", "donnees", f"{fred}_versions.csv")
            if v in self.U.columns and os.path.exists(p):
                a = pd.read_csv(p, sep=";", dtype=str, keep_default_na=False)
                a["date"] = pd.to_datetime(a.periode + "-01")
                a["valeur"] = pd.to_numeric(a.valeur, errors="coerce")
                a["debut"] = pd.to_datetime(a.debut_validite)
                a["fin"] = pd.to_datetime(a.fin_validite.replace("", "2100-01-01"))  # last day valid, included
                out[v] = a
        return out

    def debut_alfred(self, v):
        return self.alfred[v].debut.min() if v in self.alfred else None

    def base(self, jour):
        """Raw database of day `jour` (DataFrame indexed by date, one column per series code)."""
        w = pd.Timestamp(jour)
        x = self.U.where(self.R <= w)
        for v, a in self.alfred.items():
            if w >= a.debut.min():  # real versions from the start of the ALFRED history
                # ALFRED gives the last day a value was valid (inclusive)
                e = a[(a.debut <= w) & (a.fin >= w)].drop_duplicates("date", keep="last").set_index("date").valeur
                x[v] = e.reindex(x.index)
                extra = e.index.difference(x.index)
                if len(extra):
                    x = x.reindex(x.index.union(extra))
                    x.loc[extra, v] = e[extra]
        x = x.dropna(how="all")
        return x[x.index <= w + pd.DateOffset(months=1)]

    def mardis(self, debut, fin):
        return [d.strftime("%Y-%m-%d") for d in pd.date_range(debut, fin, freq="W-TUE")]
