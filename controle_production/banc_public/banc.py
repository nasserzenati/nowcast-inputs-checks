"""Evaluation bench of the input checks on public data (Travail de Master, 04.12.2026).

Runs controle_hebdo.py UNCHANGED (--source public) on the public weekly history of historique.py, on a sample of
Tuesdays in three periods: calibration 2010-2019, stress test 2020 (extreme but true values), test 2021-2025.
For each sampled week, three runs:
  clean : the history as it is                                    -> alerts on clean data (false alarms per week)
  A     : one error on the new month of 9 different series         -> detection of errors on new values
  B     : 6 other errors (feed stopped, series missing, revisions,  -> detection of timing and history errors
          rescaled history, slow drift), each in its own series
An injected error counts as found when the expected check fires on that series; "any" also counts any other alert on
that series that was not there in the clean run of the same week. Errors (typology of the pre-project: unit, decimal
comma, sign, stuck value, abnormal revision; plus feed stopped, rescaled history and slow drift):
  unit_x1000, comma_x10, comma_div10, sign, zero, spike_k3, spike_k5, spike_k7, repeat      (run A)
  stale_3m, missing, revision_old_k10, revision_recent_k5, rescaled_x1_5, drift_6m          (run B)
Sizes are in typical changes of the series (robust: 1.4826 x median absolute deviation of its monthly or quarterly
changes over the 10 years before), as in the checks.
Alerts on a series whose public history starts less than 3 years before the week are left out of the counts (the
public collection does not reach back that far: a bench artefact, not an alert of the checks).
Usage (from controle_production/banc_public):
  python3 banc.py --weeks 40 --seed 1 --part 0 --parts 4     (one part per call: each run takes about a second)
  python3 banc.py --merge --parts 4                            (merges the parts and prints the tables)
Writes resultats/essais_*.csv (one row per injected error), resultats/propres_*.csv (alerts on clean weeks).
"""
import argparse, contextlib, io, os, shutil, sys, tempfile

import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
PROD = os.path.dirname(ICI)
sys.path.insert(0, PROD)
sys.path.insert(0, ICI)
import controle_hebdo as ch  # noqa: E402
ch.C["forest_mode"] = "off"  # these tests measure the rules; the forest is evaluated on its own (IN-41)
import historique  # noqa: E402

SORTIE = os.path.join(ICI, "resultats")
PERIODES = {"calibration 2010-2019": ("2010-01-01", "2019-12-31"), "stress 2020": ("2020-01-01", "2020-12-31"),
            "test 2021-2025": ("2021-01-01", "2025-12-31")}
ERREURS_A = ["unit_x1000", "comma_x10", "comma_div10", "sign", "zero", "spike_k3", "spike_k5", "spike_k7", "repeat"]
ERREURS_B = ["stale_3m", "missing", "revision_old_k10", "revision_recent_k5", "rescaled_x1_5", "drift_6m"]
# run C (protocol v3, section 3 bis, 15.12.2026): errors of random size, and a series frozen
# for three months (remark 2); only when --run-c is given, so that the earlier versions can be rerun unchanged
ERREURS_C = ["random_plausible", "random_plausible", "random_out", "random_out", "random_out", "random_range",
             "repeat_3m"]
CLASSES_M = [2, 3, 5, 10, 30, 200]  # size classes of random_out, in typical changes
TOUTES = ERREURS_A + ERREURS_B + list(dict.fromkeys(ERREURS_C))  # every error type, for the tables
ATTENDU = {"unit_x1000": "possible scale error", "comma_x10": "possible scale error",
           "comma_div10": "possible scale error", "sign": "unusual new value", "zero": "unusual new value",
           "spike_k3": "unusual new value", "spike_k5": "unusual new value", "spike_k7": "unusual new value",
           "repeat": "repeated value", "stale_3m": "late data", "missing": "late data",  # or "release later than usual" (see tableaux)
           "revision_old_k10": "large revision", "revision_recent_k5": "large revision",
           "rescaled_x1_5": "history rescaled", "drift_6m": "(none yet: IN-22)",
           "random_plausible": "(none: a plausible value)", "random_out": "unusual new value",
           "random_range": "unusual new value", "repeat_3m": "repeated value"}
# checks that also count as finding the error (the expected one, or another check made for the same kind of error)
VALEUR = ["unusual new value", "possible scale error", "impossible value", "unusual zero"]
AUSSI_ATTENDU = {"zero": VALEUR, "sign": VALEUR, "random_out": VALEUR, "random_range": VALEUR,
                 "repeat": ["repeated value", "long repeat"], "repeat_3m": ["repeated value", "long repeat"]}
NIVEAU_SEUL = {"unit_x1000", "comma_x10", "comma_div10", "sign", "rescaled_x1_5"}  # level series only (not balances)
# errors judged on the values: since 04.12.2026 the 6 series not adjusted at the source are judged on their change over
# 12 months (raw database); the results are shown apart for them ("adjusted" column)
SUR_CVS = {"unit_x1000", "comma_x10", "comma_div10", "sign", "zero", "spike_k3", "spike_k5", "spike_k7", "repeat",
           "revision_old_k10", "revision_recent_k5", "rescaled_x1_5", "drift_6m", "random_plausible", "random_out",
           "random_range", "repeat_3m"}
TAILLE = {}  # ("out" or "range", series) -> size of the random error of this run: typical changes (random_out) or share of the range (random_range)

H = None
DOSSIER = None
RUN_C = False  # run C (random errors, frozen series), --run-c
GARDER = []  # periods kept (--periods); empty: all
INJECTION = {}  # (week, kind) -> DataFrame replacing the generated one
_lire = pd.read_csv
_cache = {}


def _texte(d):
    """The database as controle_hebdo reads it with dtype=str: numbers as text, missing values as missing."""
    t = d.copy()
    for c in t.columns:
        if c != "date":
            t[c] = [None if pd.isna(x) else repr(float(x)) for x in t[c]]
    return t


def generer(jour, sorte):
    if (jour, sorte) in INJECTION:
        b = INJECTION[(jour, sorte)]
    else:
        if (jour, "raw") not in _cache:
            _cache[(jour, "raw")] = H.base(jour)
        b = _arret(jour, _cache[(jour, "raw")])
        if sorte == "sa":
            b = b[[c for c in b.columns if c in H.cvs]]
    d = b.reset_index().rename(columns={"index": "date"})
    d["date"] = d["date"].dt.strftime("%Y-%m-%d")
    return d


def lire(chemin, *args, usecols=None, dtype=None, **kw):
    chemin = str(chemin)
    nom = os.path.basename(chemin)
    if DOSSIER and chemin.startswith(DOSSIER) and nom[:2] == "20" and "_database" in nom:
        d = generer(nom[:10], "sa" if nom.endswith("_sa.csv") else "raw")
        if dtype is str:
            d = _texte(d)
    elif DOSSIER and chemin.startswith(DOSSIER) and nom.endswith("_log.csv"):
        d = pd.DataFrame({"code": H.codes, "download_group": "", "status": f"Took 0 minutes on {nom[:10]}"})
    else:
        return _lire(chemin, *args, usecols=usecols, dtype=dtype, **kw)
    if callable(usecols):
        d = d[[c for c in d.columns if usecols(c)]]
    elif usecols is not None:
        d = d[list(usecols)]
    return d


def preparer():
    """Virtual source folder: real catalogue and model list of the public collection, empty weekly placeholders."""
    global DOSSIER
    DOSSIER = tempfile.mkdtemp(prefix="banc_public_")
    sortie = os.path.join(DOSSIER, "nowcast_data_update", "output")
    os.makedirs(sortie)
    os.makedirs(os.path.join(DOSSIER, "nowcast_data_update", "helper"))
    os.makedirs(os.path.join(DOSSIER, "update_unctad_nowcasts"))
    pub = os.path.join(PROD, "sources", "public")
    H.catalogue.to_csv(os.path.join(DOSSIER, "nowcast_data_update", "helper", "catalog.csv"), index=False)
    shutil.copy(os.path.join(pub, "update_unctad_nowcasts", "parameters.csv"),
                os.path.join(DOSSIER, "update_unctad_nowcasts", "parameters.csv"))
    for j in H.mardis("2009-01-01", "2025-12-31"):
        for suffixe in ("_database.csv", "_database_sa.csv", "_log.csv"):
            open(os.path.join(sortie, j + suffixe), "w").close()
    # external parameters, public part only: annual revision months learnt from ALFRED; no release calendar (it only
    # exists from 2026)
    rev = _lire(os.path.join(PROD, "sources", "revisions_annuelles.csv"), sep=";", dtype=str, keep_default_na=False)
    rev[rev.basis == "ALFRED"].to_csv(os.path.join(DOSSIER, "revisions_annuelles_public.csv"), sep=";", index=False)
    ch.C["revision_calendar"] = os.path.join(DOSSIER, "revisions_annuelles_public.csv")
    # weights of the inputs: published news exist only from 2026, so the bench uses today's weights for every week
    # (assumption: the weights are stable enough; stated in the README). Today = the day the collection is cut at
    pub_out = os.path.join(pub, "update_unctad_nowcasts", "output", "nowcast_data_output.csv")
    w = ch.poids_series(pub_out, H.codes, H.jour_collecte)
    pd.DataFrame([{"code": k, "weight": v[0]} for k, v in w.items()]).to_csv(
        os.path.join(DOSSIER, "poids_publics.csv"), sep=";", index=False)
    ch.C["checklist_weights_fallback"] = os.path.join(DOSSIER, "poids_publics.csv")
    ch.C["release_calendar"] = ""
    ch.pd.read_csv = lire
    return DOSSIER


def dater(d):
    """The day the collection was cut at and the hash of the data, on every row of a result file (22.12.2026)."""
    return d.assign(collection_day=H.jour_collecte, data_hash=H.empreinte)


def lancer(jour, rapports):
    ch.ICI, ch.ETAT = rapports, os.path.join(rapports, "etat")
    sys.argv = ["controle_hebdo.py", "--source", "public", "--nowcasts", DOSSIER, "--date", jour]
    with contextlib.redirect_stdout(io.StringIO()):
        ch.main()
    global LISTE
    LISTE = _lire(os.path.join(rapports, "rapports", f"checklist_{jour}_public.csv"), sep=";", keep_default_na=False)
    return _lire(os.path.join(rapports, "rapports", f"alerts_{jour}_public.csv"), sep=";", dtype=str,
                 keep_default_na=False)


LISTE = None


def mad_de(s, niveau, avant):
    c = (s.pct_change(fill_method=None) if niveau else s.diff())
    c = c[(c.index < avant) & (c.index >= avant - pd.DateOffset(years=10))].dropna()
    return (c - c.median()).abs().median() * 1.4826 if len(c) >= 36 else np.nan


def injecter(err, b, b_prec, v, nouv, mad, niveau, rng):
    """Returns (this week's raw database, last week's or None) with the error in series v; nouv = month new this week."""
    b, p = b.copy(), None
    s = b[v]
    signe = rng.choice([-1, 1])
    if err in ("unit_x1000", "comma_x10", "comma_div10"):
        b.loc[nouv, v] = s[nouv] * {"unit_x1000": 1000, "comma_x10": 10, "comma_div10": 0.1}[err]
    elif err == "sign":
        b.loc[nouv, v] = -s[nouv]
    elif err == "zero":
        b.loc[nouv, v] = 0.0
    elif err.startswith("spike"):
        k = int(err.split("_k")[1])
        prec = s[s.index < nouv].dropna().iloc[-1]
        b.loc[nouv, v] = s[nouv] * (1 + k * mad * signe) if niveau else s[nouv] + k * mad * signe
    elif err == "repeat":
        b.loc[nouv, v] = s[s.index < nouv].dropna().iloc[-1]
    elif err in ("random_plausible", "random_out", "random_range"):
        # random size (15.12.2026); the change is measured as in the checks: growth rate for series in levels
        passe = s[s.index < nouv].dropna()
        prec = passe.iloc[-1]
        h = passe[passe.index >= nouv - pd.DateOffset(years=10)]
        c = (h.pct_change(fill_method=None) if niveau else h.diff()).dropna()
        if err == "random_plausible":  # a change drawn among the series' own past changes: not an error to find
            ch_ = float(c.iloc[rng.integers(len(c))])
            m = np.nan
        elif err == "random_out":  # m typical changes from the median change, m log-uniform in [2, 200], random sign
            m = float(np.exp(rng.uniform(np.log(CLASSES_M[0]), np.log(CLASSES_M[-1]))))
            ch_ = float(c.median()) + signe * m * mad
        if err == "random_range":  # outside the range of the 10 years before, by 10% to 100% of that range
            lo, hi = float(h.min()), float(h.max())
            u = rng.uniform(0.1, 1.0)
            b.loc[nouv, v] = hi + u * (hi - lo) if signe > 0 else lo - u * (hi - lo)
            TAILLE[("range", v)] = u
        else:
            b.loc[nouv, v] = prec * (1 + ch_) if niveau else prec + ch_
            TAILLE[("out", v)] = m
    elif err == "repeat_3m":  # frozen series: the new month and the two before it keep the value of three months back,
        # in this week's database and in last week's (where those months were already there)
        p = b_prec.copy()
        x = s[s.index <= nouv].dropna()
        ancre, gel = x.index[-4], x.iloc[-4]
        for d in (b, p):
            f = (d.index > ancre) & (d.index <= nouv) & d[v].notna()
            d.loc[f, v] = gel
    elif err in ("revision_old_k10", "revision_recent_k5"):
        k, ans = (10, 24) if err == "revision_old_k10" else (5, 3)
        m = s.dropna().index[s.dropna().index <= nouv - pd.DateOffset(months=ans)][-1]
        b.loc[m, v] = s[m] * (1 + k * mad * signe) if niveau else s[m] + k * mad * signe
    elif err == "rescaled_x1_5":
        b[v] = s * 1.5
    elif err in ("stale_3m", "missing", "drift_6m"):
        p = b_prec.copy()
        for d in (b, p):
            x = d[v]
            if err == "stale_3m":  # the feed stopped three months ago: last week too
                d.loc[d.index > x.dropna().index.max() - pd.DateOffset(months=3), v] = np.nan
            elif err == "drift_6m":  # level drifting over the last 6 months, 1.5 typical changes a month
                fin = b[v].dropna().index.max()
                for j, m in enumerate(pd.date_range(fin - pd.DateOffset(months=5), fin, freq="MS"), start=1):
                    if m in d.index and pd.notna(d.at[m, v]):
                        d.loc[m, v] = d.at[m, v] * (1 + 1.5 * j * mad * signe) if niveau else d.at[m, v] + 1.5 * j * mad * signe
        if err == "missing":
            b, p = b.drop(columns=v), p.drop(columns=v)
    return b, p


def semaines(seed, n):
    rng = np.random.default_rng(seed)
    out = []
    for per, (d, f) in PERIODES.items():
        js = H.mardis(d, f)
        k = n if per != "stress 2020" else max(4, n // 4)
        out += [(per, str(j)) for j in sorted(rng.choice(js, size=min(k, len(js)), replace=False))]
    return out


def essai_semaine(per, jour, rng, rapports):
    jours = H.mardis("2009-01-01", "2025-12-31")
    prec = jours[jours.index(jour) - 1]
    debut = H.U.apply(lambda c: c.first_valid_index())
    trop_recent = set(debut[debut > pd.Timestamp(jour) - pd.DateOffset(years=3)].index)
    INJECTION.clear()
    propre = lancer(jour, rapports)
    propre = propre[~propre.series.isin(trop_recent)]
    b, bp = H.base(jour), H.base(prec)
    modeles = set(ch.lire(DOSSIER)[1])
    niveau = {v: str(t).startswith("growthr") for v, t in zip(H.catalogue.code, H.catalogue.transformation)}
    nouveaux = {v: b[v].dropna().index.difference(bp[v].dropna().index) for v in b.columns if v in bp}
    candidats = [v for v in sorted(modeles - trop_recent) if v in b and len(nouveaux.get(v, [])) and not v.startswith("fc_")
                 and b[v].notna().sum() >= 48]
    lignes = []
    for groupe in (ERREURS_A, ERREURS_B) + ((ERREURS_C,) if RUN_C else ()):
        INJECTION.clear()
        TAILLE.clear()
        pris = set()
        injections = []
        for err in groupe:
            pool = [v for v in candidats if v not in pris and (niveau[v] or err not in NIVEAU_SEUL)]
            if err in ("stale_3m", "missing", "drift_6m", "rescaled_x1_5", "revision_old_k10", "revision_recent_k5"):
                pool = [v for v in sorted(modeles - trop_recent) if v in b and v not in pris and not v.startswith("fc_")
                        and b[v].notna().sum() >= 48 and (niveau[v] or err not in NIVEAU_SEUL)]
            if not pool:
                continue
            v = pool[rng.integers(len(pool))]
            pris.add(v)
            nouv = nouveaux[v][-1] if len(nouveaux.get(v, [])) else b[v].dropna().index.max()
            mad = mad_de(H.U[v].dropna(), niveau[v], nouv)  # size of the error: typical monthly change, for every series
            if pd.isna(mad) or mad <= 0:
                continue
            cur = INJECTION.get((jour, "raw"), b)
            old = INJECTION.get((prec, "raw"), bp)
            nb, np_ = injecter(err, cur, old, v, nouv, mad, niveau[v], rng)
            INJECTION[(jour, "raw")] = nb
            INJECTION[(jour, "sa")] = nb[[c for c in nb.columns if c in H.cvs]]
            if np_ is not None:
                INJECTION[(prec, "raw")] = np_
                INJECTION[(prec, "sa")] = np_[[c for c in np_.columns if c in H.cvs]]
            injections.append((err, v, nouv))
        for k in [k for k in list(ch._MOIS) if jour in str(k) or prec in str(k)]:
            ch._MOIS.pop(k, None)
        al = lancer(jour, rapports)
        for k in [k for k in list(ch._MOIS) if jour in str(k) or prec in str(k)]:
            ch._MOIS.pop(k, None)
        for err, v, nouv in injections:
            x = al[al.series == v]
            avant = set(propre[propre.series == v].check)
            rang, rang_z = np.nan, np.nan
            if LISTE is not None and len(LISTE):
                # rank among the week's real items: the other injected series of the run are left out, as if this
                # error were alone (the list would otherwise be crowded by the 8 other errors)
                autres = {w for _, w, _ in injections if w != v}
                L = LISTE[LISTE.item.str.startswith("new value") & ~LISTE.series.isin(autres)].reset_index(drop=True)
                k = L.index[(L.series == v) & (L.month == f"{nouv:%Y-%m}")]
                if len(k):
                    rang = int(k[0]) + 1
                    rang_z = int((L["size"] > L.at[k[0], "size"]).sum()) + 1
            zs = [abs(float(t)) for t in x[x.check == "unusual new value"].detail.str.extract(r"robust z ([+-]?[\d.]+)")[0].dropna()]
            famille = AUSSI_ATTENDU.get(err, [ATTENDU[err]])
            taille = TAILLE.get(("out", v), TAILLE.get(("range", v), np.nan)) if err.startswith("random") else np.nan
            lignes.append({"period": per, "week": jour, "error": err, "series": v, "month": f"{nouv:%Y-%m}",
                           "expected": ATTENDU[err], "found": ATTENDU[err] in set(x.check),
                           "found_family": bool(set(famille) & set(x.check)), "size_random": taille,
                           "frequency": H.catalogue.set_index("code").at[v, "frequency"],
                           "found_any": bool(set(x.check) - avant), "checks": ", ".join(sorted(set(x.check))),
                           "z": max(zs) if zs else np.nan, "rank_impact": rang, "rank_z": rang_z,
                           "adjusted": v in H.cvs,
                           "rule_applies": not (err == "repeat" and (H.U[v].dropna().diff() == 0).mean() >= 0.02)})
    INJECTION.clear()
    return propre.assign(period=per, week=jour), lignes


def wilson(k, n, z=1.96):
    """95% Wilson interval of a share k/n, in %."""
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, 100 * (c - h)), min(100.0, 100 * (c + h)))


def avec_intervalle(g):
    k, n = int(g.sum()), len(g)
    lo, hi = wilson(k, n)
    return f"{100 * k / n:.0f}% [{lo:.0f}-{hi:.0f}] n={n}"


AUSSI = {"stale_3m": ["late data", "release later than usual"], "missing": ["late data"]}  # checks that also count


def tableaux(essais, propres, n_semaines):
    pd.set_option("display.width", 250)
    essais = essais.copy()
    for err, ok in AUSSI.items():
        f = essais.error == err
        essais.loc[f, "found"] = essais.loc[f, "checks"].fillna("").apply(lambda c: any(k in c for k in ok))
    print("Detection by the expected check, with 95% intervals (Wilson):")
    print(essais.groupby(["error", "period"]).found.apply(avec_intervalle).unstack("period")
          .reindex(TOUTES).to_string())
    if "adjusted" in essais:
        x = essais[essais.error.isin(SUR_CVS - {"rescaled_x1_5", "drift_6m"})]
        print("\nValue errors, series adjusted at the source vs judged on 12-month changes (all periods):")
        print(x.groupby(["error", "adjusted"]).found.apply(avec_intervalle).unstack("adjusted").to_string())
    print()
    t = essais.pivot_table(index="error", columns="period", values="found", aggfunc="mean").reindex(TOUTES)
    t2 = essais.pivot_table(index="error", columns="period", values="found_any", aggfunc="mean").reindex(TOUTES)
    n = essais.pivot_table(index="error", columns="period", values="found", aggfunc="size").reindex(TOUTES)
    print("Detection by the expected check (share of injected errors):")
    print((100 * t).round(0).to_string())
    print("\nDetection by any new alert on the series:")
    print((100 * t2).round(0).to_string())
    print("\nTrials:", n.sum().to_dict())
    print("\nAlerts per week on clean data, by check (per week):")
    sem = pd.Series(n_semaines)
    fa = propres.groupby(["check", "period"]).size().unstack("period").reindex(columns=sem.index).fillna(0)
    print((fa / sem).round(2).to_string())
    propres = propres.assign(severity=pd.to_numeric(propres.severity))
    for titre, f in [("to check (severity 2-3)", propres.severity >= 2), ("for information (severity 1)", propres.severity == 1)]:
        x = propres[f].groupby("period").size().reindex(sem.index).fillna(0)
        print(f"Alerts per week on clean data, {titre}:", (x / sem).round(2).to_dict())
    print("Weeks:", n_semaines)


def tableaux_c(essais, propres, n_semaines):
    """Run C and the basic checks (protocol v3, section 3 bis, 15.12.2026): each error found by its family of checks
    (AUSSI_ATTENDU), random_out by size class, random_plausible as the share flagged by any new alert."""
    if "found_family" not in essais:
        return
    e = essais.copy()
    e["found_family"] = e.found_family.astype(str).str.lower().isin(["true", "1"])
    e["found_any"] = e.found_any.astype(str).str.lower().isin(["true", "1"])
    print("\nFound by the family of checks of the error (with 95% intervals):")
    fam = [x for x in ["zero", "sign", "repeat", "repeat_3m", "random_out", "random_range"] if x in set(e.error)]
    print(e[e.error.isin(fam)].groupby(["error", "period"]).found_family.apply(avec_intervalle).unstack("period")
          .reindex(fam).to_string())
    x = e[e.error == "random_out"].copy()
    if "adjusted" in x:  # the series judged on 12-month changes: the size is in monthly typical changes, not in their z
        n_a = int((~x.adjusted.astype(str).str.lower().isin(["true", "1"])).sum())
        x = x[x.adjusted.astype(str).str.lower().isin(["true", "1"])]
        print(f"\n(random_out on series judged on 12-month changes left out of the size table: {n_a})")
    if len(x):
        x["m"] = pd.cut(pd.to_numeric(x.size_random), CLASSES_M, right=False)
        print("\nrandom_out, found by size (typical changes):")
        print(x.groupby(["m", "period"], observed=True).found_family.apply(avec_intervalle).unstack("period").to_string())
    x = e[e.error == "random_plausible"]
    if len(x):
        print("\nrandom_plausible (a plausible value, not an error): share flagged by any new alert on the series:")
        print(x.groupby("period").found_any.apply(avec_intervalle).to_string())
    for err in ["repeat", "repeat_3m", "zero"]:
        x = e[e.error == err]
        if len(x):
            print(f"\n{err}: checks that fired (count):")
            print(x.checks.fillna("(none)").value_counts().head(8).to_string())
    if "frequency" in e:
        print("\nFound by the family of checks, by frequency of the series (errors that can be found, runs A, B, C):")
        print(e[~e.error.isin(["random_plausible", "drift_6m"])].groupby(["frequency", "period"]).found_family.apply(avec_intervalle).unstack("period").to_string())
    sem = pd.Series(n_semaines)
    for c in ["unusual zero", "long repeat"]:
        k = propres[propres.check == c].groupby("period").size().reindex(sem.index).fillna(0)
        print(f"Alerts '{c}' per week on clean data:", (k / sem).round(3).to_dict())


def tableau_delais(r):
    """Detection delay of a stopped feed, by frequency: weeks after the period was due, and releases missed."""
    r = r.copy()
    r["found"] = r.found.astype(str).str.lower().isin(["true", "1"])
    if "frequency" not in r:
        return print(r.to_string(index=False))
    g = r.groupby(["period", "frequency"])
    t = pd.DataFrame({"trials": g.size(), "found": g.found.mean().round(2),
                      "median weeks after due": g.weeks_after_due.median().round(1),
                      "max weeks": g.weeks_after_due.max().round(1),
                      "median releases missed": g.releases_missed.median().round(2),
                      "max releases missed": g.releases_missed.max().round(2)})
    print(t.to_string())


SEUILS = [3, 3.5, 4, 4.5, 5, 5.5, 6, 7]


def courbes(essais, propres, n_semaines):
    """Detection and alerts on clean weeks for each robust z threshold (runs made with --z-min)."""
    sem = pd.Series(n_semaines)
    p = propres[propres.check == "unusual new value"].copy()
    p["z"] = p.detail.str.extract(r"robust z ([+-]?[\d.]+)")[0].astype(float).abs()
    lignes = []
    for t in SEUILS:
        l = {"threshold": t}
        for per in sem.index:
            l[f"clean alerts/week {per[:4]}"] = round(((p.period == per) & (p.z >= t)).sum() / sem[per], 2)
        for err in ["spike_k3", "spike_k5", "spike_k7", "zero", "sign"]:
            x = essais[(essais.error == err) & (essais.period == "test 2021-2025")]
            autre = x.checks.fillna("").str.contains("possible scale error")
            l[f"{err} test"] = round(100 * ((x.z >= t) | autre).mean())
        for err in ["spike_k5"]:
            x = essais[(essais.error == err) & (essais.period == "calibration 2010-2019")]
            l[f"{err} calib"] = round(100 * (x.z >= t).mean())
        lignes.append(l)
    print("\nRobust z threshold: alerts on clean weeks (per week, by period) and detection (%):")
    print(pd.DataFrame(lignes).to_string(index=False))


ARRET = {}  # feed stopped (detection delay): {"series": v, "from": week, "last": last month kept}


def _arret(jour, d):
    """The feed of one series stopped: from week ARRET["from"] on, no month after ARRET["last"]."""
    if ARRET and jour >= ARRET["from"] and ARRET["series"] in d:
        d = d.copy()
        d.loc[d.index > ARRET["last"], ARRET["series"]] = np.nan
    return d


def delais(seed, n, rapports, n_trim=0):
    """Detection delay of a stopped feed: from a random week, one series gets no new month any more; the checks run
    week after week (with the follow-up off) until an alert on that series ("late data" or "release later than
    usual"), at most 16 weeks. Delay = weeks from the first week its next month was due (by the series' publication
    model) to the first alert."""
    rng = np.random.default_rng([seed, 7])
    rng_q = np.random.default_rng([seed, 11])  # quarterly trials: own draws, the monthly ones stay as before
    jours = H.mardis("2009-01-01", "2025-12-31")
    modeles = set(ch.lire(DOSSIER)[1])
    lignes = []
    freq = H.catalogue.set_index("code").frequency
    for per, (d0, d1) in PERIODES.items():
        js = [j for j in jours if d0 <= j <= d1 and j <= "2025-09-30"]
        # 15.12.2026: extra trials on the quarterly series, drawn with their own generator so that the other trials
        # are the same as before (the one quarterly series would otherwise almost never be drawn)
        essais_per = [(str(j0), False) for j0 in sorted(rng.choice(js, size=n, replace=False))]
        if n_trim:
            essais_per += [(str(j0), True) for j0 in sorted(rng_q.choice(js, size=n_trim, replace=False))]
        saute = bool(GARDER) and not any(per.startswith(g) for g in GARDER)
        for j0, trim in essais_per:
            if saute:  # a period left out: its draws are still made, so the other periods keep the same trials
                (rng_q if trim else rng).integers(1)
                continue
            b = H.base(j0)
            cand = [v for v in sorted(modeles) if v in b and not v.startswith("fc_") and b[v].notna().sum() >= 48
                    and H.U[v].first_valid_index() < pd.Timestamp(j0) - pd.DateOffset(years=3)]
            if trim:
                cand = [v for v in cand if freq.get(v) == "q"]
                if not cand:
                    continue
            v = cand[(rng_q if trim else rng).integers(len(cand))]
            dernier = b[v].dropna().index.max()
            # first week the next month should have been there
            prochain = dernier + pd.DateOffset(months=3 if H.catalogue.set_index("code").at[v, "frequency"] == "q" else 1)
            du = H.R.at[prochain, v] if prochain in H.R.index else pd.NaT
            ARRET.clear()
            ARRET.update({"series": v, "from": j0, "last": dernier})
            ch._MOIS.clear()
            k0 = jours.index(j0)
            trouve, quand, checks = False, None, ""
            # a quarterly series: up to 40 weeks; never past the end of the period (a trial that reaches it without an
            # alert counts as not found; independent review of 15.12.2026)
            for j in [j for j in jours[k0:k0 + (41 if trim else 17)] if j <= d1]:
                al = lancer(j, rapports)
                x = al[(al.series == v) & al.check.isin(["late data", "release later than usual"])]
                if len(x):
                    trouve, quand, checks = True, j, ", ".join(sorted(set(x.check)))
                    break
            ARRET.clear()
            ch._MOIS.clear()
            retard = ((pd.Timestamp(quand) - du).days / 7) if trouve and pd.notna(du) else np.nan
            mois_p = 3 if freq.get(v) == "q" else 1
            lignes.append({"period": per, "start": j0, "series": v, "frequency": freq.get(v),
                           "due": f"{du:%Y-%m-%d}" if pd.notna(du) else "",
                           "found": trouve, "first_alert": quand or "", "weeks_after_due": retard,
                           "releases_missed": retard / (mois_p * 4.345) if pd.notna(retard) else np.nan,
                           "checks": checks})
    return pd.DataFrame(lignes)


def liste_controle(e):
    """Checking list (IN-39): share of injected errors on new values that a statistician reading the first k items
    would see, ranked by likely impact (size x weight) or by size alone. Each error is ranked among the week's real
    items only (the other errors injected in the same run are left out)."""
    x = e[e.error.isin(["spike_k3", "spike_k5", "spike_k7", "zero", "sign"]) & e.rank_impact.notna()]
    lignes = []
    for k in (3, 5, 10):
        for err, g in x.groupby("error"):
            lignes.append({"first k": k, "error": err, "by impact": round(100 * (g.rank_impact <= k).mean()),
                           "by size": round(100 * (g.rank_z <= k).mean()), "n": len(g)})
    print("\nChecking list: injected errors among the first k items (%), all periods:")
    print(pd.DataFrame(lignes).pivot_table(index="error", columns="first k", values=["by impact", "by size"]).to_string())


def main():
    global H
    ap = argparse.ArgumentParser()
    ap.add_argument("--weeks", type=int, default=40, help="weeks per period (a quarter of it for 2020)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--part", type=int, default=0)
    ap.add_argument("--parts", type=int, default=1)
    ap.add_argument("--merge", action="store_true")
    ap.add_argument("--tag", default="v1", help="name of the result files (one per version of the checks)")
    ap.add_argument("--delay", type=int, help="detection delay of a stopped feed: this many trials per period")
    ap.add_argument("--z-min", type=float, help="run the checks with this robust z threshold instead of the config one, "
                    "to record every z above it and draw detection / false alarm curves (threshold calibration)")
    ap.add_argument("--periods", default="", help="only these periods (comma-separated starts, e.g. 'calibration'): "
                    "the weeks are still drawn for every period, so the same seed gives the same weeks")
    ap.add_argument("--run-c", action="store_true", help="add run C: errors of random size and a frozen series (15.12.2026)")
    ap.add_argument("--extra-basic", action="store_true", help="turn on the basic checks added on 15.12.2026 "
                    "(unusual zero, long repeat), off in production")
    ap.add_argument("--windows-periods", action="store_true", help="variant W: timing windows in periods of the series")
    ap.add_argument("--quarterly", type=int, default=0, help="--delay: this many extra trials per period on the "
                    "quarterly series (there is one, x_world)")
    ap.add_argument("--collection-day", help="last day of the public collection used, or 'latest' (default: "
                    "config_controles.json, bench.collection_day)")
    ap.add_argument("--merge-delay", action="store_true", help="merge the parts of a --delay run and print the table")
    a = ap.parse_args()
    global RUN_C, GARDER
    RUN_C = a.run_c
    GARDER = [x.strip() for x in a.periods.split(",") if x.strip()]
    ch.C["unusual_zero"] = ch.C["long_repeat"] = bool(a.extra_basic)
    ch.C["windows_in_periods"] = bool(a.windows_periods)
    os.makedirs(SORTIE, exist_ok=True)
    if a.merge_delay:
        r = pd.concat([pd.read_csv(os.path.join(SORTIE, f"delais_{a.tag}_part{i}.csv"), sep=";") for i in range(a.parts)])
        r.to_csv(os.path.join(SORTIE, f"delais_{a.tag}.csv"), sep=";", index=False)
        return tableau_delais(r)
    if a.merge:
        e = pd.concat([pd.read_csv(os.path.join(SORTIE, f"essais_{a.tag}_part{i}.csv"), sep=";") for i in range(a.parts)])
        p = pd.concat([pd.read_csv(os.path.join(SORTIE, f"propres_{a.tag}_part{i}.csv"), sep=";", dtype=str)
                       for i in range(a.parts)])
        n = pd.concat([pd.read_csv(os.path.join(SORTIE, f"semaines_{a.tag}_part{i}.csv"), sep=";") for i in range(a.parts)])
        e.to_csv(os.path.join(SORTIE, f"essais_{a.tag}.csv"), sep=";", index=False)
        p.to_csv(os.path.join(SORTIE, f"propres_{a.tag}.csv"), sep=";", index=False)
        n.to_csv(os.path.join(SORTIE, f"semaines_{a.tag}.csv"), sep=";", index=False)
        tableaux(e, p, n.groupby("period").size().to_dict())
        if e.z.notna().any() and e.z.min() < 4:  # only for runs made with --z-min
            courbes(e, p, n.groupby("period").size().to_dict())
        if "rank_impact" in e:
            liste_controle(e)
        tableaux_c(e, p, n.groupby("period").size().to_dict())
        return
    H = historique.Historique(jour_collecte=a.collection_day)
    print(f"Public collection as of {H.jour_collecte}, data {H.empreinte}")
    if a.z_min is not None:
        ch.Z = a.z_min
    preparer()
    rapports = tempfile.mkdtemp(prefix="banc_rapports_")
    if a.delay:
        r = delais(a.seed + a.part, a.delay, rapports, a.quarterly)
        dater(r).to_csv(os.path.join(SORTIE, f"delais_{a.tag}_part{a.part}.csv"), sep=";", index=False)
        return print(r.to_string(index=False))
    tirage = [x for k, x in enumerate(semaines(a.seed, a.weeks)) if k % a.parts == a.part
              and (not GARDER or any(x[0].startswith(g) for g in GARDER))]
    rng = np.random.default_rng([a.seed, a.part])
    propres, essais = [], []
    for per, jour in tirage:
        p, l = essai_semaine(per, jour, rng, rapports)
        propres.append(p)
        essais += l
    dater(pd.concat(propres)).to_csv(os.path.join(SORTIE, f"propres_{a.tag}_part{a.part}.csv"), sep=";", index=False)
    dater(pd.DataFrame(essais)).to_csv(os.path.join(SORTIE, f"essais_{a.tag}_part{a.part}.csv"), sep=";", index=False)
    dater(pd.DataFrame(tirage, columns=["period", "week"])).to_csv(os.path.join(SORTIE, f"semaines_{a.tag}_part{a.part}.csv"),
                                                          sep=";", index=False)
    print(f"{len(tirage)} weeks, {len(essais)} injected errors -> resultats/")


if __name__ == "__main__":
    main()
