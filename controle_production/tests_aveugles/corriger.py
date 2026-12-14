"""Scores a blind test (03.12.2026): compares the alerts of lancer_aveugle.py with the sealed answer key.
Run it only AFTER lancer_aveugle.py has written alertes_aveugles.csv.

Answer key <set>/CLE_SCELLEE.csv, one row per injected error:
  case_id;side;target;period;error_kind;size;description;how_it_could_happen
  side: inputs or outputs. target: series code (inputs), production target code such as x_world (outputs), or ALL.
  period: for outputs, the target period as in the production file (for example 2023-12-01); empty otherwise.
An error is caught if the case has a new alert (compared with the clean run of the same week) on its target. A
whole-file error (target ALL) is caught by a file-level alert, or by an alert on a target that no other error hit.
New alerts on targets with no injected error are listed apart (collateral alerts or false alarms).
Usage: python3 corriger.py entrees   (or sorties)   -> <set>/resultats_correction.csv and a summary
"""
import os, sys
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
PROD = os.path.dirname(ICI)
sys.path.insert(0, os.path.dirname(ICI))
import controle_sorties as cs  # noqa: E402


def cible_sortie(code, periode):
    n = cs.CODE_PROD.get(code, code)
    return f"{cs.NOMS.get(n, n)} {cs.periode(n, periode)}" if periode else cs.NOMS.get(n, n)


def main():
    jeu = os.path.join(ICI, sys.argv[1])
    cle = pd.read_csv(os.path.join(jeu, "CLE_SCELLEE.csv"), sep=";", dtype=str, keep_default_na=False)
    f_al = os.path.join(jeu, "alertes_aveugles.csv")
    # a run of lancer_aveugle.py that stops early (time limit) leaves the previous alerts file: never score it silently
    # (06.12.2026: a "rerun" of 05.12.2026 scored the alerts of 04.12.2026)
    code = [os.path.join(PROD, f) for f in os.listdir(PROD) if f.endswith(".py")] + [os.path.join(PROD, "config_controles.json")] \
        + [os.path.join(ICI, "lancer_aveugle.py")]
    if os.path.getmtime(f_al) < max(os.path.getmtime(f) for f in code):
        sys.exit(f"{f_al} is older than the checks' code or configuration: run lancer_aveugle.py again first.")
    al = pd.read_csv(f_al, sep=";", dtype=str, keep_default_na=False)
    man = pd.read_csv(os.path.join(jeu, "manifest.csv"), sep=";", dtype=str)
    lignes, utilisees = [], set()
    for i, e in cle.iterrows():
        a = al[al.case_id == e.case_id]
        if e.target.upper() == "ALL":  # whole-file error: a file-level alert, or one on a target no other error hit
            autres = set(cle[(cle.case_id == e.case_id) & (cle.target.str.upper() != "ALL")].target)
            autres_noms = {cible_sortie(t, "") for t in autres}
            vu = a[a.target.str.startswith("ALL") | (~a.target.isin(autres) & ~a.target.str.split(" 20").str[0].isin(autres_noms))]
        elif e.side == "outputs":
            c = cible_sortie(e.target, e.period)
            vu = a[(a.side == "outputs") & (a.target.str.startswith(c) | (a.target.str.strip() == cs.NOMS.get(cs.CODE_PROD.get(e.target, e.target), e.target)))]
        else:
            vu = a[(a.side == "inputs") & (a.target == e.target)]
        utilisees |= set(vu.index)
        lignes.append({**e.to_dict(), "caught": len(vu) > 0, "checks": ", ".join(sorted(set(vu.check)))})
    r = pd.DataFrame(lignes)
    r.to_csv(os.path.join(jeu, "resultats_correction.csv"), sep=";", index=False)
    autres = al.drop(index=list(utilisees))
    autres.to_csv(os.path.join(jeu, "alertes_hors_cle.csv"), sep=";", index=False)
    pieges = sorted(set(man.case_id) - set(cle.case_id))
    print(f"{len(cle)} injected errors in {cle.case_id.nunique()} cases; {len(pieges)} clean decoy cases")
    print(f"caught: {r.caught.sum()} of {len(r)} ({r.caught.mean():.0%})")
    print(r.groupby("error_kind").caught.agg(["size", "sum"]).rename(columns={"size": "errors", "sum": "caught"}).to_string())
    print(f"new alerts outside the key: {len(autres)} (of which in decoy cases: {autres.case_id.isin(pieges).sum()})")
    crash = al[al.check == "CHECK CRASHED"]
    if len(crash):
        print(f"checks that crashed: {len(crash)} in cases {sorted(set(crash.case_id))}")


if __name__ == "__main__":
    main()
