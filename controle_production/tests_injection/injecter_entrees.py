"""Error-injection test of the INPUT checks (controle_hebdo.py), on past weekly databases (03.12.2026).

For a sample of past weeks, one known error is put into one model input that received a new month that week, in a copy
of the database held in memory. controle_hebdo.py is then run unchanged on that copy, and we record whether the error is
flagged on that series, and by which check. Production files are never written: the modified database only exists in
memory and the reports go to a temporary folder.

Error types (applied to the raw and the seasonally adjusted databases alike):
  scale_x10, scale_x1000, scale_div10 : new value multiplied or divided (unit error)      -> expect "possible scale error"
  spike_k3/k5/k7/k10                  : new change shifted by k typical changes (MAD)    -> expect "unusual new value" for k >= 5
  zero                                : new value set to 0 (empty cell read as 0)        -> expect "unusual new value"
  sign                                : new value with the opposite sign
  stale_3m                            : last 3 months removed (feed stopped)             -> expect "late data"
  missing                             : series missing from the database                -> expect "late data"
  repeat                              : new value equal to the previous month (stuck)    -> expect "repeated value" (rule added 03.12.2026)
  rescaled_history                    : whole history x1.5 (rebased)                    -> expect "history rescaled"
  past_revision                       : one value 2 years back moved by 10 typical changes -> expect "large revision"
Usage: python3 injecter_entrees.py [--weeks 40] [--seed 1]   (from controle_production/tests_injection)
Writes resultats_entrees.csv (one row per trial) and prints the detection table.
"""
import argparse, contextlib, io, os, sys, tempfile
import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
PROD = os.path.dirname(ICI)
sys.path.insert(0, PROD)
import controle_hebdo as ch  # noqa: E402
ch.C["forest_mode"] = "off"  # these tests measure the rules; the forest is evaluated on its own (IN-41)

NC = os.path.join(os.path.dirname(PROD), "sharepoint", "nowcasts")
ERREURS = ["scale_x10", "scale_x1000", "scale_div10", "spike_k3", "spike_k5", "spike_k7", "spike_k10", "zero", "sign",
           "stale_3m", "missing", "repeat", "rescaled_history", "past_revision"]
ATTENDU = {"scale_x10": "possible scale error", "scale_x1000": "possible scale error", "scale_div10": "possible scale error",
           "spike_k5": "unusual new value", "spike_k7": "unusual new value", "spike_k10": "unusual new value", "zero": "unusual new value",
           "stale_3m": "late data", "repeat": "repeated value", "missing": "late data", "rescaled_history": "history rescaled",
           "past_revision": "large revision"}

# ---------- read_csv with a cache and in-memory replacements ----------
_lire = pd.read_csv
_cache, REMPLACE = {}, {}


def lire(chemin, *args, usecols=None, **kw):
    chemin = str(chemin)
    if chemin in REMPLACE:
        df = REMPLACE[chemin].copy()
    else:
        cle = (chemin, repr(sorted(kw.items())))
        if cle not in _cache:
            _cache[cle] = _lire(chemin, *args, **kw)
        df = _cache[cle].copy()
    if callable(usecols):
        df = df[[c for c in df.columns if usecols(c)]]
    elif usecols is not None:
        df = df[list(usecols)]
    return df


ch.pd.read_csv = lire  # the check module reads through the cache; nothing else changes in it


def lancer(jour, dossier):
    """Runs controle_hebdo.main() unchanged for one week; returns its alerts."""
    ch.ICI = dossier
    sys.argv = ["controle_hebdo.py", "--nowcasts", NC, "--date", jour]
    with contextlib.redirect_stdout(io.StringIO()):
        ch.main()
    return _lire(os.path.join(dossier, "rapports", f"alerts_{jour}.csv"), sep=";")


def injecter(err, brut, cvs, v, nouv, mad, niveau, rng):
    """Returns modified copies of the raw and seasonally adjusted databases (dates as a column)."""
    b, s = brut.copy(), cvs.copy()
    for d in (b, s):
        i = d.index[d.date == nouv]
        col = d[v]
        if err.startswith("scale"):
            f = {"scale_x10": 10, "scale_x1000": 1000, "scale_div10": 0.1}[err]
            d.loc[i, v] = col[i] * f
        elif err == "zero":
            d.loc[i, v] = 0.0
        elif err == "sign":
            d.loc[i, v] = -col[i]
        elif err == "repeat":
            prec = col[d.date < nouv].dropna()
            d.loc[i, v] = prec.iloc[-1]
        elif err == "stale_3m":
            dernier = d.loc[col.notna(), "date"].max()
            d.loc[d.date > dernier - pd.DateOffset(months=3), v] = np.nan
        elif err == "rescaled_history":
            d[v] = col * 1.5
        elif err == "past_revision":
            j = d.index[d.date == nouv - pd.DateOffset(years=2)]
            if niveau:
                d.loc[j, v] = col[j] * (1 + 10 * mad)
            else:
                d.loc[j, v] = col[j] + 10 * mad
    if err.startswith("spike"):
        k = int(err.split("_k")[1])
        for d in (b, s):
            i = d.index[d.date == nouv]
            prec = d.loc[d.date < nouv, v].dropna().iloc[-1]
            if niveau:  # change in growth rate of k MAD: new = prec * (1 + old growth + k*mad*sign)
                g = d.loc[i, v].iloc[0] / prec - 1
                d.loc[i, v] = prec * (1 + g + k * mad * rng.choice([-1, 1]))
            else:
                d.loc[i, v] = d.loc[i, v] + k * mad * rng.choice([-1, 1])
    if err == "missing":
        b, s = b.drop(columns=v), s.drop(columns=v)
    return b, s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weeks", type=int, default=40)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--part", type=int, default=0, help="run only part i of --parts (to split a long run)")
    ap.add_argument("--parts", type=int, default=1)
    ap.add_argument("--merge", action="store_true", help="merge the part files and print the table")
    ap.add_argument("--resume", action="store_true", help="carry on a part stopped by a time limit, with the same random "
                    "draws (checkpoint after each week, outside the project folder)")
    ap.add_argument("--clean", action="store_true", help="no injection: run the checks on every week (false alarms)")
    a = ap.parse_args()
    if a.merge:  # every part file on disk must be merged, no more, no less
        motif = "semaines_propres_part" if a.clean else "resultats_entrees_part"
        n_ = len([f for f in os.listdir(ICI) if f.startswith(motif) and f.endswith(".csv")])
        if n_ != a.parts:
            raise SystemExit(f"{n_} part files on disk ({motif}*.csv) but --parts {a.parts}: give the right --parts")
    if a.clean and a.merge:  # the clean weeks of every part in one file
        s = pd.concat([pd.read_csv(os.path.join(ICI, f"semaines_propres_part{i}.csv"), sep=";", dtype=str)
                       for i in range(a.parts)], ignore_index=True)
        s.to_csv(os.path.join(ICI, "semaines_propres.csv"), sep=";", index=False)
        return print(s.check.value_counts().to_string())
    if a.clean:
        brut = ch.bases(NC, "")
        jours = [d for d in sorted(brut) if "2021-01-01" <= d <= "2026-12-01"]
        tmp = tempfile.mkdtemp(prefix="injection_")
        al = pd.concat([lancer(j, tmp) for k, j in enumerate(jours) if k % a.parts == a.part], ignore_index=True)
        al.to_csv(os.path.join(ICI, f"semaines_propres_part{a.part}.csv"), sep=";", index=False)
        return print(al.check.value_counts().to_string())
    if a.merge:
        r = pd.concat([pd.read_csv(os.path.join(ICI, f"resultats_entrees_part{i}.csv"), sep=";") for i in range(a.parts)],
                      ignore_index=True)
        r.to_csv(os.path.join(ICI, "resultats_entrees.csv"), sep=";", index=False)
        return tableau(r)
    rng = np.random.default_rng(a.seed)
    cat, modeles = ch.lire(NC)
    series = sorted(modeles)
    brut, cvs = ch.bases(NC, ""), ch.bases(NC, "_sa")
    jours = sorted(d for d in brut if d in cvs and "2021-01-01" <= d <= "2026-12-01")
    tirage = sorted(rng.choice(jours, size=min(a.weeks, len(jours)), replace=False))
    rng = np.random.default_rng([a.seed, a.part])  # each part draws its own errors and series
    tirage = [j for k, j in enumerate(tirage) if k % a.parts == a.part]
    tmp = tempfile.mkdtemp(prefix="injection_")
    lignes, faits = [], []
    import hashlib
    empreinte = hashlib.sha256()  # a checkpoint only serves the same code, configuration and errors
    racine_ = os.path.dirname(ch.__file__)  # the checks, the modules they import, the configuration, the external
    noms_ = ["controle_hebdo.py", "propositions.py", "copie_corrigee.py", "suivi_alertes.py", "detecteur_foret.py",
             "config_controles.json", "sources/calendrier_publications.csv", "sources/revisions_annuelles.csv",
             "sources/groupes_series.csv"]  # parameters, the production catalogue and model list, this script
    for f_ in [os.path.join(racine_, n) for n in noms_ if os.path.exists(os.path.join(racine_, n))] + [
            os.path.join(NC, "nowcast_data_update", "helper", "catalog.csv"),
            os.path.join(NC, "update_unctad_nowcasts", "parameters.csv"), __file__]:
        with open(f_, "rb") as h:
            empreinte.update(h.read())
    empreinte.update(repr(ERREURS).encode())
    reprise = os.path.join(os.path.expanduser("~"), "reprise_injection",
                           f"s{a.seed}_w{a.weeks}_p{a.part}of{a.parts}_{empreinte.hexdigest()[:12]}.pkl")
    if a.resume and os.path.exists(reprise):
        import pickle
        with open(reprise, "rb") as f:
            faits, lignes, etat_rng = pickle.load(f)
        rng.bit_generator.state = etat_rng
        print(f"resumed: {len(faits)} weeks already done", flush=True)
    for jour in tirage:
        if jour in faits:
            continue
        veille = [d for d in sorted(cvs) if d < jour][-1]
        b0 = lire(brut[jour], parse_dates=["date"])
        s0 = lire(cvs[jour], parse_dates=["date"])
        s1 = lire(cvs[veille], parse_dates=["date"])
        base = lancer(jour, tmp)  # clean run of the same week
        # model inputs with at least one new month this week and 36+ observations
        elig = []
        for v in series:
            if v not in s0 or v not in s1 or v not in b0:
                continue
            x, p = s0.set_index("date")[v].dropna(), s1.set_index("date")[v].dropna()
            nv = x.index.difference(p.index)
            if len(nv) and len(x) >= 36:
                niveau = str(cat.at[v, "transformation"]).startswith("growthr")
                c = x.pct_change(fill_method=None) if niveau else x.diff()
                h = c[(c.index < nv.min()) & (c.index >= nv.min() - pd.DateOffset(years=10))].dropna()
                mad = (h - h.median()).abs().median() * 1.4826
                if mad > 0 and (nv.max() - pd.DateOffset(years=2)) in x.index:
                    elig.append((v, nv.max(), mad, niveau))
        if not elig:
            continue
        for err in ERREURS:
            pool = [e for e in elig if e[3]] if err.startswith("scale") or err == "zero" else elig
            if not pool:
                continue
            v, nouv, mad, niveau = pool[rng.integers(len(pool))]
            deja = set(base.loc[base.series == v, "check"])
            b, s = injecter(err, b0, s0, v, nouv, mad, niveau, rng)
            REMPLACE.clear()
            REMPLACE[brut[jour]], REMPLACE[cvs[jour]] = b, s
            try:
                al = lancer(jour, tmp)
            finally:
                REMPLACE.clear()
            nouvelles = set(al.loc[al.series == v, "check"]) - deja
            autres = len(al[al.series != v]) - len(base[base.series != v])
            lignes.append({"week": jour, "error": err, "series": v, "month": f"{nouv:%Y-%m}",
                           "level_series": niveau, "already_flagged": ", ".join(sorted(deja)),
                           "new_checks": ", ".join(sorted(nouvelles)), "detected": bool(nouvelles),
                           "expected_check": ATTENDU.get(err, ""),
                           "expected_found": ATTENDU.get(err, "") in nouvelles if err in ATTENDU else None,
                           "other_series_alert_change": autres})
        print(jour, len(lignes), flush=True)
        if a.resume:
            import pickle
            faits.append(jour)
            os.makedirs(os.path.dirname(reprise), exist_ok=True)
            with open(reprise + ".tmp", "wb") as f:
                pickle.dump((faits, lignes, rng.bit_generator.state), f)
            os.replace(reprise + ".tmp", reprise)
    r = pd.DataFrame(lignes)
    nom = "resultats_entrees.csv" if a.parts == 1 else f"resultats_entrees_part{a.part}.csv"
    r.to_csv(os.path.join(ICI, nom), sep=";", index=False)
    if a.resume and os.path.exists(reprise):
        os.remove(reprise)  # done: a later run starts again from the first week
    tableau(r)


def tableau(r):
    t = r.groupby("error", sort=False).agg(trials=("detected", "size"), detected=("detected", "mean"),
                                           expected_check=("expected_found", lambda x: x.dropna().mean() if x.notna().any() else np.nan))
    print(t.round(2).to_string())
    print("alerts on other series changed in", (r.other_series_alert_change != 0).sum(), "trials")


if __name__ == "__main__":
    main()
