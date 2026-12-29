"""IN-26: each input series against its backup source, every week (14.12.2026). Public data only.

The backup sources (collecte_entrees/catalogue_series.csv, columns backup_*; rule: never used automatically) are
downloaded again each week by collecte_entrees/tester_sources_secours.py, which keeps, month by month, the growth rate
(or change, for surveys) of the collected series ("a") and of each candidate ("c") in
collecte_entrees/archive/tests_acces/<date>/comparaisons/<id>__<source>.csv. For each series whose backup is
"validé" (correlation >= 0.9), this script takes the best-correlated candidate and:
  - differs from the backup source: over the last `backup_recent_months` common months, the gap between the two growth
    rates is unusual against the series' own past gaps (robust z >= `backup_robust_z`, median and MAD of the gaps since
    2010, at least `backup_min_common` months) and at least `backup_min_gap_typical_changes` of the series' typical
    change (rounding between two copies of one source is not a gap). Severity 2: a question for the source, not a confirmed error.
    When the backup has been an identical copy so far, z cannot be computed: any recent gap of that size counts
    (config: backup_identical_copies, on since 22.12.2026);
  - backup source ahead (information): the backup already has a month the collection does not have yet.
Writes rapports/backup_alerts_<date>.csv and rapports/backup_check_<date>.md (date of the backup download).
Usage:  python3 comparer_secours.py [--date YYYY-MM-DD]
"""
import argparse, glob, json, os, re

import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
COLLECTE = os.path.join(os.path.dirname(ICI), "collecte_entrees")
TESTS = os.path.join(COLLECTE, "archive", "tests_acces")
with open(os.path.join(ICI, "config_controles.json")) as _f:
    K = json.load(_f)["inputs"]
COLONNES = ["date", "check", "series", "name", "month", "detail", "severity", "backup_source"]


def derniere_date(avant=None):
    dates = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(TESTS, "*", "comparaisons")))
    dates = [d for d in dates if avant is None or d <= avant]
    return dates[-1] if dates else None


def comparer(jour, cat, tests, dossier=None, bilan=None):
    """Alerts for the backup download of `jour`. cat: collection catalogue (index id); tests: sources_secours.csv;
    dossier: folder of the month-by-month comparisons (default: that of the download; tests use a temporary one); bilan: a dict that
    receives the series judged, by "gaps" (robust z) or "identical copy"."""
    dossier = dossier or os.path.join(TESTS, jour, "comparaisons")
    al = []
    valides = cat[cat.backup_status == "validé"]
    for sid in valides.index:
        cand = tests[(tests.id == sid) & tests.correlation.notna()].sort_values("correlation", ascending=False)
        fichiers = sorted(glob.glob(os.path.join(dossier, f"{sid}__*.csv")))
        if not len(cand) or not fichiers:
            continue
        source = cand.iloc[0].source_secours
        attendu = f"{sid}__{re.sub(r'[^a-z0-9]+', '_', source.lower()).strip('_')}.csv"  # as tester_sources_secours.py names it
        f = next((x for x in fichiers if os.path.basename(x) == attendu), None)
        if f is None:
            continue
        d = pd.read_csv(f, sep=";", index_col="periode")
        d.index = d.index.astype(str)
        nom = cat.at[sid, "series"]
        commun = d.dropna()
        if len(commun) < K["backup_min_common"]:
            continue
        ecart = commun.a - commun.c
        recents = ecart.iloc[-K["backup_recent_months"]:]
        passe = ecart.iloc[:-K["backup_recent_months"]]
        mad = np.median(np.abs(passe - passe.median())) * 1.4826
        pct = commun.a.abs().median() < 0.5  # growth rates (fractions) rather than changes of a survey balance
        fmt = (lambda v: f"{100 * v:+.2f}%") if pct else (lambda v: f"{v:+.2f}")
        # and the gap must matter for the series: at least backup_min_gap_typical_changes of its typical change (two
        # copies of the same source differ by rounding only, which a near-zero MAD would turn into huge z)
        typique = np.median(np.abs(commun.a - commun.a.median())) * 1.4826
        # 21.12.2026: a backup that has been an identical copy so far (mad 0) was never checked, since z cannot be
        # computed; with backup_identical_copies (on since 22.12.2026), any recent gap that matters for the series counts
        copie = mad == 0 and K.get("backup_identical_copies", False)
        if mad > 0 or copie:
            if bilan is not None:
                bilan[sid] = "gaps" if mad > 0 else "identical copy"
            for m, e in recents.items():
                z = (e - passe.median()) / mad if mad > 0 else (np.inf if e != passe.median() else 0.0)
                if abs(z) >= K["backup_robust_z"] and abs(e - passe.median()) >= K["backup_min_gap_typical_changes"] * typique:
                    al.append({"date": jour, "check": "differs from the backup source", "series": sid, "name": nom,
                               "month": m, "severity": 2, "backup_source": source,
                               "detail": f"{'growth' if pct else 'change'} {fmt(commun.at[m, 'a'])} in the collection against "
                                         f"{fmt(commun.at[m, 'c'])} at {source} "
                                         + (f"(gap robust z {z:+.1f}, {len(passe)} months of past gaps)" if mad > 0 else
                                            f"(identical copy over the {len(passe)} months before)")})
        dern_a, dern_c = d.a.dropna().index.max(), d.c.dropna().index.max()
        if dern_c > dern_a:
            al.append({"date": jour, "check": "backup source ahead", "series": sid, "name": nom, "month": dern_c,
                       "severity": 1, "backup_source": source,
                       "detail": f"{source} already has {dern_c}; the collection stops at {dern_a}"})
    return pd.DataFrame(al, columns=COLONNES)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="backup download to use (default: latest)")
    a = ap.parse_args()
    jour = derniere_date(a.date)
    if not jour:
        raise SystemExit("No backup download yet: run collecte_entrees/tester_sources_secours.py")
    cat = pd.read_csv(os.path.join(COLLECTE, "catalogue_series.csv"), sep=";", dtype=str, keep_default_na=False).set_index("id")
    tests = pd.read_csv(os.path.join(TESTS, jour, "sources_secours.csv"), sep=";")
    juges = {}
    al = comparer(jour, cat, tests, bilan=juges)
    os.makedirs(os.path.join(ICI, "rapports"), exist_ok=True)
    al.to_csv(os.path.join(ICI, "rapports", f"backup_alerts_{jour}.csv"), sep=";", index=False)
    n = int((cat.backup_status == "validé").sum())
    lignes = [f"# Input series against their backup sources – download of {jour}", "",
              f"{n} series have a validated backup source (public, never used automatically). "
              "A gap is a question for the source, not a confirmed error.",
              f"Compared this time: {len(juges)} of {n}, of which {list(juges.values()).count('identical copy')} whose backup "
              "was an identical copy until now (any gap that matters is flagged).", "",
              f"- Differs from the backup source: {(al.check == 'differs from the backup source').sum()}",
              f"- Backup source ahead: {(al.check == 'backup source ahead').sum()}", ""]
    if len(al):
        lignes += ["| Series | Check | Month | Detail |", "|---|---|---|---|"]
        lignes += [f"| {r['name']} | {r.check} | {r.month} | {r.detail} |" for _, r in al.iterrows()]
    else:
        lignes.append("No gap with the backup sources.")
    with open(os.path.join(ICI, "rapports", f"backup_check_{jour}.md"), "w") as f:
        f.write("\n".join(lignes) + "\n")
    print("\n".join(lignes[:8]))


if __name__ == "__main__":
    main()
