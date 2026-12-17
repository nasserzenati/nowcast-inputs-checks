"""Weekly watch-only pass on Daniel's delivery (16.12.2026): the checks report, they never block or change anything.

Run after `livraison.py` has filed the week. In order (the steps of PASSAGE_08-12.md):
  1. refuses to run if a check still under tuning is switched on in config_controles.json
     (unusual_zero = Z1, long_repeat = R10, windows_in_periods = W: off until the bench decides)
  2. python3 controle_hebdo.py                     input checks on the production delivery (updates the follow-up)
  3. python3 comparer_sources.py                   production inputs against the public collection
  4. python3 controle_sorties.py --source production   output checks on nowcast_data_output.csv
  5. adds the week to observation/bilan_hebdo.csv: alerts per side and check (all, new), and the verdicts of
     journal_revue.csv once written; the minutes spent reading are typed in by hand (column reading_minutes)
The model keeps reading the original files: nothing here corrects or replaces an input.

Usage (from controle_production/):  python3 passage_observation.py [--date YYYY-MM-DD]   (default: latest filed week)
                                    python3 passage_observation.py --bilan-seulement      (only rebuild the summary)
"""
import argparse, glob, json, os, re, subprocess, sys
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(ICI), "sharepoint", "nowcasts", "nowcast_data_update", "output")
RAPPORTS = os.path.join(ICI, "rapports")
OBS = os.path.join(ICI, "observation")
BILAN = os.path.join(OBS, "bilan_hebdo.csv")
JOURNAL = os.path.join(ICI, "journal_revue.csv")
EN_REGLAGE = {"unusual_zero": "Z1", "long_repeat": "R10", "windows_in_periods": "W"}
VERDICTS = ["error", "real change", "known issue", "false alarm"]


def garde_fou():
    c = json.load(open(os.path.join(ICI, "config_controles.json")))["inputs"]
    allumes = [f"{nom} ({cle})" for cle, nom in EN_REGLAGE.items() if c.get(cle)]
    if allumes:
        sys.exit(f"REFUSED: checks still under tuning are on in config_controles.json: {', '.join(allumes)}")


def lancer(args):
    print("\n$ python3 " + " ".join(args), flush=True)
    r = subprocess.run([sys.executable] + args, cwd=ICI)
    if r.returncode not in (0, 1):  # 1 = alerts found (normal); anything else = the check could not run
        sys.exit(f"stopped: {args[0]} ended with code {r.returncode}")


def fichiers_semaine(jour):
    """Alert files of the week for the production side: (side, path)."""
    return [("inputs", os.path.join(RAPPORTS, f"alerts_{jour}.csv")),
            ("sources", os.path.join(RAPPORTS, f"sources_alerts_{jour}.csv")),
            ("outputs", os.path.join(RAPPORTS, f"outputs_alerts_{jour}_production.csv"))]


def bilan():
    """One line per week, side and check, rebuilt from the alert files and the review log (never by hand, except
    reading_minutes, which is kept)."""
    semaines = sorted({os.path.basename(f)[7:17] for f in glob.glob(os.path.join(RAPPORTS, "alerts_20??-??-??.csv"))})
    semaines = [s for s in semaines if s >= "2026-12-08"]  # first real pass with Daniel's delivery: 08.12.2026
    j = pd.read_csv(JOURNAL, sep=";", dtype=str) if os.path.exists(JOURNAL) else pd.DataFrame(columns=["side", "check", "target", "verdict", "date"])
    lignes = []
    for s in semaines:
        for cote, p in fichiers_semaine(s):
            if not os.path.exists(p):
                lignes.append({"week": s, "side": cote, "check": "(no report)", "alerts": None})
                continue
            a = pd.read_csv(p, sep=None, engine="python", dtype=str)
            if a.empty:
                lignes.append({"week": s, "side": cote, "check": "(none)", "alerts": 0, "new": 0})
                continue
            col_c = "check" if "check" in a else a.columns[1]
            # the review log names an output alert by its target ("Services 2026Q4"), an input alert by its series
            ordre = ("target", "series", "nowcast") if cote == "outputs" else ("series", "target", "nowcast")
            col_s = next((c for c in ordre if c in a), None)
            for chk, g in a.groupby(col_c):
                l = {"week": s, "side": cote, "check": chk, "alerts": len(g),
                     "new": int((g["status"] == "new").sum()) if "status" in g else None}
                # verdicts written for these alerts (same side, check and series), at the latest verdict before next week
                jj = j[(j.side == cote) & (j.check == chk)]
                if col_s:
                    jj = jj[jj.target.isin(g[col_s].dropna())]
                for v in VERDICTS:
                    l[v.replace(" ", "_")] = int(jj.drop_duplicates("target", keep="last").verdict.eq(v).sum())
                l["no_verdict"] = l["alerts"] - sum(l[v.replace(" ", "_")] for v in VERDICTS)
                lignes.append(l)
    b = pd.DataFrame(lignes)
    os.makedirs(OBS, exist_ok=True)
    if os.path.exists(BILAN):  # keep the minutes typed in by hand
        ancien = pd.read_csv(BILAN, dtype=str)
        if "reading_minutes" in ancien:
            m = ancien.dropna(subset=["reading_minutes"]).drop_duplicates("week").set_index("week")["reading_minutes"]
            b["reading_minutes"] = b.week.map(m)
    if "reading_minutes" not in b:
        b["reading_minutes"] = None
    b.to_csv(BILAN, index=False)
    print(f"\n{BILAN}: {len(b)} lines, weeks {', '.join(semaines)}")
    print(b.groupby(["week", "side"])[["alerts", "new", "no_verdict"]].sum().to_string())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--bilan-seulement", action="store_true")
    a = ap.parse_args()
    if not a.bilan_seulement:
        garde_fou()
        derniere = sorted(f[:10] for f in os.listdir(OUT) if re.match(r"\d{4}-\d{2}-\d{2}_database\.csv$", f))[-1]
        jour = a.date or derniere
        date_arg = [] if jour == derniere else ["--date", jour]  # latest week: the real follow-up is updated
        lancer(["controle_hebdo.py"] + date_arg)
        lancer(["comparer_sources.py"] + date_arg)
        lancer(["controle_sorties.py", "--source", "production"] + date_arg)
    bilan()
