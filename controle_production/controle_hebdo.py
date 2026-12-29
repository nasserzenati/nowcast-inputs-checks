"""Weekly checks on the UNCTAD nowcast production pipeline (03.12.2026).

Reads the production folders as they are (read only):
  nowcast_data_update/output/YYYY-MM-DD_database*.csv and _log.csv, nowcast_data_update/helper/catalog.csv,
  update_unctad_nowcasts/parameters.csv and output/nowcast_data_output.csv.
Checks the latest weekly database against the previous one, for the series used by the models:
  1. Download failures  : groups marked "Not run" in the weekly log. A download that
                          fails without a message is caught by check 2.
  2. Late data          : latest month at least 2 months behind the publication lag in the catalogue (4 if quarterly).
     Release later than usual (04.12.2026): the next period is not in the database after the series' usual delay
     (learnt from its own weekly history) plus a margin, or after the date announced in the release calendar.
  3. Silent in nowcasts : no news (contribution) for 10 weeks (15 if quarterly) in the published output.
  4. Unusual new value  : robust z of the latest change >= 5 against the previous 10 years, or a level ratio close to
                          10, 100 or 1000 (scale error, level series only).
  5. Large revision     : a past value changed by more than 3 typical changes (robust) since the previous database;
                          "history rescaled" when most of it changed, or the whole history moved by one factor;
                          "annual revision" (for information) when most of it changed, not by one factor, in a month
                          where the series is revised every year (sources/revisions_annuelles.csv, 04.12.2026);
                          "sign of change reversed" (for information): a change of the last 24 months that changed
                          direction, both before and after of at least one typical change (pre-project definition).
  6b. Impossible value (04.12.2026): a new value at or below zero in a series in levels that has always been
                          positive; since 06.12.2026 also a revised month (positive last week, at or below zero
                          now). Many months revised at once: one alert for the series (rescaled history?).
  6. Repeated value     : new raw value equal to the previous month, for a series that repeats less than 2% of the time
                          (added 03.12.2026 after the error-injection test).
  0. Structure (added 03.12.2026 after the blind test): database missing, nothing new this week, log not from this
     week, duplicated or unreadable dates, series empty, non-numeric value, value dated in the future, latest month
     went back, values removed from the history, frequency mismatch with the catalogue, catalogue changed against
     etat/catalogue_reference.csv (accept a new catalogue with --accept-catalogue), duplicated catalogue code, download
     group partly updated (a series that updates with 90%+ of its group, when 2/3 of the group got a new month).
     Processed data incomplete (22.12.2026): an input missing from the adjusted or the transformed database, or whose
     latest month there differs from the raw one: the models would read old data for it.
Targets (22.12.2026): the series the models forecast and that are not inputs (config: model list, column
target_variable) are read too, with the checks on values, revisions and structure only: they are never late, silent or
downloaded with the inputs, but a wrong one would enter the next training.
Backup sources are NOT used here: they never replace the production inputs (see collecte_entrees/README.md).
Sources (04.12.2026): the same checks and thresholds run on any source exported in the layout of the production
pipeline, listed in config_controles.json ("sources"): the production pipeline (default) and the public collection
(--source public, exported by sources/exporter_collecte_publique.py). Each source has its own reference copies and
follow-up state (etat/ for production, etat/<source>/ otherwise) and its own lines in the review log (side "inputs"
for production, "inputs <source>" otherwise).
Usage:  python3 controle_hebdo.py [--source production|public] [--nowcasts PATH] [--date YYYY-MM-DD]
Writes rapports/check_YYYY-MM-DD.md (English) and rapports/alerts_YYYY-MM-DD.csv (_<source> added for other sources).
"""
import argparse, contextlib, csv, glob, json, os, sys
from datetime import date
from urllib.parse import urlsplit
import numpy as np
import pandas as pd

import suivi_alertes as suivi
import detecteur_foret
import propositions as pr
import copie_corrigee

ICI = os.path.dirname(os.path.abspath(__file__))
CODE = ICI  # folder of the code: external parameter files are found from here (ICI moves when reports go elsewhere)
ETAT = os.path.join(ICI, "etat")  # reference copies kept between runs (not moved when reports go elsewhere)
JOURNAL = os.path.join(ICI, "journal_revue.csv")  # human verdicts on alerts (see suivi_alertes.py)
with open(os.path.join(ICI, "config_controles.json")) as _f:
    _CONFIG = json.load(_f)
C = _CONFIG["inputs"]  # every threshold lives in config_controles.json
SOURCES = {k: v for k, v in _CONFIG["sources"].items() if not k.startswith("_")}  # same checks on every source
SEUIL_RETARD, Z, REV = C["late_months"], C["robust_z"], C["revision_typical_changes"]
ECHELLE = C["scale_tolerance_log10"]


def lire(nc):
    cat = pd.read_csv(os.path.join(nc, "nowcast_data_update/helper/catalog.csv")).drop_duplicates("code").set_index("code")
    par = pd.read_csv(os.path.join(nc, "update_unctad_nowcasts/parameters.csv"))
    modeles = {}
    for _, r in par.iterrows():  # an empty or numeric cell (a damaged file) is skipped or read as text
        if pd.isna(r.target_variable) or pd.isna(r.explanatory_variables):
            continue
        for v in str(r.explanatory_variables).split(","):
            if v.strip():
                modeles.setdefault(v.strip(), []).append(str(r.target_variable).strip())
    return cat, modeles


def lire_cibles(nc, series):
    """Target variables of the models that are not inputs of any of them, in the order of the model list."""
    par = pd.read_csv(os.path.join(nc, "update_unctad_nowcasts/parameters.csv"))
    noms = [str(x).strip() for x in par.target_variable.dropna()]
    return [v for v in dict.fromkeys(noms) if v and v not in set(series)]


def bases(nc, suffixe):
    f = sorted(glob.glob(os.path.join(nc, f"nowcast_data_update/output/20*_database{suffixe}.csv")))
    return {os.path.basename(x)[:10]: x for x in f}


@contextlib.contextmanager
def garde(alerte, v, etape):
    """A check that fails on a damaged file says so and lets the other checks run (added 03.12.2026, blind test)."""
    try:
        yield
    except Exception as e:  # noqa: BLE001 - any failure is reported, never hidden
        alerte("check could not run", v, f"{etape}: {type(e).__name__}: {str(e)[:150]}", 3, part=etape)


# only checks of timeliness and structure, where most inputs at once means one cause; value checks are never grouped
# (each series and its proposal must stay visible; 07.12.2026, second review of lot 2)
COLONNES_ALERTES = ["date", "check", "series", "name", "source", "models", "detail", "severity", "month", "value", "base",
                    "part", "ref", "weight", "proposal", "proposal_method", "proposal_confidence", "other_proposals",
                    "proposal_base", "proposal_note", "proposal_gap_typical_changes", "source_value", "corrected_copy",
                    "cascade"]
COLONNES_SUIVI = ["status", "first_seen", "side", "last_seen", "mode", "closed", "closed_severity", "reopened",
                  "reopened_skip"]
REGROUPABLES = {"late data", "silent in the nowcasts", "download failure", "release later than usual",
                "missing from the log", "values removed from the history", "values added to the history",
                "value dated in the future", "latest month went back", "non-numeric value", "series empty",
                "catalogue changed", "group partly updated", "group back to an older version"}


def cascades(al, n_series, ouvertes=True):
    """(rows that can be grouped, checks that fire on at least half of the inputs and at least 5 in this run)."""
    if not len(al) or "check" not in al:
        return pd.Series(False, index=al.index), []
    lim = max(C["cascade_min_series"], C["cascade_min_share"] * n_series)
    regroupable = (al.series != "ALL") & al.check.isin(REGROUPABLES) & (pd.to_numeric(al.severity, errors="coerce") < 3)
    if "status" in al and ouvertes:
        regroupable &= al.status.isin(["new", "ongoing"])
    groupes = [c for c, g in al[regroupable].groupby("check") if g.series.nunique() >= lim]
    return regroupable, groupes


def regrouper_cascades(al, n_series, ouvertes=True):
    """For the report only (the alerts file keeps one row per series, with a column cascade): one check of timeliness
    or structure firing on at least half of the inputs (and at least 5) in the same run is mostly one problem of the
    whole database (an outage at a republisher, a failed download job, a bad date): one line per follow-up status,
    listing the series by the date each was first seen, with one example detail (07.12.2026, review lot 2). Kept
    apart: severity 3 (a delay of a year is not this week's outage), confirmed errors and known issues."""
    regroupable, groupes = cascades(al, n_series, ouvertes)
    if not groupes:
        return al
    pris = regroupable & al.check.isin(groupes)
    lignes = []
    for (c, st), g in al[pris].groupby(["check", al[pris].status if "status" in al else pd.Series("", index=al[pris].index)]):
        r = g.iloc[0].to_dict()  # a dict, not a row: a str row (pandas 3) refuses numbers and re-infers its type
        for k in ("name", "source", "models", "month", "value", "ref", "base", "part", "proposal", "proposal_method"):
            if k in r:
                r[k] = ""
        r["series"] = f"ALL: {c}"
        r["name"] = "Several inputs at once"
        r["severity"] = max(int(x) for x in g.severity)
        r["series_count"] = g.series.nunique()
        r["series_list"] = ",".join(sorted(set(g.series)))
        if "first_seen" in g:
            r["first_seen"] = min(str(x) for x in g.first_seen)
            parts = [f"since {d}: {', '.join(sorted(set(x.series)))}" for d, x in g.groupby("first_seen")]
        else:
            parts = [", ".join(sorted(set(g.series)))]
        total = int(al[pris & (al.check == c)].series.nunique())
        r["detail"] = (f"{g.series.nunique()} inputs" + (f" ({total} with this check in all)" if total != g.series.nunique() else "")
                       + f" of {n_series}: one cause for the whole database?; " + "; ".join(parts)
                       + f"; for example {g.iloc[0].series}: {str(g.iloc[0].detail)[:150]}")
        lignes.append(r)
    return pd.concat([al[~pris], pd.DataFrame(lignes)], ignore_index=True)


def nombre_de_series(al, check):
    """Series behind the lines of one check (a grouped line counts its series)."""
    x = al[al.check == check]
    if "series_count" not in x:
        return len(x)
    return int(pd.to_numeric(x.series_count, errors="coerce").fillna(1).sum())


def meme_champ(a, b):
    """Same catalogue value: equal as text, or as numbers (1 and 1.0, a file saved again by Excel), or both empty."""
    vide = lambda x: x is None or (isinstance(x, float) and np.isnan(x)) or str(x).strip() in ("", "nan", "NA")
    if vide(a) and vide(b):
        return True
    if str(a).strip() == str(b).strip():
        return True
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return False


def lire_base(fichier, usecols=None):
    """A weekly database read for the value checks: unreadable dates and duplicated dates dropped (the structure
    checks report them), values converted to numbers (text values are reported by the structure checks)."""
    d = pd.read_csv(fichier, usecols=usecols)
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    d = d.dropna(subset=["date"]).drop_duplicates("date")
    for c in d.columns:
        if c != "date" and not pd.api.types.is_numeric_dtype(d[c]):  # object (pandas 2) or str (pandas 3)
            d[c] = pd.to_numeric(d[c].astype(str).str.strip(), errors="coerce")
    return d


def lire_base_df(d):
    d = d.copy()
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    d = d.dropna(subset=["date"]).drop_duplicates("date")
    for c in d.columns:
        if c != "date" and not pd.api.types.is_numeric_dtype(d[c]):  # object (pandas 2) or str (pandas 3)
            d[c] = pd.to_numeric(d[c].astype(str).str.strip(), errors="coerce")
    return d


def derniers_mois(fichier):
    """Latest month with a value, for every series of one database file (raw)."""
    d = lire_base(fichier)
    return {v: d.loc[d[v].notna(), "date"].max() for v in d.columns if v != "date"}


def frequence_observee(x):
    """Number of values in the last 24 months of a series (about 24 if monthly, 8 if quarterly)."""
    x = x.dropna()
    return int((x.index > x.index.max() - pd.DateOffset(months=C["frequency_window_months"])).sum()) if len(x) else 0


def donnees_traitees_incompletes(d_raw, autres, series, cat, avec_tf, alerte):
    """An input missing from the adjusted or transformed database, or whose latest month there is not the raw one
    (22.12.2026): the models read the transformed file, so they would run on old data for that input. A public series
    without an adjusted version (catalogue sa = n; the pipeline adjusts these itself, the collection does not) is left
    out. Many inputs at once in one file: one line for the file."""
    raw = lire_base_df(d_raw).set_index("date")
    for nom_f, d in autres.items():
        x = lire_base_df(d).set_index("date")
        absentes, decalees = [], []
        for v in series:
            if v not in raw or not raw[v].notna().any():
                continue  # reported by the checks on the raw database
            if v not in x:
                if avec_tf or str(cat.at[v, "sa"] if v in cat.index and "sa" in cat else "").strip().lower() not in ("n", "no", "false"):
                    absentes.append(v)
                continue
            m_raw, m = raw[v].dropna().index.max(), x[v].dropna().index.max()
            if pd.isna(m):
                continue  # reported as "series empty" or "transformed data inconsistent"
            if m != m_raw:
                decalees.append((v, m, m_raw))
        lim = max(C["cascade_min_series"], C["cascade_min_share"] * len(series))
        if len(absentes) + len(decalees) >= lim:
            alerte("processed data incomplete", "ALL", f"{nom_f} database: {len(absentes)} inputs missing and "
                   f"{len(decalees)} with another latest month than the raw database (file of another week?), for example "
                   + ", ".join((absentes + [v for v, _, _ in decalees])[:5]), 3, part=nom_f)
            continue
        for v in absentes:
            alerte("processed data incomplete", v, f"missing from the {nom_f} database, present in the raw one", 3, part=nom_f)
        for v, m, m_raw in decalees:
            alerte("processed data incomplete", v, f"latest month {m:%Y-%m} in the {nom_f} database, {m_raw:%Y-%m} in the raw "
                   "one", 3, part=nom_f)


def structure(nc, cat, series, jour, veille, brut, cvs, jours, alerte, etat=ETAT, avec_tf=True, cibles=()):
    """Checks of the structure of this week's files (validation levels 0 and 1), added 03.12.2026 after the blind test.
    Each part has its own guard: a damaged file stops only the checks that need it. cibles: the targets of the models,
    checked on their values in the raw file only."""
    with garde(alerte, "ALL", "catalogue"):
        # catalogue: duplicated codes, and changes against the reference copy (etat/catalogue_reference.csv)
        brut_cat = pd.read_csv(os.path.join(nc, "nowcast_data_update/helper/catalog.csv"))
        for v in sorted(set(brut_cat.code[brut_cat.code.duplicated()])):
            alerte("duplicated catalogue code", v, f"{(brut_cat.code == v).sum()} rows in the catalogue", 1)
        ref_p = os.path.join(etat, "catalogue_reference.csv")
        champs = ["frequency", "publication_lag", "transformation", "sa", "cumulative", "units", "download_group"]
        if os.path.exists(ref_p):
            ref = pd.read_csv(ref_p).drop_duplicates("code").set_index("code")
            for v in series:
                if v not in ref.index or v not in cat.index:
                    alerte("catalogue changed", v, "series added to or removed from the catalogue", 2)
                    continue
                diff = [f"{c}: {ref.at[v, c]} -> {cat.at[v, c]}" for c in champs
                        if c in ref and c in cat and not meme_champ(ref.at[v, c], cat.at[v, c])]
                if diff:
                    alerte("catalogue changed", v, "; ".join(diff) + " (accept with --accept-catalogue)", 2)
            # a field of the reference that the catalogue no longer has (07.12.2026, review lot 2: it went unseen)
            for c in champs:
                if c in ref and c not in cat:
                    alerte("catalogue changed", "ALL", f"field {c} removed from the catalogue (accept with --accept-catalogue)", 2)
    # the three files of this week, and last week's raw file, read as they are (text), each with its own guard
    tf_p = brut[jour].replace("_database.csv", "_database_tf.csv")
    fichiers = {}
    for nom_f, chemin in [("raw", brut[jour]), ("raw last week", brut[veille]), ("seasonally adjusted", cvs[jour]),
                          ("transformed", tf_p)]:
        if not os.path.exists(chemin):
            if nom_f == "transformed" and avec_tf:
                alerte("file missing", "ALL", f"no transformed database for {jour}", 3, part=nom_f)
            continue
        try:
            d = pd.read_csv(chemin, dtype=str)  # text kept as text; empty cells and NA are missing values
            d["date"]  # a file without a date column cannot be used
            fichiers[nom_f] = d
            if nom_f != "raw last week":  # a column twice: pandas renames the second x.1, other programs may not
                with open(chemin, newline="", encoding="utf-8-sig") as g:
                    entete = next(csv.reader(g), [])
                for v in sorted({c for c in entete if entete.count(c) > 1}):
                    alerte("duplicated column", v, f"{nom_f} database: column {v} appears {entete.count(v)} times "
                           "(which one is read depends on the program)", 3, part=nom_f)
        except Exception as e:  # noqa: BLE001
            alerte("file unreadable", "ALL", f"{nom_f} database: {type(e).__name__}: {str(e)[:120]}", 3, part=nom_f)
    for nom_f in ["raw", "seasonally adjusted", "transformed"]:
        d = fichiers.get(nom_f)
        if d is None:
            continue
        dup = d.date[d.date.duplicated()]
        if len(dup):
            alerte("duplicated dates", "ALL", f"{nom_f} database: {', '.join(sorted(set(dup.astype(str)))[:5])}", 3, part=nom_f)
        illisibles = pd.to_datetime(d.date, errors="coerce", format="%Y-%m-%d").isna()
        if illisibles.any():
            alerte("unreadable dates", "ALL", f"{nom_f} database: {int(illisibles.sum())} rows, for example "
                   f"'{d.date[illisibles].iloc[0]}'", 3, part=nom_f)
    # text values and empty columns in the adjusted and transformed files too (07.12.2026, review lot 2: only the raw
    # file was checked); a series without an adjusted version is simply absent from that file
    brut_ok = lire_base_df(fichiers["raw"]).set_index("date") if "raw" in fichiers else None
    for nom_f in ["seasonally adjusted", "transformed"]:
        d = fichiers.get(nom_f)
        if d is None:
            continue
        idx = pd.to_datetime(d.date, errors="coerce")
        for v in series:
            with garde(alerte, v, f"structure ({nom_f})"):
                if v not in d:
                    continue
                col = d[v].set_axis(idx)
                texte = col[pd.to_numeric(col.astype(str).str.strip(), errors="coerce").isna() & col.notna()
                            & ~col.astype(str).str.strip().isin(["", "NA", "NaN", "nan"])]
                if len(texte):
                    alerte("non-numeric value", v, f"{nom_f} database, {texte.index[0]:%Y-%m}: '{texte.iloc[0]}'", 3,
                           part=nom_f)
                elif nom_f == "seasonally adjusted" and pd.to_numeric(col, errors="coerce").notna().sum() == 0 \
                        and brut_ok is not None and v in brut_ok \
                        and brut_ok[v].notna().any():
                    alerte("series empty", v, f"{nom_f} database: column without any value (the raw one has values)", 3,
                           part=nom_f)
    with garde(alerte, "ALL", "transformed data"):
        if "transformed" in fichiers:
            transformees_reechelonnees(fichiers["transformed"], tf_p.replace(jour, veille), series, alerte)
    with garde(alerte, "ALL", "transformation recomputed"):
        if "transformed" in fichiers and "seasonally adjusted" in fichiers:
            transformations_recalculees(fichiers["seasonally adjusted"], fichiers["transformed"], cat, series, alerte)
    with garde(alerte, "ALL", "seasonal adjustment"):
        if "raw" in fichiers and "seasonally adjusted" in fichiers and "sa" in cat:
            ajustement_perdu(fichiers["raw"], fichiers["seasonally adjusted"], cvs[veille], brut[veille], cat, series, alerte)
    with garde(alerte, "ALL", "rows lost"):
        # rows with values last week that are gone this week (a truncated file); the raw file is covered series by series
        for nom_f, ancien_p in [("seasonally adjusted", cvs[veille]), ("transformed", tf_p.replace(jour, veille))]:
            d = fichiers.get(nom_f)
            if d is None or not os.path.exists(ancien_p):
                continue
            x, y = lire_base_df(d).set_index("date"), lire_base(ancien_p).set_index("date")
            cols = [v for v in series if v in x and v in y]
            perdues = [m for m in y.index[y[cols].notna().any(axis=1)] if m not in x.index or x.loc[m, cols].isna().all()]
            if perdues:
                alerte("rows lost", "ALL", f"{nom_f} database: {len(perdues)} dates with values last week are now empty "
                       f"({perdues[0]:%Y-%m} to {perdues[-1]:%Y-%m})", 3, part=nom_f, mois=perdues[0])
    with garde(alerte, "ALL", "processed data"):
        if "raw" in fichiers:
            autres = {k: fichiers[k] for k in ("seasonally adjusted", "transformed") if k in fichiers}
            donnees_traitees_incompletes(fichiers["raw"], autres, series, cat, avec_tf, alerte)
    if "raw" in fichiers and "raw last week" in fichiers:
        d_now, d_old = fichiers["raw"], fichiers["raw last week"]
        if d_now.shape == d_old.shape and list(d_now.columns) == list(d_old.columns) and d_now.equals(d_old):
            alerte("nothing new this week", "ALL", f"raw database identical to the one of {veille}", 3, part="raw")
        n_now, n_old = lire_base_df(d_now).set_index("date"), lire_base_df(d_old).set_index("date")
        mois_base = pd.Period(jour, "M")
        for v in [*series, *cibles]:
            with garde(alerte, v, "structure"):
                if v not in n_now:
                    if v in cibles and v in n_old:  # a missing input is reported as late data
                        alerte("target missing", v, f"in the database of {veille}, not in this week's", 3,
                               mois=n_old[v].last_valid_index(), base="raw")
                    continue
                x = pd.to_numeric(n_now[v], errors="coerce")
                brut_v = d_now.set_index(pd.to_datetime(d_now.date, errors="coerce"))[v] if v in d_now else None
                texte = brut_v[pd.to_numeric(brut_v, errors="coerce").isna() & brut_v.notna()] if brut_v is not None else []
                if len(texte):
                    alerte("non-numeric value", v, f"{texte.index[0]:%Y-%m}: '{texte.iloc[0]}'", 3)
                if x.notna().sum() == 0:
                    alerte("series empty", v, "column present but without any value", 3)
                    continue
                dernier = x.dropna().index.max()
                # values of the database's own month exist (EC surveys are published at the end of the month)
                if not v.startswith("fc_") and pd.Period(dernier, "M") > mois_base:
                    alerte("value dated in the future", v, f"latest value dated {dernier:%Y-%m}, after the database date", 3)
                if v in n_old:
                    y = pd.to_numeric(n_old[v], errors="coerce").dropna()
                    if len(y):
                        if dernier < y.index.max():
                            alerte("latest month went back", v, f"{y.index.max():%Y-%m} last week, {dernier:%Y-%m} now", 2,
                                   mois=y.index.max(), valeur=y.iloc[-1], base="raw")
                        # values that existed last week inside the history and are now missing (or a cut start)
                        ancien = y[y.index <= dernier]
                        trous = [m for m in ancien.index if m not in x.index or pd.isna(x.get(m))]
                        if trous:
                            alerte("values removed from the history", v,
                                   f"{len(trous)} months that had a value last week are now empty ({trous[0]:%Y-%m} to "
                                   f"{trous[-1]:%Y-%m})", 2, mois=trous[0], valeur=ancien[trous[0]], base="raw")
                if v in cat.index:
                    n = frequence_observee(x)
                    f = str(cat.at[v, "frequency"])
                    if (f == "m" and n <= C["frequency_monthly_max_values_if_wrong"]) or (f == "q" and n >= C["frequency_quarterly_min_values_if_wrong"]):
                        alerte("frequency mismatch", v, f"catalogue says '{f}', {n} values in the last {C['frequency_window_months']} months", 2)
    # download groups: partly updated, or back to an older version
    with garde(alerte, "ALL", "download groups (partly updated)"):
        groupe_partiel(cat, series, jour, brut, jours, alerte)
    with garde(alerte, "ALL", "download groups (older version)"):
        groupe_ancien(cat, series, jour, brut, jours, alerte)


_MOIS = {}


def mois_par_semaine(brut, passe):
    """Latest month of every series in each weekly database of `passe` (past weeks kept in memory: they do not change;
    this week and last week are always read again)."""
    out = {}
    for j in passe:
        if j >= passe[-2] or brut[j] not in _MOIS:
            m = derniers_mois(brut[j])
            if j < passe[-2]:
                _MOIS[brut[j]] = m
        out[j] = m if j >= passe[-2] or brut[j] not in _MOIS else _MOIS[brut[j]]
    return out


def fin_periode(m):
    return m + pd.offsets.MonthEnd(0)


def suivante(m, trimestrielle):
    return m + pd.DateOffset(months=3 if trimestrielle else 1)


def suite_finale(x):
    """Length of the run of identical values that ends the series x (1 if the last value differs from the one before)."""
    v = x.to_numpy()
    n = 1
    while n < len(v) and v[-n - 1] == v[-1]:
        n += 1
    return n if len(v) else 0


def plus_longue_suite(x):
    """Longest run of identical consecutive values in the series x (0 if empty)."""
    v = x.to_numpy()
    if not len(v):
        return 0
    best = cur = 1
    for a, b in zip(v[:-1], v[1:]):
        cur = cur + 1 if a == b else 1
        best = max(best, cur)
    return best


def mois_par_periode(v, cat):
    """Length of one period of the series in months: 3 if quarterly in the catalogue, else 1."""
    return 3 if v in cat.index and cat.at[v, "frequency"] == "q" else 1


def semaines_historique_publications():
    """Weekly history read by the release check: release_history_weeks; with the windows in periods (variant W,
    15.12.2026), long enough for release_min_releases releases of a quarterly series."""
    n = C["release_history_weeks"]
    if C.get("windows_in_periods"):
        n = max(n, int(np.ceil(C["release_min_releases"] * 3 * 4.345)))
    return n


def delais_habituels(hist, v):
    """Days between the end of a period and the first weekly database holding it, for each new latest period of v in
    the weekly history `hist` ({week: {series: latest month}}). Only the newest period of a week counts (a catch-up
    after an outage would count old periods as very late)."""
    out, avant = [], None
    for j in sorted(hist):
        m = hist[j].get(v)
        if m is None or pd.isna(m):
            avant = None
            continue
        if avant is not None and m > avant:
            out.append((pd.Timestamp(j) - fin_periode(m)).days)
        avant = m if avant is None or m > avant else avant
    return out


def publications_en_retard(hist, jour, cat, series, calendrier=None, exclure=()):
    """Release later than usual (IN-10/IN-37, 04.12.2026). Two expectations for the next period of each series:
      - announced: a date in the release calendar (an external parameter): the period is due the day after it;
      - usual: from the series' own weekly history (2 years), the median number of days between the end of a period
        and its first weekly database, with a margin: the longest delay seen in that history, and at least 21 days.
    Returns [(series, detail, month, severity)], one per series at most: 2 when a date was announced by the publisher
    production reads (the data should be there; 1 when production reads a republisher, see config
    release_calendar_publishers), 1 for the usual delay (often the source itself is late). Forecast series (fc_*) and `exclure` are skipped."""
    out = []
    pres = hist.get(jour, {})
    tol_min, q = C["release_min_tolerance_days"], C["release_tolerance_quantile"]
    w = pd.Timestamp(jour)
    for v in series:
        if v.startswith("fc_") or v in exclure or v not in pres or pd.isna(pres.get(v)):
            continue
        dernier = pres[v]
        trim = v in cat.index and cat.at[v, "frequency"] == "q"
        prochain = suivante(dernier, trim)
        if calendrier is not None and len(calendrier):
            c = calendrier[(calendrier.code == v) & (calendrier.period > dernier)
                           & (calendrier.date + pd.Timedelta(days=C["release_calendar_grace_days"]) <= w)]
            if len(c):
                r = c.sort_values("period").iloc[-1]
                # to check only when production reads the publisher of that date; a republisher (OECD, Eurostat...)
                # comes later: for information (07.12.2026, review: 5 lines a week to check otherwise). FRED, which
                # republishes US agencies' data the same day, is mapped to those agencies in the configuration.
                # The publisher is the web site where the date was found (a news site gives "for information").
                src = str(cat.at[v, "source"]).strip().lower() if v in cat.index and "source" in cat else ""
                pub = domaine(r.get("publisher", ""))
                meme = bool(pub) and any(pub == d or pub.endswith("." + d)
                                         for d in map(domaine, C["release_calendar_publishers"].get(src, [])) if d)
                out.append((v, f"{r.period:%Y-%m} announced for {r.date:%d.%m.%Y}"
                               + (f" by {r.publisher}" if str(r.get("publisher", "")) else "")
                               + f", not in the database ({(w - r.date).days} days later)"
                               + ("" if meme else f"; production reads {src or 'another source'}, which may "
                                  "republish later"), r.period, 2 if meme else 1))
                continue
        passe_v = {j: m for j, m in hist.items() if j < jour}
        tol_v = tol_min
        if C.get("windows_in_periods"):  # variant W (15.12.2026): a margin in periods of the series; a quarterly
            # series learns from its last release_min_releases releases (the longer history), a monthly one from the
            # release_history_weeks before, as without W (independent review of 15.12.2026)
            tol_v = C["release_min_tolerance_periods"] * 30 * (3 if trim else 1)
            if not trim:
                garde_j = sorted(hist)[-(C["release_history_weeks"] + 1):]
                passe_v = {j: m for j, m in passe_v.items() if j in set(garde_j)}
        d = delais_habituels(passe_v, v)
        if C.get("windows_in_periods") and trim:
            d = d[-C["release_min_releases"]:]
        if len(d) < C["release_min_observations"]:
            continue
        med = float(np.median(d))
        marge = max(tol_v, float(np.quantile(d, q)) - med)
        attendu = fin_periode(prochain) + pd.Timedelta(days=med)
        if w > attendu + pd.Timedelta(days=marge):
            out.append((v, f"{prochain:%Y-%m} not in the database: it usually arrives {med:.0f} days after the end of "
                           f"the period (expected by {attendu + pd.Timedelta(days=marge):%d.%m.%Y}); "
                           f"{(w - attendu).days} days later than usual", prochain, 1))
    return out


def poids_series(sortie, series, jour, jours_valides=None):
    """Weight of each input (IN-29, 04.12.2026): its share of the absolute weekly news of a nowcast over the last
    `checklist_weight_weeks` weekly runs up to `jour`, the largest over the nowcasts it feeds, in %. Read from the
    model output (production) or the published contributions (public source). When there is no news yet (history older
    than the output), the file `checklist_weights_fallback` (code;weight) is used if set. Returns {code: (weight, target)}."""
    out = {}
    if sortie and os.path.exists(sortie):
        o = pd.read_csv(sortie)
        o = o[o.series.isin(series)].copy()
        o["date_forecast"] = o.date_forecast.astype(str).str[:10]
        o["value"] = pd.to_numeric(o.value.astype(str).str.strip(), errors="coerce").abs()
        o = o[(o.date_forecast <= jour) & o.value.notna()]
        if jours_valides is not None:
            o = o[o.date_forecast.isin(jours_valides)]
        dates = sorted(o.date_forecast.unique())[-C["checklist_weight_weeks"]:]
        o = o[o.date_forecast.isin(dates)]
        for t, g in o.groupby("target"):
            tot = g.value.sum()
            if tot > 0:
                for v, x in g.groupby("series").value.sum().items():
                    w = 100 * x / tot
                    if w > out.get(v, (0, ""))[0]:
                        out[v] = (w, t)
    repli = C.get("checklist_weights_fallback")
    if not out and repli and os.path.exists(repli):
        f = pd.read_csv(repli, sep=";")
        out = {r.code: (float(r.weight), "fallback") for r in f.itertuples()}
    return out


def series_du_detecteur(sa, raw, cat, series):
    """The series as the forest detector reads them: adjusted version, or raw for a series without one (judged on its
    change over 12 months). Returns (values, annuel)."""
    vals, annuel = {}, {}
    for v in series:
        if sa is not None and v in sa:
            vals[v], annuel[v] = sa[v].dropna(), False
        elif raw is not None and v in raw and v in cat.index and str(cat.at[v, "sa"]).strip().lower() in ("n", "no", "false"):
            vals[v], annuel[v] = raw[v].dropna(), True
    return vals, annuel


def foret_semaine(jour, veille, jours, brut, cvs, cat, series, etat, now, prev, annuel):
    """Isolation Forest on this week's new values (IN-41). Returns (table of this week's values with score and
    percentile, number of training values) or (None, n) when the history is too short. The signals of past weeks are
    kept in etat/signaux_foret/ (past weeks do not change; this week and last week are never stored)."""
    niveau = {v: v in cat.index and str(cat.at[v, "transformation"]).startswith("growthr") for v in series}
    gp = os.path.join(CODE, C["series_groups"]) if C.get("series_groups") else ""
    groupes = dict(pd.read_csv(gp, sep=";", dtype=str).values) if gp and os.path.exists(gp) else {}
    cache = os.path.join(etat, "signaux_foret")
    os.makedirs(cache, exist_ok=True)
    debut = (pd.Timestamp(jour) - pd.DateOffset(years=C["forest_training_years"])).strftime("%Y-%m-%d")
    passe = [j for j in jours if debut <= j < jour]
    lus, train = {}, []

    def series_de(j):
        if j not in lus:
            sa = lire_base(cvs[j]).set_index("date") if j in cvs else None
            raw = lire_base(brut[j]).set_index("date") if j in brut else None
            lus.clear() if len(lus) > 4 else None
            lus[j] = series_du_detecteur(sa, raw, cat, series)
        return lus[j]

    for j in passe:
        f = os.path.join(cache, f"{j}.csv")
        if os.path.exists(f):
            train.append(pd.read_csv(f, sep=";"))
            continue
        k = jours.index(j)
        if k == 0:
            continue
        (n_, a_), (p_, _) = series_de(j), series_de(jours[k - 1])
        x = detecteur_foret.signaux_semaine(n_, p_, niveau, a_, groupes)
        if j < veille:
            x.to_csv(f, sep=";", index=False)
        train.append(x)
    train = [t for t in train if len(t)]
    train = pd.concat(train, ignore_index=True) if train else pd.DataFrame(columns=detecteur_foret.SIGNAUX)
    x = detecteur_foret.signaux_semaine(now, prev, niveau, annuel, groupes)
    if len(train) < C["forest_min_training_values"] or not len(x):
        return None, len(train)
    x["score"], x["percentile"] = detecteur_foret.scores(train, x)
    x["most_unusual"] = detecteur_foret.explication(train, x)
    return x, len(train)


def lire_revisions_annuelles(chemin):
    """Usual annual revision months by series code (sources/revisions_annuelles.csv, learnt from the history by
    sources/apprendre_revisions_annuelles.py and read by a person): {code: {month numbers}}."""
    if not chemin or not os.path.exists(chemin):
        return {}
    r = pd.read_csv(chemin, sep=";", dtype=str, keep_default_na=False)
    out = {}
    for code, mois in zip(r.code, r.months):
        out.setdefault(code, set()).update(int(m) for m in mois.split(",") if m)
    return out


def domaine(x):
    """Host name of a URL or a bare domain, in lower case, without "www.", port or user (07.12.2026, second review)."""
    x = str(x if x is not None and not (isinstance(x, float) and np.isnan(x)) else "").strip()
    if not x:
        return ""
    try:
        h = urlsplit(x if "://" in x else "//" + x).hostname or ""
    except ValueError:
        return ""
    h = h.rstrip(".")
    return h[4:] if h.startswith("www.") else h


def lire_calendrier(chemin):
    """Release calendar keyed by series code (code;period;date), written by sources/exporter_collecte_publique.py."""
    if not chemin or not os.path.exists(chemin):
        return None
    c = pd.read_csv(chemin, sep=";", dtype=str)
    dom = c.source_url.map(domaine) if "source_url" in c else ""
    return pd.DataFrame({"code": c.code, "period": pd.to_datetime(c.period, errors="coerce"),
                         "date": pd.to_datetime(c.date, errors="coerce"), "publisher": dom}).dropna(subset=["period", "date"])


def transformees_reechelonnees(t_now, tf_old_p, series, alerte):
    """Transformed database (growth rates...) of a series multiplied by about 10, 100 or 1000 against last week."""
    if not os.path.exists(tf_old_p):
        return
    a, b = lire_base_df(t_now).set_index("date"), lire_base(tf_old_p).set_index("date")
    for v in series:
        if v not in a or v not in b:
            continue
        c = a[v].dropna().index.intersection(b[v].dropna().index)
        q = (a.loc[c, v] / b.loc[c, v])[b.loc[c, v].abs() > 1e-9]
        if (len(q) >= C["transformed_min_values"] and q.median() > 0
                and ((q / q.median() - 1).abs() < C["transformed_ratio_tolerance"]).mean() > C["transformed_ratio_share"]):
            k = np.log10(q.median())
            if abs(k) > 1 - ECHELLE and abs(k - round(k)) < ECHELLE:
                alerte("transformed data rescaled", v, f"transformed values x{q.median():.3g} against last week", 3)


TRANSFORMATIONS = {  # nowcast_data_update/src/transform_data.r, applied to the adjusted series (14.12.2026)
    "linear": lambda s, k: s / 100,
    "growthr": lambda s, k: s / s.shift(k) - 1,
    "growthr-yoy": lambda s, k: s / s.shift(12) - 1,
    "chg": lambda s, k: (s - s.shift(k)) / 100,
    "50_chg": lambda s, k: ((s / 2 + 50) - (s / 2 + 50).shift(k)) / 100,
}


def transformations_recalculees(d_sa, d_tf, cat, series, alerte):
    """IN-19 (a): the transformed database recomputed from the adjusted one with the pipeline's own formulas
    (transform_data.r, one row per month, step 3 for quarterly series); a cell that differs, or a value present on one
    side only, means the transformation did not run as written for that series."""
    sa, tf = lire_base_df(d_sa).set_index("date"), lire_base_df(d_tf).set_index("date")
    for v in series:
        if v not in sa or v not in tf or v not in cat.index or cat.at[v, "transformation"] not in TRANSFORMATIONS:
            continue
        r = TRANSFORMATIONS[cat.at[v, "transformation"]](sa[v].astype(float), 3 if cat.at[v, "frequency"] == "q" else 1)
        r, t_ = r.reindex(tf.index), tf[v]
        faux = ((r - t_).abs() > C["transformed_recompute_tolerance"] * np.maximum(1, r.abs())) | (r.notna() != t_.notna())
        faux = faux[faux].index
        if len(faux):
            alerte("transformed data inconsistent", v,
                   f"{len(faux)} months differ from {cat.at[v, 'transformation']} recomputed on the adjusted data "
                   f"({faux[0]:%Y-%m} to {faux[-1]:%Y-%m})", 2, mois=faux[-1])


def ajustement_perdu(d_raw, d_sa, sa_old_p, raw_old_p, cat, series, alerte):
    """IN-19 (b): a series the pipeline adjusts itself (catalogue sa = n) whose adjusted values became equal to the raw
    ones this week, while they differed last week: X-13 failed and the raw series was kept instead."""
    if not (os.path.exists(sa_old_p) and os.path.exists(raw_old_p)):
        return
    raw, sa = lire_base_df(d_raw).set_index("date"), lire_base_df(d_sa).set_index("date")
    raw0, sa0 = lire_base(raw_old_p).set_index("date"), lire_base(sa_old_p).set_index("date")
    egal = lambda a, b: (lambda m: m.sum() >= C["sa_min_values"] and np.isclose(a[m], b[m], rtol=1e-9).mean()
                         >= C["sa_equal_share"])(a.notna() & b.reindex(a.index).notna())
    for v in series:
        if v not in cat.index or str(cat.at[v, "sa"]).strip() != "n" or not all(v in x for x in (raw, sa, raw0, sa0)):
            continue
        if egal(sa[v], raw[v]) and not egal(sa0[v], raw0[v]):
            alerte("seasonal adjustment not applied", v, "adjusted values equal to the raw ones this week, while they "
                   "differed last week: X-13 failed and the raw series was used?", 2)


def valeur_volume_prix(d, alerte):
    """IN-27 (14.12.2026): related series agree. For each trio of config `value_volume_price` (a value in US$, its volume
    and unit value indices, possibly from other sources and frequencies), the quarterly growth of the value against that
    of volume x unit value (quarterly means); alert when the latest common quarter's gap is unusual against the past
    gaps (robust z >= related_robust_z, at least related_min_quarters quarters)."""
    d = d.set_index("date") if "date" in d else d
    for trio in C.get("value_volume_price", []):
        v, q, p = trio["value"], trio["volume"], trio["unit_value"]
        if not all(c in d for c in (v, q, p)):
            continue
        prod = (d[q] * d[p]).dropna()
        if prod.empty or d[v].dropna().empty:
            continue
        prod = prod.groupby(pd.PeriodIndex(prod.index, freq="Q")).mean()
        val = d[v].dropna().groupby(pd.PeriodIndex(d[v].dropna().index, freq="Q")).last()
        df = pd.concat([val.rename("v"), prod.rename("p")], axis=1).dropna()
        df = df[(df > 0).all(axis=1)]
        g = np.log(df).diff().dropna()
        if len(g) < C["related_min_quarters"]:
            continue
        r = g.v - g.p
        passe = r.iloc[:-1]
        mad = np.median(np.abs(passe - passe.median())) * 1.4826
        if mad == 0:
            continue
        z = (r.iloc[-1] - passe.median()) / mad
        if abs(z) >= C["related_robust_z"]:
            alerte("related series disagree", v, f"{r.index[-1]}: value {100 * g.v.iloc[-1]:+.1f}% against volume x unit "
                   f"value ({q}, {p}) {100 * g.p.iloc[-1]:+.1f}% (gap robust z {z:+.1f}, {len(passe)} past quarters)", 2,
                   mois=r.index[-1].to_timestamp())


def groupe_ancien(cat, series, jour, brut, jours, alerte, semaines=None):
    """A download group whose values went back to an older weekly version (a stale cache): identical to a database of
    2 to 8 weeks ago while different from last week's."""
    semaines = semaines or C["stale_group_max_weeks"]
    passe = [j for j in jours if j <= jour][-(semaines + 2):]
    if len(passe) < C["stale_group_min_weeks"]:
        return
    bases_ = {j: lire_base(brut[j]).set_index("date") for j in passe}
    now, veille = bases_[passe[-1]], bases_[passe[-2]]
    for g, membres in cat.groupby("download_group").groups.items():
        cols = [m for m in membres if m in now and all(m in bases_[j] for j in passe)]
        if not set(cols) & set(series):
            continue
        prendre = lambda d: d[cols].dropna(how="all").astype(float)
        x = prendre(now)
        if x.equals(prendre(veille)):
            continue
        for j in reversed(passe[:-2]):
            if x.equals(prendre(bases_[j])):
                for v in sorted(set(cols) & set(series)):
                    alerte("group back to an older version", v,
                           f"download group {g} identical to the database of {j}, not to last week's", 3)
                break


def groupe_partiel(cat, series, jour, brut, jours, alerte, semaines=None):
    semaines = semaines or C["group_history_weeks"]
    passe = [j for j in jours if j <= jour][-(semaines + 2):]
    if len(passe) < C["group_min_history_weeks"]:
        return
    mois = mois_par_semaine(brut, passe)
    maj = {j: {v for v, m in mois[j].items() if pd.notna(m) and (pd.isna(mois[i].get(v)) or m > mois[i].get(v))}
           for i, j in zip(passe[:-1], passe[1:])}
    groupes = cat.groupby("download_group").groups
    for g, membres in groupes.items():
        membres = [m for m in membres if m in mois[jour]]
        if len(membres) < C["group_min_members"]:
            continue
        cette = maj[jour] & set(membres)
        if len(cette) < C["group_share_updated"] * len(membres):  # most of the group got its new month this week
            continue
        for v in sorted(set(membres) & set(series) - cette):
            semaines_groupe = [j for j in maj if j != jour and len(maj[j] & set(membres)) >= C["group_share_updated"] * len(membres)]
            if len(semaines_groupe) < C["group_min_weeks"]:
                continue
            taux = sum(v in maj[j] for j in semaines_groupe) / len(semaines_groupe)
            if taux >= C["group_usual_corate"]:
                alerte("group partly updated", v, f"{len(cette)} of {len(membres)} series of download group {g} got a new "
                       f"month this week, not this one (it did in {taux:.0%} of such weeks)", 2)


def retard_mois(base, dernier, lag):
    if pd.isna(dernier):
        return None
    return ((pd.Period(base, "M") - 1 - lag) - pd.Period(dernier, "M")).n


NIVEAUX = {3: "To check first", 2: "To check", 1: "For information"}


def _impossible(y):
    """At or below zero, or infinite (R writes Inf; 07.12.2026, second review)."""
    return ~np.isfinite(y) | (y <= 0)


def valeurs_impossibles(x, avant, min_obs):
    """Impossible values of one series in levels (IN-15): values at or below zero in a series that has always been
    positive (or infinite). x: this week's raw values, avant: last week's (both without NaN). Returns [(month, value, number of
    values of the history, reference value, value last week if revised else None)]. Shared with the replay
    evaluation/rejeu_valeur_impossible.py.
    - new months, judged against last week's history (06.12.2026: so that the second of two new zeros is flagged too);
      a series empty or short last week: only its months after last week's last month (its last 12 months when it was
      empty), against this week's history without its new values at or below zero, so that a series coming back with
      its whole history is not judged on its past;
    - revised months (06.12.2026, blind case: a month already published revised to the sentinel -999): a value that
      was positive last week and is at or below zero now, in a series whose values were all positive last week."""
    out = []
    nouveaux = x.index.difference(avant.index)
    for m in nouveaux:
        h = avant[avant.index < m]
        if len(h) < min_obs:
            depuis = avant.index.max() if len(avant) else x.index.max() - pd.DateOffset(months=12)
            if m <= depuis:
                continue
            h = x[(x.index < m) & ~(x.index.isin(nouveaux) & _impossible(x))]
        if _impossible(x[m]) and len(h) >= min_obs and (h[np.isfinite(h)] > 0).all():
            out.append((m, x[m], len(h), h.iloc[-1], None))
    # "always positive" judged on the finite values: an old Inf, already flagged, does not blind the check (07.12.2026,
    # third review); a month is revised only if last week's value was finite and positive (an unchanged Inf is not)
    if len(avant) >= min_obs and (avant[np.isfinite(avant)] > 0).all():
        for m in x.index.intersection(avant.index):
            if _impossible(x[m]) and not _impossible(avant[m]):
                out.append((m, x[m], len(avant), avant[m], avant[m]))
    return out


def ajouter_propositions(al, cat, semaine, public=None):
    """Correction proposals (propositions.py, GSDEM treatment kept as a proposal): for each alert on a value, the
    value a person could use instead, the method, how far the method can be trusted and the gap between the flagged
    value and the proposal in typical changes of the series. Nothing is replaced: works on a copy of the alerts.
    semaine: {"sa": (this week, last week), "raw": (this week, last week)}, DataFrames indexed by date (or None).
    public: (raw public database of the same Tuesday, {code: match}) for production; its value is used only for the
    same source and code, and only for a raw value or a series whose raw and adjusted values are the same (24 months)."""
    al = al.copy()
    for c in ["proposal", "proposal_method", "proposal_confidence", "other_proposals", "proposal_base", "proposal_note"]:
        al[c] = ""
    al["proposal_gap_typical_changes"], al["source_value"] = np.nan, np.nan
    seuil = _CONFIG["comparison"]["value_gap_typical_changes"]
    for i, r in al.iterrows():
        v = r.series
        # an alert without a base (e.g. the Isolation Forest) says nothing about which values were judged: no proposal
        if r.check not in pr.ORDRE or r.get("base") not in ("sa", "raw") or not isinstance(r.month, str) \
                or len(r.month) < 7 or v not in cat.index:
            continue
        base = r.base
        now, old = semaine.get(base, (None, None))
        if now is None or v not in now:
            continue
        s, m = now[v].dropna(), pd.Timestamp(str(r.month)[:7] + "-01")
        if m not in s.index:
            continue
        try:
            signale = float(r.get("value"))
        except (TypeError, ValueError):
            signale = np.nan
        if pd.notna(signale) and not np.isclose(signale, s[m], rtol=1e-9, atol=0):
            # an alert carried over from an earlier week: the value is no longer the one flagged
            al.at[i, "proposal_note"] = f"value changed since it was flagged: now {s[m]:.6g}"
            continue
        niveau = str(cat.at[v, "transformation"]).startswith("growthr")
        annuel = base == "raw"  # a raw value is compared with the same month a year before (seasonality cancels out)
        s_prec = old[v].dropna() if old is not None and v in old else None
        src = None
        if public is not None and v in public[0] and public[1].get(v) == "same source and code":
            u = public[0][v].dropna()
            if m in u.index:
                al.at[i, "source_value"] = u[m]
                brut_now = semaine.get("raw", (None, None))[0]
                if base == "raw":
                    src = u
                elif brut_now is not None and v in brut_now:  # adjusted at the source: raw = adjusted for 24 months
                    b = brut_now[v].dropna()
                    c = s.index.intersection(b.index)
                    c = c[c > m - pd.DateOffset(months=24)]
                    if len(c) >= 12 and np.allclose(b[c], s[c]):
                        src = u
        kw = dict(annuel=annuel, s_prec=s_prec, source=src)
        check = r.check
        if check == "impossible value" and "revised from" in str(r.get("detail", "")):
            check = "impossible value (revised)"  # last week's value first: positive, and the value before the error
        tous = pr.candidates(s, m, niveau, **kw)  # all of them: the source may confirm even an "impossible" value
        cands = dict(tous)
        if check.startswith("impossible value"):  # a replacement for an impossible value is never itself impossible
            cands = {k: x for k, x in cands.items() if x > 0}
        meth, val = pr.proposer(s, m, niveau, check=check, **kw)
        if meth is not None and meth not in cands:
            meth, val = next(((k, cands[k]) for k in pr.ORDRE[check] if k in cands), (None, None))
        if check == "possible scale error" and " revised from " in str(r.get("detail", "")):
            # a revised value at the wrong scale: the value at the right scale is the alert's reference (the months of a
            # block after the first have a wrong previous month, so neither the scale rule nor the trend can give it;
            # third review of lot 2)
            try:
                bonne = float(r.get("ref"))
            except (TypeError, ValueError):
                bonne = np.nan
            if pd.notna(bonne) and bonne > 0:
                tous["scale"] = cands["scale"] = bonne
                meth, val = "scale", bonne
        # gap in typical changes between the flagged value and another value, over the series' own history
        ref = s.get(m - pd.DateOffset(months=12)) if annuel else (s[s.index < m].iloc[-1] if (s.index < m).any() else None)
        ch = pr.variation_12_mois(s, niveau) if annuel else (s.pct_change(fill_method=None) if niveau else s.diff())
        hist = ch[(ch.index < m) & (ch.index >= m - pd.DateOffset(years=C["history_years"]))].dropna()
        mad = (hist - hist.median()).abs().median() * 1.4826 if len(hist) else np.nan
        ok = ref is not None and pd.notna(ref) and pd.notna(mad) and mad > 0 and (not niveau or ref != 0)
        ecart = (lambda x: abs(s[m] - x) / (abs(ref) if niveau else 1) / mad) if ok else (lambda x: np.nan)
        # the source has the same value (within half a typical change, or identical): keep it, whatever the check
        if "source" in tous and (np.isclose(tous["source"], s[m]) or ecart(tous["source"]) <= seuil):
            meth, val, conf = "keep", s[m], "confirmed by the source"
            al.at[i, "proposal_gap_typical_changes"] = round(ecart(tous["source"]), 1)
        elif meth is None:
            continue
        else:
            conf = pr.confiance(check, meth)
            al.at[i, "proposal_gap_typical_changes"] = round(ecart(val), 1)
        if r.check == "history rescaled" and meth == "last_week" and s[m] != 0:
            al.at[i, "proposal_gap_typical_changes"] = np.nan  # a one-month gap means nothing for a whole history
            al.at[i, "proposal_note"] = f"last week's level is {val / s[m]:,.4g} times this week's, on the whole history"
        al.at[i, "proposal"] = repr(float(val))  # full precision: the corrected copy may use it
        al.at[i, "proposal_method"] = meth
        al.at[i, "proposal_confidence"] = conf
        al.at[i, "proposal_base"] = "adjusted" if base == "sa" else "raw"
        al.at[i, "other_proposals"] = ", ".join(f"{k} {x:.10g}" for k, x in cands.items() if k != meth)
    # one proposal per value: when several alerts point at the same month of the same series and base, the most
    # severe one (then the first in pr.ORDRE) carries it; the others refer to it
    avec = al[al.proposal != ""]
    if len(avec):
        rang = {c: k for k, c in enumerate(pr.ORDRE)}
        tri = avec.assign(_g=-pd.to_numeric(avec.severity, errors="coerce").fillna(0), _o=avec.check.map(rang))
        tri = tri.sort_values(["_g", "_o"])
        garde_i = tri.drop_duplicates(["series", "month", "proposal_base"]).index
        for i in avec.index.difference(garde_i):
            r = al.loc[i]
            porteur = tri[(tri.series == r.series) & (tri.month == r.month) & (tri.proposal_base == r.proposal_base)].iloc[0]
            for c in ["proposal", "proposal_method", "proposal_confidence", "other_proposals"]:
                al.at[i, c] = ""
            al.at[i, "proposal_gap_typical_changes"] = np.nan
            al.at[i, "proposal_note"] = f"see the proposal for \"{porteur.check}\""
    return al


def lisible(x):
    """A number for the report: 6 significant digits, no scientific notation for large values."""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return ""
    return "" if pd.isna(x) else (f"{x:,.0f}" if abs(x) >= 1e6 else f"{x:,.6g}")


def rapport_propositions(al, nom, echec=None):
    """Report section: the proposals, the most severe and heaviest series first."""
    if echec:
        return ["", "## Proposed values", f"- The proposals could not be computed this week: {echec}"]
    if "proposal" not in al or not (al.proposal != "").any():
        return []
    x = al[al.proposal != ""]
    x = x.assign(severity=pd.to_numeric(x.severity), w=pd.to_numeric(x.get("weight", 0), errors="coerce").fillna(0))
    x = x.sort_values(["severity", "w"], ascending=False)
    lignes = ["", "## Proposed values (a person decides; nothing is replaced)",
              "For each flagged value, a value that could be used instead, on the same base (raw or adjusted). Method: "
              "keep (the source has the same value within half a typical change), scale (undo a scale error: the only "
              "method tested against genuine errors), source (the value at the source, from the public collection), "
              "last_week (the value before this week's revision), trend (rough estimate from the series' recent "
              "changes). Gap: flagged value vs proposal (vs the source for keep), in typical changes of the series.", "",
              "| Series | Month | Check | Base | Value | Proposed | Method | Confidence | Gap | At the source |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in x.iterrows():
        gap = r.proposal_note or (f"{r.proposal_gap_typical_changes:.1f}" if pd.notna(r.proposal_gap_typical_changes) else "")
        lignes.append(f"| {nom(r.series)} ({r.series}) | {r.month} | {r.check} | {r.proposal_base} | {lisible(r.value)} | "
                      f"{lisible(r.proposal)} | {r.proposal_method} | {r.proposal_confidence}"
                      f"{' (copy: ' + r.corrected_copy + ')' if str(r.get('corrected_copy', '')) not in ('', 'nan') else ''} | {gap} | "
                      f"{lisible(r.source_value)} |")
    return lignes


def rapport_copie(journal, suffixe, echec=""):
    """Report section: what the corrected copy changed (nothing when no cell changed)."""
    if echec.startswith("switched off"):
        return ["", "## Corrected copy", f"- Not written: {echec}."]
    if echec:
        return ["", "## Corrected copy", f"- The corrected copy could not be written this week: {echec}"]
    if journal is None or not len(journal):
        return ["", "## Corrected copy", "- No automatic correction this week: no copy written."]
    n_val = journal.drop_duplicates(["series", "month"]).shape[0]
    lignes = ["", f"## Corrected copy ({n_val} value{'s' if n_val > 1 else ''}, {len(journal)} cells; the model still "
              "reads the original)",
              f"Written to rapports/corrected/ ({', '.join(sorted(journal.file.unique()))}); log: "
              f"{journal.date.iloc[0]}_corrections{suffixe}.csv. Only scale errors are undone and impossible values "
              "left empty. Whether to use the copy is a decision for a person: check these cells against the source "
              "first. The adjusted copy is approximate (seasonal factors of nearby months still carry the raw error) "
              "and the transformed file is not corrected: rerun the pipeline's adjustment on the raw copy to use it.", "",
              "| Series | Month | Check | File | Action | Original | Corrected |", "|---|---|---|---|---|---|---|"]
    lignes += [f"| {r.series} | {r.month} | {r.check} | {r.file} | {r.action} | {r.original} | {r.corrected or '(empty)'} |"
               for _, r in journal.iterrows()]
    return lignes


def rapport_impossible(nc, jour, suffixe, raison):
    """The catalogue or the model list cannot be read: no check can run. A short report and an alerts file that say so
    (the weekly report must never be missing without a reason)."""
    os.makedirs(os.path.join(ICI, "rapports"), exist_ok=True)
    cols = COLONNES_ALERTES
    al = pd.DataFrame([{"date": jour, "check": "file unreadable", "series": "ALL", "name": "whole database",
                        "detail": f"catalogue or model list (helper/catalog.csv, update_unctad_nowcasts/parameters.csv): "
                                  f"{raison}; no check could run", "severity": 3}]).reindex(columns=cols).fillna("")
    al.to_csv(os.path.join(ICI, "rapports", f"alerts_{jour}{suffixe}.csv"), sep=";", index=False)
    lignes = [f"# Nowcast input checks – database of {jour}", "", "## To check first", "",
              f"- **No check could run**: the catalogue or the model list could not be read ({raison}).",
              f"- Folder: {nc}"]
    with open(os.path.join(ICI, "rapports", f"check_{jour}{suffixe}.md"), "w") as f:
        f.write("\n".join(lignes) + "\n")
    print("\n".join(lignes))


def par_serie(al):
    """One line per series: all its alerts together, ranked by the most severe one, then by the weight of the series
    in the nowcasts (likely impact, IN-29)."""
    al = al.assign(name=al["name"].fillna("") if "name" in al else "", models=al["models"].fillna("") if "models" in al else "",
                   weight=pd.to_numeric(al["weight"], errors="coerce").fillna(0) if "weight" in al else 0.0)
    return (al.groupby(["series", "name", "models"])
            .agg(severity=("severity", "max"), checks=("check", lambda x: ", ".join(dict.fromkeys(x))),
                 detail=("detail", lambda x: "; ".join(dict.fromkeys(x))),
                 since=("first_seen", "min") if "first_seen" in al else ("series", "first"), weight=("weight", "max"))
            .reset_index().sort_values(["severity", "weight", "series"], ascending=[False, False, True]))


def rapport_simple(al):
    lignes = []
    if not len(al):
        return lignes
    p = par_serie(al)
    for gr, titre in NIVEAUX.items():
        sub = p[p.severity == gr]
        if len(sub):
            lignes += ["", f"## {titre}", "", "| Series | Models | Checks | Detail |", "|---|---|---|---|"]
            lignes += [f"| {r['name']} ({r.series}) | {r.models} | {r.checks} | {r.detail} |" for _, r in sub.iterrows()]
    return lignes


def nombre_codes(al):
    """Series behind the lines of a report, each counted once (grouped lines carry theirs in series_list)."""
    codes = set(al[~al.series.astype(str).str.startswith("ALL: ")].series)
    if "series_list" in al:
        codes |= {c for x in al.series_list.dropna() for c in str(x).split(",") if c}
    return len(codes)


def rapport_suivi(al, fermees):
    """Report in two parts (22.12.2026): what asks for something, then what is only good to know (information and known
    issues); inside each, what is new first, then what is still open. What was closed comes last."""
    lignes = []
    if len(al):
        al = al.assign(severity=pd.to_numeric(al.severity))
        agir = suivi.a_traiter(al)
        for partie, titre_p, aide_p in [
                (al[agir], "To act on", "To check or correct: new or open alerts of priority 2 or 3, and errors confirmed by the review."),
                (al[~agir], "To know", "Nothing to do: information, and known issues that have not changed.")]:
            lignes += ["", f"## {titre_p} ({nombre_codes(partie)} series)", aide_p if len(partie) else "Nothing this week."]
            for statut, titre, aide in [
                    ("new", "New this week", ""),
                    ("confirmed error", "Confirmed by the review, not resolved yet", ""),
                    ("ongoing", "Still open", "Raised in an earlier week and not resolved."),
                    ("known issue", "Known issues (review log)", "Still present, already reviewed.")]:
                sub = partie[partie.status == statut]
                if not len(sub):
                    continue
                lignes += ["", f"### {titre} ({nombre_codes(sub)} series)"] + ([aide] if aide else [])
                lignes += ["", "| Priority | Series | Checks | Since | Detail |", "|---|---|---|---|---|"]
                lignes += [f"| {NIVEAUX[int(r.severity)]} | {r['name']} ({r.series}) | {r.checks} | {r.since} | {r.detail} |"
                           for _, r in par_serie(sub).iterrows()]
    if len(fermees):
        n_f = int(pd.to_numeric(fermees.series_count, errors="coerce").fillna(1).sum()) if "series_count" in fermees else len(fermees)
        lignes += ["", f"## Resolved or closed since the last run ({n_f} alerts)", "",
                   "| Series | Check | Since | Status |", "|---|---|---|---|"]
        lignes += [f"| {r.series}{' (' + str(r.series_list).replace(',', ', ') + ')' if str(r.get('series_list', '')) not in ('', 'nan') else ''}"
                   f" | {r.check} | {r.first_seen} | {r.status} |" for _, r in fermees.iterrows()]
    return lignes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="production", choices=sorted(SOURCES),
                    help="data to check (config_controles.json, 'sources'); default: the production pipeline")
    ap.add_argument("--nowcasts", help="folder of the source (default: the one in config_controles.json)")
    ap.add_argument("--date", help="weekly database to check, YYYY-MM-DD (default: latest)")
    ap.add_argument("--accept-catalogue", action="store_true", help="the current catalogue becomes the reference")
    ap.add_argument("--suivi", action="store_true", help="follow alerts across weeks even with --date (default: only on the latest data)")
    ap.add_argument("--suivi-dir", help="folder of the follow-up state (default: etat/, or etat/<source>/; tests use a temporary one)")
    ap.add_argument("--journal", default=JOURNAL, help="review log (journal_revue.csv)")
    ap.add_argument("--today", help="date of the run, YYYY-MM-DD (default: today; tests set it)")
    a = ap.parse_args()
    src = SOURCES[a.source]
    production = a.source == "production"
    etat = ETAT if production else os.path.join(ETAT, a.source)  # reference copies of each source kept apart
    a.nowcasts = a.nowcasts or os.path.normpath(os.path.join(ICI, src["folder"]))
    a.suivi_dir = a.suivi_dir or etat
    suffixe = "" if production else f"_{a.source}"  # production report names unchanged
    ref_p = os.path.join(etat, "catalogue_reference.csv")
    if a.date:
        a.date = date.fromisoformat(a.date).isoformat()  # fails clearly on a malformed date
    nc = a.nowcasts
    brut, cvs = bases(nc, ""), bases(nc, "_sa")
    jours = sorted(d for d in brut if d in cvs and (a.date is None or d <= a.date))
    if len(jours) < 2:
        sys.exit(f"Need at least two weekly databases on or before {a.date}; found {len(jours)}.")
    jour, veille = jours[-1], jours[-2]
    # the catalogue and the model list: without them no check can run; a damaged file gives a short report that says
    # so, never a crash without a report (07.12.2026, review: OPS-11)
    try:
        cat, modeles = lire(nc)
        if not modeles:
            raise ValueError("no model input listed in update_unctad_nowcasts/parameters.csv")
    except Exception as e:  # noqa: BLE001
        rapport_impossible(nc, a.date or jour, suffixe, f"{type(e).__name__}: {str(e)[:200]}")
        return
    series = sorted(modeles)
    cibles = lire_cibles(nc, series)
    reference_refaite = False
    if a.accept_catalogue or not os.path.exists(ref_p):
        os.makedirs(os.path.dirname(ref_p), exist_ok=True)
        pd.read_csv(os.path.join(a.nowcasts, "nowcast_data_update/helper/catalog.csv")).to_csv(ref_p, index=False)
        reference_refaite = not a.accept_catalogue
        print(f"Catalogue reference written: {ref_p}")
    nom = lambda v: cat.at[v, "name"] if v in cat.index else ("whole database" if v == "ALL" else v)
    alertes = []
    roles = {**{v: ["target"] for v in cibles}, **modeles}  # column "models": the nowcasts an input feeds, or "target"

    def alerte(check, v, detail, gravite, mois=None, valeur=None, base="", part="", ref=None):
        num = lambda x: f"{float(x):.10g}" if x is not None and pd.notna(x) else ""
        alertes.append({"date": jour, "check": check, "series": v, "name": nom(v),
                        "source": cat.at[v, "source"] if v in cat.index else "",
                        "models": "+".join(roles.get(v, [])), "detail": detail, "severity": gravite,
                        "month": f"{mois:%Y-%m}" if mois is not None else "", "value": num(valeur), "base": base,
                        "part": part, "ref": num(ref)})

    if a.date and jour != a.date:  # never check another week silently
        print(f"No database dated {a.date}: using the latest one before it, {jour}.")
        alerte("database missing", "ALL", f"no weekly database dated {a.date}; checked the previous one ({jour})", 3)
    # a week is missing between the two databases compared: what arrived in it is judged now, two weeks at once
    ecart = (date.fromisoformat(jour) - date.fromisoformat(veille)).days
    if ecart > C["max_days_between_databases"]:
        alerte("database missing", "ALL", f"no database between {veille} and {jour} ({ecart} days): the changes of "
               "several weeks are compared at once", 2, part="gap")
    # files of a later week than the one checked: that week is incomplete (raw or adjusted file missing)
    sortie_dir = os.path.join(nc, "nowcast_data_update/output")
    dates_fichiers = {f[:10] for f in os.listdir(sortie_dir) if f[:2] == "20" and ("_database" in f or f.endswith("_log.csv"))}
    plus_tard = sorted(x for x in dates_fichiers if x > jour and (a.date is None or x <= a.date))
    if plus_tard:
        alerte("database incomplete", "ALL", f"files dated {plus_tard[-1]} exist but not its raw and adjusted databases; "
               f"checked {jour}", 3, part=plus_tard[-1])
    if not a.date:  # on the latest data: has the weekly update run at all?
        aujourd_hui = date.fromisoformat(a.today) if a.today else date.today()
        age = (aujourd_hui - date.fromisoformat(jour)).days
        if age > C["max_days_without_database"]:
            alerte("no new database", "ALL", f"latest weekly database is {jour}, {age} days old", 3)
    structure(nc, cat, series, jour, veille, brut, cvs, jours, alerte, etat, src.get("transformed_file", True),
              cibles)

    # 1. download failures
    log = os.path.join(nc, f"nowcast_data_update/output/{jour}_log.csv")
    n_echecs = None
    with garde(alerte, "ALL", "download log"):
        if os.path.exists(log):
            lg = pd.read_csv(log)
            echecs = lg[~lg.status.astype(str).str.startswith("Took")]
            n_echecs = len(echecs)
            # a log copied from an earlier week: its "Took ... on YYYY-MM-DD" dates are not this week's
            dates_log = pd.to_datetime(lg.status.astype(str).str.extract(r"on (\d{4}-\d{2}-\d{2})")[0], errors="coerce")
            if dates_log.notna().any() and (pd.Timestamp(jour) - dates_log.max()).days > C["log_max_age_days"]:
                alerte("log not from this week", "ALL", f"latest download in the log dated {dates_log.max():%Y-%m-%d}", 3)
            statut_log = dict(zip(echecs.code, echecs.status.astype(str)))
            for v in sorted(set(echecs.code) & set(series)):
                alerte("download failure", v, f"not downloaded in this week's update (log: {statut_log.get(v, '')[:100]})", 2)
            for v in sorted(set(series) - set(lg.code)):
                alerte("missing from the log", v, "the series has no row in this week's download log", 2)
        else:
            alerte("log missing", "ALL", f"no download log for {jour}", 3, part="log")

    # 2. late data, with the date the delay started
    d_now = None
    with garde(alerte, "ALL", "reading the raw database"):
        d_now = lire_base(brut[jour])
    for v in series if d_now is not None else []:
        with garde(alerte, v, "late data"):
            if v not in d_now:
                alerte("late data", v, "series missing from the database", 3); continue
            if v not in cat.index:
                continue  # reported as "catalogue changed"
            dern = d_now.loc[d_now[v].notna(), "date"].max()
            lim = SEUIL_RETARD + (C["late_extra_months_quarterly"] if cat.at[v, "frequency"] == "q" else 0)
            if C.get("windows_in_periods"):  # variant W (15.12.2026): late_periods periods of the series
                lim = int(round(C["late_periods"] * mois_par_periode(v, cat)))
            r = retard_mois(jour, dern, int(cat.at[v, "publication_lag"]))
            if r is not None and r >= lim:
                debut = jour  # first database of the current delay, looking back week by week
                for j in reversed(jours[:-1]):
                    dj = lire_base(brut[j], usecols=lambda c: c in ("date", v))
                    if v not in dj:
                        break
                    rj = retard_mois(j, dj.loc[dj[v].notna(), "date"].max(), int(cat.at[v, "publication_lag"]))
                    if rj is None or rj < lim:
                        break
                    debut = j
                alerte("late data", v, f"latest month {dern:%Y-%m}, {r} months behind its usual lag; late since {debut}",
                       3 if r >= C["late_months_to_check_first"] else 2)
                # IN-06 (14.12.2026): a year or more behind, the producer has probably stopped the series (OECD retail
                # value indices, euro area 19 services): a question for the source or the backup, not a download issue
                if r >= C["discontinued_months"]:
                    alerte("probably discontinued", v, f"{r} months behind its usual lag (latest month {dern:%Y-%m}): "
                           "has the producer stopped this series? Check the source, or a backup source", 3)

    with garde(alerte, "ALL", "related series"):
        if d_now is not None:
            valeur_volume_prix(d_now, alerte)

    # 2c. impossible value (IN-15, 04.12.2026; revised values since 06.12.2026): a new or revised value at or below zero
    # in a series in levels that has always been positive
    # (indices, exports, arrivals). On the raw database, so it also covers series without an adjusted version.
    with garde(alerte, "ALL", "impossible values"):
        r_now = r_old = None
        if d_now is not None:
            r_now, r_old = d_now.set_index("date"), lire_base(brut[veille]).set_index("date")
    for v in [*series, *cibles] if r_now is not None else []:
        # series in levels only (06.12.2026, review): growth rates, balances and flows can be negative
        if v not in r_now or v.startswith("fc_") or not (
                v in cat.index and str(cat.at[v, "transformation"]).startswith("growthr")):
            continue
        with garde(alerte, v, "impossible values"):  # one series failing never stops the check for the others
            x = r_now[v].dropna()
            avant = r_old[v].dropna() if v in r_old else pd.Series(dtype=float, index=pd.DatetimeIndex([]))
            trouves = valeurs_impossibles(x, avant, C["min_observations"])
            revises = [z for z in trouves if z[4] is not None]
            if len(revises) > C["impossible_revised_max_months"] and \
                    len(revises) >= C["impossible_revised_min_share"] * len(avant):
                # many months revised at or below zero at once: a rescaled history, not single bad values; one
                # alert without a month (no proposal, nothing in the corrected copy): a decision for a person
                trouves = []  # the new months of the series are part of the same change
                alerte("impossible value", v, f"{len(revises)} past months revised to zero or below at once "
                       f"({revises[0][0]:%Y-%m} to {revises[-1][0]:%Y-%m}): whole history rescaled or shifted? "
                       "Check the source before anything else", 3, base="raw")
            for m, val, n, ref, revise in trouves:
                alerte("impossible value", v, f"{m:%Y-%m}: {val:.6g}"
                       + (f", revised from {revise:.6g}" if revise is not None else "")
                       + f", while the series has always been positive ({n} values)", 3, mois=m, valeur=val,
                       base="raw", ref=ref)

    # 2b. release later than usual, or after the date announced in the release calendar (04.12.2026)
    with garde(alerte, "ALL", "release dates"):
        en_retard = {x["series"] for x in alertes if x["check"] == "late data"}
        passe = [j for j in jours if j <= jour][-(semaines_historique_publications() + 1):]
        hist = mois_par_semaine(brut, passe) if len(passe) >= 2 else {}
        calendrier = lire_calendrier(os.path.join(CODE, C["release_calendar"]) if C.get("release_calendar") else None)
        for v, detail, mois, gravite in publications_en_retard(hist, jour, cat, series, calendrier, en_retard):
            alerte("release later than usual", v, detail, gravite, mois=mois)

    # 3. silent in the nowcasts
    out = os.path.join(nc, "update_unctad_nowcasts/output/nowcast_data_output.csv")
    with garde(alerte, "ALL", "silent series"):
        if os.path.exists(out):
            o = pd.read_csv(out, parse_dates=["date_forecast"])
            o["value"] = pd.to_numeric(o.value.astype(str).str.strip(), errors="coerce")
            # only real weekly release dates
            sem = sorted(d for d in o.date_forecast[o.date_forecast <= jour].unique() if pd.Timestamp(d).strftime("%Y-%m-%d") in brut)
            o = o[o.date_forecast.isin(sem)]
            nz = o[(o.value.abs() > 1e-9) & o.series.isin(series)].groupby("series").date_forecast.max()
            for v in series:
                with garde(alerte, v, "silent series"):
                    trim = v in cat.index and cat.at[v, "frequency"] == "q"
                    lim = C["silent_weeks_quarterly"] if trim else C["silent_weeks_monthly"]
                    if C.get("windows_in_periods"):  # variant W (15.12.2026)
                        lim = int(np.ceil(C["silent_periods"] * (3 if trim else 1) * 4.345))
                    derniere = nz.get(v)
                    n = ((pd.Timestamp(jour) - pd.Timestamp(derniere)).days // 7 if derniere is not None
                         else (pd.Timestamp(jour) - pd.Timestamp(sem[0])).days // 7)
                    if n >= lim:
                        alerte("silent in the nowcasts", v, f"no news for {n} weeks"
                               + (f" (last {pd.Timestamp(derniere):%Y-%m-%d})" if derniere is not None else ""), 2)

    revisions_annuelles = {}
    with garde(alerte, "ALL", "annual revision months"):
        revisions_annuelles = lire_revisions_annuelles(os.path.join(CODE, C["revision_calendar"]) if C.get("revision_calendar") else None)
    # weights of the inputs in the nowcasts, to rank the alerts and the checking list by likely impact (IN-29)
    poids = {}
    with garde(alerte, "ALL", "weights of the inputs"):
        poids = poids_series(out, series, jour, set(brut))
    inhabituels = []  # every new value and revised history of the week, whatever the threshold (checking list, IN-39)

    # 4-5. unusual new values and large revisions (seasonally adjusted databases)
    b_now = s_now = s_old = None
    with garde(alerte, "ALL", "reading the adjusted databases"):
        b_now = d_now.set_index("date") if d_now is not None else pd.DataFrame()  # raw, for repeated values
        s_now = lire_base(cvs[jour]).set_index("date")
        s_old = lire_base(cvs[veille]).set_index("date")
    r_veille = None
    for v in [*series, *cibles] if s_now is not None else []:
        with garde(alerte, v, "unusual values and revisions"):
            # a series without an adjusted version (public series not adjusted at the source, 04.12.2026) is judged
            # on the raw database, on its change over 12 months (seasonality cancels out without estimating it)
            annuel = v not in s_now and v in b_now and v in cat.index and \
                str(cat.at[v, "sa"]).strip().lower() in ("n", "no", "false")
            if v not in s_now and not annuel:
                continue
            base_v = "raw" if annuel else "sa"
            if annuel:
                if r_veille is None:
                    r_veille = lire_base(brut[veille]).set_index("date")
                s, p = b_now[v].dropna(), r_veille[v].dropna() if v in r_veille else pd.Series(dtype=float)
            else:
                s, p = s_now[v].dropna(), s_old[v].dropna() if v in s_old else pd.Series(dtype=float)
            if len(s) < C["min_observations"]:
                continue
            niveau = v in cat.index and str(cat.at[v, "transformation"]).startswith("growthr")
            ch = s.pct_change(fill_method=None) if niveau else s.diff()
            if annuel:
                il_y_a_un_an = pd.Series(s.reindex(s.index - pd.DateOffset(months=12)).values, index=s.index)
                ch = (s / il_y_a_un_an - 1) if niveau else (s - il_y_a_un_an)
            sur = " over 12 months" if annuel else ""
            nouveaux = s.index.difference(p.index)  # every month that is new this week (several can arrive at once)
            if not len(p):  # series empty or absent last week: judge its latest month against its own history
                nouveaux = s.index[-1:]
            else:  # months before last week's last month that were missing (a series back with its whole history, a
                # filled hole) are history, not new values (07.12.2026, review lot 2); shown once, to check
                ajoutes = nouveaux[nouveaux <= p.index.max()]
                if len(ajoutes):
                    alerte("values added to the history", v, f"{len(ajoutes)} month(s) without a value last week now have "
                           f"one ({ajoutes.min():%Y-%m} to {ajoutes.max():%Y-%m})", 2, mois=ajoutes.min(),
                           valeur=s[ajoutes.min()], base=base_v)
                    for m_a in ajoutes if niveau else []:  # an added value at the wrong scale is labelled too
                        ratio_a, _k, ech_a = pr.rapport_echelle(s, m_a)
                        if ech_a:
                            p_a = s[s.index < m_a]
                            alerte("possible scale error", v, f"{m_a:%Y-%m} (added to the history): level x{ratio_a:.3g} "
                                   "vs previous month (and vs the median of the 12 months before)", 3, mois=m_a,
                                   valeur=s[m_a], base=base_v, ref=p_a.iloc[-1] if len(p_a) else None)
                nouveaux = nouveaux[nouveaux > p.index.max()]
            if v in b_now and len(p) and s.index[-1] in p.index and s.iloc[-1] != p.get(s.index[-1]):
                rv = b_now[v].dropna()  # latest month revised this week: only the repeated-value rule applies to it
                rp = rv[rv.index < s.index[-1]]
                if (s.index[-1] in rv.index and len(rp) >= C["min_observations"] and rv[s.index[-1]] == rp.iloc[-1]
                        and (rp.diff() == 0).mean() < C["repeat_max_rate"]):
                    alerte("repeated value", v, f"{s.index[-1]:%Y-%m} revised to the value of the previous month ({rv[s.index[-1]]:.6g})", 2,
                           mois=s.index[-1], valeur=rv[s.index[-1]], base="raw")
            premier = nouveaux.min() if len(nouveaux) else s.index[-1]
            hist = ch[(ch.index < premier) & (ch.index >= premier - pd.DateOffset(years=C["history_years"]))].dropna()
            mad = (hist - hist.median()).abs().median() * 1.4826
            for nouv in nouveaux:
                if mad <= 0 or pd.isna(ch.get(nouv)):
                    continue
                note_ref = ""
                if niveau and not annuel:  # previous month itself out of line: change measured from the reference
                    prec_ = s[s.index < nouv]
                    ref_c = pr.reference_echelle(s, nouv)
                    if len(prec_) and ref_c is not None and ref_c != prec_.iloc[-1] and ref_c != 0:
                        ch[nouv] = s[nouv] / ref_c - 1
                        note_ref = " (the previous month is itself out of line: change from the median of the 12 before it)"
                z = (ch[nouv] - hist.median()) / mad
                inhabituels.append({"series": v, "item": f"new value {nouv:%Y-%m}", "month": f"{nouv:%Y-%m}",
                                    "size": abs(z), "detail": f"change{sur} {ch[nouv]:+.3g}, robust z {z:+.1f}{note_ref}"})
                prec = s[s.index < nouv]
                # scale error: ratio to the previous month within the series' own tolerance of a power of 10 (floor
                # 0.05), confirmed against the median of the 12 months before (07.12.2026, review: the correct month
                # after a scale error was taken for one, and a genuine fall of 88% for a /10 error). A genuine fall of
                # 89-91% in a calm series is still labelled; the corrected copy then leaves it (propositions.echelle_sure)
                ratio, _k, echelle = pr.rapport_echelle(s, nouv) if niveau else (np.nan, 0, False)
                if echelle:  # reference for the follow-up: the value at the right scale
                    alerte("possible scale error", v, f"{nouv:%Y-%m}: level x{ratio:.3g} vs previous month "
                           "(and vs the median of the 12 months before)", 3,
                           mois=nouv, valeur=s[nouv], base=base_v, ref=s[nouv] / 10 ** _k)
                elif abs(z) >= Z:
                    alerte("unusual new value", v, f"{nouv:%Y-%m}: change{sur} {ch[nouv]:+.3g}, robust z {z:+.1f}{note_ref}", 2,
                           mois=nouv, valeur=s[nouv], base=base_v, ref=prec.iloc[-1] if len(prec) else None)
                # repeated value: same raw value as the previous month, for a series that almost never repeats (< 2%)
                if v in b_now:
                    r = b_now[v].dropna()
                    rp = r[r.index < nouv]
                    repete = False
                    if (nouv in r.index and len(rp) >= C["min_observations"] and r[nouv] == rp.iloc[-1]
                            and (rp.diff() == 0).mean() < C["repeat_max_rate"]):
                        alerte("repeated value", v, f"{nouv:%Y-%m}: same value as the previous month ({r[nouv]:.6g})", 2,
                               mois=nouv, valeur=r[nouv], base="raw")
                        repete = True
                    # basic checks added on 15.12.2026, off until decided
                    if nouv in r.index and (C.get("unusual_zero") or C.get("long_repeat")):
                        h10 = rp[rp.index >= nouv - pd.DateOffset(years=C["history_years"])]
                        if (C.get("unusual_zero") and not niveau and r[nouv] == 0 and len(h10) >= C["min_observations"]
                                and not (h10 == 0).any()):
                            alerte("unusual zero", v, f"{nouv:%Y-%m}: exactly 0, no 0 in the {len(h10)} values of the "
                                   f"{C['history_years']} years before", 2, mois=nouv, valeur=r[nouv], base="raw")
                        if C.get("long_repeat") and not repete and len(h10) >= C["min_observations"]:
                            n_run = suite_finale(r[r.index <= nouv])
                            debut_run = r[r.index <= nouv].index[-n_run]
                            n_max = plus_longue_suite(h10[h10.index < debut_run])
                            if n_run >= 2 and n_run > n_max:
                                alerte("long repeat", v, f"{nouv:%Y-%m}: {n_run} identical values in a row ({r[nouv]:.6g}), "
                                       f"longest run in the {C['history_years']} years before: {n_max}", 2, mois=nouv,
                                       valeur=r[nouv], base="raw")
            # revision that reverses the direction of a recent change (pre-project: an abnormal revision is much larger
            # than usual OR changes sign), both changes of at least one typical change, last 24 months (04.12.2026)
            if len(p) and mad > 0:
                cp = p.pct_change(fill_method=None) if niveau else p.diff()
                if annuel:
                    ia = pd.Series(p.reindex(p.index - pd.DateOffset(months=12)).values, index=p.index)
                    cp = (p / ia - 1) if niveau else (p - ia)
                lim = C["sign_reversal_min_typical_changes"] * mad
                rec = ch.index.intersection(cp.index)
                rec = rec[rec > s.index.max() - pd.DateOffset(months=C["sign_reversal_months"])]
                for m in rec:
                    a_, b_ = cp.get(m), ch.get(m)
                    if pd.notna(a_) and pd.notna(b_) and np.sign(a_) != np.sign(b_) and min(abs(a_), abs(b_)) >= lim:
                        alerte("sign of change reversed", v, f"{m:%Y-%m}: change{sur} {a_:+.3g} last week, {b_:+.3g} now "
                               f"({abs(b_ - a_) / mad:.1f} typical changes)", 1, mois=m, valeur=s.get(m), base=base_v)
            commun = s.index.intersection(p.index)
            if len(commun) and mad > 0:
                ecart = (s[commun] / p[commun] - 1) if niveau else (s[commun] - p[commun])
                gros = ecart[ecart.abs() > REV * mad]
                plus = ecart.abs().idxmax() if len(ecart.dropna()) else None
                if plus is not None and abs(ecart[plus]) > 0:
                    inhabituels.append({"series": v, "item": f"revisions ({int((ecart.abs() > 1e-12).sum())} values)",
                                        "month": f"{plus:%Y-%m}", "size": abs(ecart[plus]) / mad,
                                        "detail": f"largest {plus:%Y-%m}: {ecart[plus]:+.3g}"})
                # balances: the whole history multiplied by one factor, judged even when no single value moved by
                # more than REV typical changes (a noisy balance x10: its typical change is measured on the new values;
                # 07.12.2026, review lot 2)
                facteur_bal = False
                if not niveau:
                    q = (s[commun] / p[commun])[p[commun].abs() > 1e-9]
                    facteur_bal = bool(len(q) >= C["balance_factor_min_values"] and abs(q.median() - 1) > C["balance_factor_min_change"]
                                       and ((q / q.median() - 1).abs() < C["balance_factor_tolerance"]).mean() > C["balance_factor_share"])
                if len(gros) or facteur_bal:
                    m = (gros if len(gros) else ecart).abs().idxmax()
                    part = len(gros) / len(commun)
                    rapport = (s[commun] / p[commun]).median() if niveau else np.nan
                    rebase = facteur_bal or part > C["rescaled_share_of_history"] or (pd.notna(rapport) and rapport > 0 and
                                            any(abs(np.log10(rapport) - k) < ECHELLE for k in (1, 2, 3, -1, -2, -3)))
                    # in the series' usual annual revision month, a whole-history revision is the annual revision or
                    # re-referencing of the source (IN-38, 04.12.2026): for information only. A real rescaling error
                    # in that month would also be shown that way: the file holds only well-established months.
                    # not when the whole history moved by a power of 10: a unit change is never an annual revision
                    # (07.12.2026, review lot 2)
                    facteur = rapport if niveau else ((s[commun] / p[commun])[p[commun].abs() > 1e-9].median()
                                                      if (p[commun].abs() > 1e-9).any() else np.nan)
                    puissance10 = pd.notna(facteur) and facteur > 0 and any(
                        abs(np.log10(facteur) - k) < ECHELLE for k in (1, 2, 3, -1, -2, -3))
                    annuelle = rebase and not puissance10 and pd.Timestamp(jour).month in revisions_annuelles.get(v, set())
                    if annuelle:
                        alerte("annual revision", v, f"{max(len(gros), int((ecart.abs() > 1e-12).sum()) if facteur_bal else 0)} "
                               f"of {len(commun)} past values revised, largest "
                               f"{m:%Y-%m}: {ecart[m]:+.3g} ({abs(ecart[m]) / mad:.0f} typical changes); usual annual "
                               f"revision month for this series (sources/revisions_annuelles.csv)", 1, mois=m,
                               valeur=s[m], base=base_v)
                    else:
                        echelle_rev = []
                        if niveau and not rebase:
                            # a past month revised to about x10, x100, x1000 of last week's value: a scale error
                            # (severity 3), not a large revision for information (07.12.2026, review lot 2)
                            k_prec = {}
                            for m_r in sorted(gros.index):
                                r_r = s[m_r] / p[m_r] if p[m_r] != 0 else np.nan
                                if pd.notna(r_r) and r_r > 0 and np.isfinite(r_r):
                                    k_r = int(round(np.log10(r_r)))
                                    if k_r == 0 or abs(np.log10(r_r) - k_r) >= ECHELLE:
                                        continue
                                    # and wrong against its own neighbours: the correction of an earlier scale error
                                    # is a revision by a power of 10 too, but back in line; a month that follows a
                                    # labelled one with the same factor is the same error (a block of months)
                                    m_avant = s.index[s.index < m_r]
                                    suite = len(m_avant) and k_prec.get(m_avant[-1]) == k_r
                                    _r_e, k_e, hors_ligne = pr.rapport_echelle(s, m_r)
                                    # the previous month may itself be wrong (unrevised): also against the median of
                                    # the 12 months before (third review of lot 2)
                                    med_r = pr.mediane_avant(s, m_r)
                                    k_m = int(round(np.log10(s[m_r] / med_r))) if pd.notna(med_r) and med_r > 0 and s[m_r] > 0 else 0
                                    hors_med = k_m == k_r and abs(np.log10(s[m_r] / med_r) - k_m) < ECHELLE
                                    if not (suite or hors_ligne or hors_med):
                                        continue
                                    # not when the revised value is in line with the next month, unrevised this week
                                    # (a genuine fall, revised in, that the following months already show)
                                    m_apres = s.index[s.index > m_r]
                                    if not suite and len(m_apres) and m_apres[0] in p.index and \
                                            s[m_apres[0]] == p[m_apres[0]] and s[m_apres[0]] > 0 and \
                                            abs(np.log10(s[m_r] / s[m_apres[0]])) < ECHELLE:
                                        continue
                                    k_prec[m_r] = k_r
                                    echelle_rev.append(m_r)
                                    # reference for the follow-up: the value at the right scale against its neighbours
                                    # (last week's value may itself have been wrong)
                                    alerte("possible scale error", v, f"{m_r:%Y-%m} revised from {p[m_r]:.6g} to "
                                           f"{s[m_r]:.6g} (x{r_r:.3g})", 3, mois=m_r, valeur=s[m_r], base=base_v,
                                           ref=s[m_r] / 10 ** (k_e if hors_ligne else k_m if hors_med else k_r))
                        reste = gros.drop(echelle_rev)
                        if len(reste) or rebase:
                            m = (reste if len(reste) else gros if len(gros) else ecart.dropna()).abs().idxmax()
                            # off until decided (22.12.2026): from this size, to check and followed until the value
                            # comes back, instead of being shown one week for information
                            suivie = C.get("large_revision_followed_from")
                            suivie = not rebase and bool(suivie) and abs(ecart[m]) / mad >= suivie
                            alerte("history rescaled" if rebase else "very large revision" if suivie else "large revision", v,
                                   f"{max(len(reste), int((ecart.abs() > 1e-12).sum()) if facteur_bal else 0)} of {len(commun)} "
                                   f"past values revised, largest {m:%Y-%m}: {ecart[m]:+.3g} "
                                   f"({abs(ecart[m]) / mad:.0f} typical changes)", 3 if rebase else 2 if suivie else 1, mois=m, valeur=s[m], base=base_v,
                                   ref=p[m])

    # 8. Isolation Forest (IN-41, 04.12.2026): "shadow" = computed and written apart, no alert, until the comparison
    # with and without it decides (config forest_mode: off, shadow, alert)
    foret, note_foret = None, ""
    if C.get("forest_mode", "off") != "off" and s_now is not None:
        try:
            r_prec = lire_base(brut[veille]).set_index("date")
            now, annuel_f = series_du_detecteur(s_now, b_now, cat, series)
            prev, _ = series_du_detecteur(s_old, r_prec, cat, series)
            foret, n_train = foret_semaine(jour, veille, jours, brut, cvs, cat, series, etat, now, prev, annuel_f)
            if foret is None:
                note_foret = f"not enough history to train the forest ({n_train} values, {C['forest_min_training_values']} needed)"
            else:
                deja = {(x["series"], x["month"]) for x in alertes if x["check"] in ("unusual new value", "possible scale error")}
                foret["above_threshold"] = foret.percentile >= C["forest_threshold_percentile"]
                foret["already_flagged_by_rules"] = [(v, m) in deja for v, m in zip(foret.series, foret.month)]
                if C["forest_mode"] == "alert":
                    for _, r in foret[foret.above_threshold & ~foret.already_flagged_by_rules].iterrows():
                        alerte("unusual combination of signals", r.series, f"{r.month}: most unusual: {r.most_unusual} "
                               f"(forest percentile {r.percentile:.3f})", 2, mois=pd.Timestamp(r.month + "-01"))
        except Exception as e:  # noqa: BLE001 - in shadow mode a failure must not become an alert of the week
            if C.get("forest_mode") == "alert":
                alerte("check could not run", "forest", f"forest: {type(e).__name__}: {str(e)[:150]}", 3, part="forest")
            note_foret = f"could not run: {type(e).__name__}: {str(e)[:150]}"

    al = pd.DataFrame(alertes).sort_values(["severity", "check"], ascending=[False, True]) if alertes else pd.DataFrame(
        columns=["date", "check", "series", "name", "source", "models", "detail", "severity", "month", "value", "base"])
    # checking list (IN-39): every new value and revised history, ranked by likely impact = size (robust z or typical
    # changes, capped) x weight of the series in the nowcasts (with a floor, so that size still ranks series without news)
    liste = pd.DataFrame([x for x in inhabituels if x["series"] not in cibles],  # a target moves no nowcast this week
                         columns=["series", "item", "month", "size", "detail"])
    if len(liste):
        liste["weight"] = liste.series.map(lambda v: poids.get(v, (0, ""))[0])
        liste["nowcast"] = liste.series.map(lambda v: poids.get(v, (0, ""))[1])
        liste["score"] = liste["size"].clip(upper=C["checklist_z_cap"]) * (liste.weight + C["checklist_weight_floor_pct"])
        liste["alert"] = [", ".join(sorted(set(al.check[(al.series == v) & (al.month == m)]))) if len(al) else ""
                          for v, m in zip(liste.series, liste.month)]
        liste = liste.sort_values("score", ascending=False).reset_index(drop=True)
        liste.insert(0, "rank", range(1, len(liste) + 1))
    fermees = pd.DataFrame()
    suivi_actif = a.suivi or not a.date
    if suivi_actif:  # follow-up only on the latest data, or when asked (tests replay past weeks without it)
        bases_val = {"sa": locals().get("s_now"), "raw": locals().get("b_now")}

        def valeur_actuelle(v, mois, base):
            d = bases_val.get(base)
            m = pd.Timestamp(mois + "-01")
            return d.at[m, v] if d is not None and v in d and m in d.index else None
        vue, fermees = suivi.suivre(al.rename(columns={"series": "target"}), "inputs", jour, a.suivi_dir, a.journal,
                                    valeur_actuelle, C["value_alert_open_weeks"],
                                    cote_journal="inputs" if production else f"inputs {a.source}")
        al = vue.rename(columns={"target": "series"}) if len(vue) else al.iloc[0:0].assign(status="", first_seen="")
        if len(al):  # rows carried from the state (raised in an earlier week) come back without name, source, models
            vide = lambda c: al[c].isna() | (al[c].astype(str).isin(["", "nan"])) if c in al else pd.Series(True, index=al.index)
            for c, f in [("name", nom), ("source", lambda v: cat.at[v, "source"] if v in cat.index else ""),
                         ("models", lambda v: "+".join(roles.get(v, [])))]:
                m = vide(c) & ~al.series.astype(str).str.startswith("ALL: ")  # plain ALL: "whole database"
                al.loc[m, c] = al.loc[m, "series"].map(f)
            al.loc[vide("date"), "date"] = jour
        fermees = fermees.rename(columns={"target": "series"}) if len(fermees) else fermees
        fermees = pd.concat([regrouper_cascades(g, len(series), ouvertes=False) for _, g in fermees.groupby("status")],
                            ignore_index=True) if len(fermees) and "status" in fermees else fermees
    os.makedirs(os.path.join(ICI, "rapports"), exist_ok=True)
    nom_rapport = a.date if a.date and a.date != jour else jour  # a missing database cannot go unseen
    # copies of an earlier run for the same date go first, on every path (no alerts, copy switched off...)
    echec_retrait = []  # the alerts table is already built: a failure here goes to the report's copy section
    with garde(lambda *x, **k: echec_retrait.append(x[2]), "ALL", "removing earlier corrected copies"):
        copie_corrigee.retirer_anciens(os.path.join(ICI, "rapports", "corrected"), jour, suffixe)
    if len(al):
        al["weight"] = al.series.map(lambda v: round(poids.get(v, (0, ""))[0], 1))
        echec_prop = []
        with garde(lambda *x, **k: echec_prop.append(x[2]), "ALL", "correction proposals"):
            semaine = {"sa": (locals().get("s_now"), locals().get("s_old")), "raw": (locals().get("b_now"), None)}
            if veille in brut:
                semaine["raw"] = (semaine["raw"][0], lire_base(brut[veille]).set_index("date"))
            public = None
            pub_nc = os.path.normpath(os.path.join(ICI, SOURCES["public"]["folder"])) if production and "public" in SOURCES else None
            f_pub = os.path.join(pub_nc, "nowcast_data_update", "output", f"{jour}_database.csv") if pub_nc else ""
            if f_pub and os.path.exists(f_pub):
                cat_u = pd.read_csv(os.path.join(pub_nc, "nowcast_data_update", "helper", "catalog.csv")).set_index("code")
                public = (lire_base(f_pub).set_index("date"),
                          cat_u["match"].to_dict() if "match" in cat_u else {})
            al = ajouter_propositions(al, cat, semaine, public)
        journal_copie, echec_copie = None, []
        al["corrected_copy"] = ""
        if not C.get("corrected_copy", True):
            echec_copie.append("switched off (config: corrected_copy)")
        else:
            with garde(lambda *x, **k: echec_copie.append(x[2]), "ALL", "corrected copy"):
                journal_copie, al = copie_corrigee.ecrire(al, {"raw": brut.get(jour), "sa": cvs.get(jour)},
                                                          os.path.join(ICI, "rapports", "corrected"), jour, suffixe, cat,
                                                          precedents={"raw": brut.get(veille), "sa": cvs.get(veille)})
    else:  # same columns every week, also without alerts
        al = ajouter_propositions(al.assign(weight=pd.Series(dtype=float)), cat, {}, None).assign(corrected_copy="")
    regroupable, groupes = cascades(al, len(series))
    al["cascade"] = np.where(regroupable & al.check.isin(groupes), "yes", "") if len(al) else ""
    # the same columns, in the same order, every week (side and last_seen only came with an earlier state; third review)
    fixes = COLONNES_ALERTES + (COLONNES_SUIVI if suivi_actif else [])
    al = al.reindex(columns=fixes + [c for c in al.columns if c not in fixes])
    al.to_csv(os.path.join(ICI, "rapports", f"alerts_{nom_rapport}{suffixe}.csv"), sep=";", index=False)
    al_r = regrouper_cascades(al, len(series))  # the report shows one line per cascade
    liste.to_csv(os.path.join(ICI, "rapports", f"checklist_{nom_rapport}{suffixe}.csv"), sep=";", index=False)
    if foret is not None:
        foret.to_csv(os.path.join(ICI, "rapports", f"forest_{nom_rapport}{suffixe}.csv"), sep=";", index=False)

    lignes = [f"# Nowcast input checks – database of {jour}" + ("" if production else f" ({src['label']})"), "",
              f"Compared with the database of {veille}. {len(series)} input series used by the {len(set(sum(modeles.values(), [])))} models.", ""]
    if reference_refaite:
        lignes.append("- Note: no reference copy of the catalogue was found; the current catalogue becomes the reference, "
                      "so catalogue changes made before this week cannot be seen.")
    if n_echecs is not None:
        lignes.append(f"- Download log: {n_echecs} of {len(lg)} catalogue series not updated this week.")
    comptes = {c: nombre_de_series(al, c) for c in (["database missing", "database incomplete", "no new database", "file missing", "file unreadable",
              "log missing", "nothing new this week", "log not from this week", "duplicated dates", "unreadable dates",
              "download failure", "late data", "probably discontinued", "related series disagree", "release later than usual", "silent in the nowcasts", "series empty", "non-numeric value",
              "value dated in the future", "impossible value", "latest month went back", "values removed from the history",
              "values added to the history", "duplicated column", "review log row not applied", "processed data incomplete", "target missing", "frequency mismatch", "catalogue changed", "duplicated catalogue code", "group partly updated",
              "group back to an older version", "missing from the log", "transformed data rescaled", "rows lost",
              "transformed data inconsistent", "seasonal adjustment not applied", "check could not run",
              "possible scale error", "unusual new value", "repeated value"]
              + [c for c in ("unusual zero", "long repeat") if C.get(c.replace(" ", "_"))]  # only when turned on
              + ["history rescaled"] + (["very large revision"] if C.get("large_revision_followed_from") else [])
              + ["large revision", "sign of change reversed", "annual revision"])}
    lignes += suivi.compte_controles(comptes)
    if suivi_actif:
        lignes += rapport_suivi(al_r, fermees)
    else:
        lignes += rapport_simple(al_r)
    lignes += rapport_propositions(al, nom, "; ".join(locals().get("echec_prop") or []))
    lignes += rapport_copie(locals().get("journal_copie"), suffixe,
                            "; ".join((locals().get("echec_copie") or []) + echec_retrait))
    n_liste = C["checklist_size"]
    if len(liste):
        lignes += ["", f"## Checking list: the {n_liste} items most likely to move the nowcasts",
                   "Every new value and revised history of the week, whatever the thresholds, ranked by size (robust z or "
                   "typical changes) x weight of the series in the nowcasts' weekly news. Things to look at, not alerts.", "",
                   "| Rank | Series | Item | Detail | Weight (%) | Alert |", "|---|---|---|---|---|---|"]
        lignes += [f"| {r['rank']} | {nom(r.series)} ({r.series}) | {r['item']} | {r.detail} | {r.weight:.1f} | {r.alert} |"
                   for _, r in liste.head(n_liste).iterrows()]
    if C.get("forest_mode") == "shadow":
        lignes += ["", "## Observation: Isolation Forest (not alerts)",
                   "Under test (IN-41): new values that an Isolation Forest finds unusual and the rules did not flag. "
                   "Recorded to decide whether it should become a check; nothing to do this week."]
        if foret is not None:
            x = foret[foret.above_threshold & ~foret.already_flagged_by_rules]
            lignes += [f"- {nom(r.series)} ({r.series}), {r.month}: most unusual: {r.most_unusual}" for _, r in x.iterrows()] \
                or ["- none this week"]
        else:
            lignes.append(f"- {note_foret}")
    lignes += ["", "Backup sources are documented in the data dictionary; they never replace the production inputs."]
    with open(os.path.join(ICI, "rapports", f"check_{nom_rapport}{suffixe}.md"), "w") as f:
        f.write("\n".join(lignes) + "\n")
    print("\n".join(lignes[:12]))
    print(f"... {len(al)} alerts -> rapports/check_{nom_rapport}{suffixe}.md")


if __name__ == "__main__":
    main()
