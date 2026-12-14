"""The corrected copy (IN-43) on the blind-test cases, 06.12.2026.

Each case of a set is run through the input checks (forest off, as lancer_aveugle.py); every cell the corrected copy
changes is compared with the same cell of the original production file (the truth: the cases are production files
with errors added). A change is right when the corrected value is the original one ("value fixed") or when the cell
was wrong in the case and is left empty ("left empty"); it is wrong when it changes a cell that was right.
Decision rule written BEFORE the results: the copy is kept as designed if it makes no wrong change; each wrong change
withdraws the action that made it until it is understood and fixed.
The answer key is read only after the run, to say which errors were corrected.
Usage: python3 copie_aveugle.py entrees [i n]   (part i of n), then python3 copie_aveugle.py entrees --resume
"""
import os, sys, tempfile, contextlib, io
import numpy as np
import pandas as pd

import lancer_aveugle as la  # reads the case files in place of the originals (pd.read_csv replaced)
import copie_corrigee

ch = la.ch


COLS = ["case_id", "series", "month", "file", "action", "original", "corrected", "truth", "verdict"]


assert copie_corrigee.lire_texte is la.lire_texte  # set by lancer_aveugle.py: the copy reads the case files


def valeur(f, date, col):
    d = la._lire(f, dtype=str, keep_default_na=False)
    d.index = pd.to_datetime(d["date"], errors="coerce")
    x = d.loc[d.index == pd.Timestamp(date + "-01"), col] if col in d else pd.Series(dtype=str)
    return x.iloc[0] if len(x) else None


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return np.nan


def main():
    jeu = os.path.join(la.ICI, sys.argv[1])
    sortie = os.path.join(jeu, "copie_corrigee.csv")
    if "--resume" in sys.argv:
        return resume(jeu, sortie)
    man = la._lire(os.path.join(jeu, "manifest.csv"), sep=";", dtype=str)
    if len(sys.argv) > 3:
        i, n = int(sys.argv[2]), int(sys.argv[3])
        man = man.iloc[i::n]
    if os.path.exists(sortie) and os.path.getmtime(sortie) < max(os.path.getmtime(f) for f in code_du_test()):
        sys.exit(f"{sortie} is older than the code: move it away first (never mix results of two versions).")
    if os.path.exists(sortie):  # cases already run
        man = man[~man.case_id.isin(set(la._lire(sortie, sep=";", dtype=str).case_id))]
    out = os.path.join(la.NC, "nowcast_data_update", "output")
    lignes = []
    for _, cas in man.iterrows():
        tmp = tempfile.mkdtemp(prefix="copie_aveugle_")
        la.REMPLACE.clear()
        dossier = os.path.join(jeu, "cases", cas.case_id, "fichiers")
        for racine, _, fichiers in os.walk(dossier):
            for f in fichiers:
                rel = os.path.relpath(os.path.join(racine, f), dossier)
                la.REMPLACE[os.path.realpath(os.path.join(la.RACINE, rel))] = os.path.join(racine, f)
        ch.ICI, ch.ETAT = tmp, os.path.join(tmp, "etat")
        sys.argv_ = sys.argv
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                sys.argv = ["controle_hebdo.py", "--nowcasts", la.NC, "--date", cas.week]
                ch.main()
        except BaseException as e:  # noqa: BLE001
            lignes.append({"case_id": cas.case_id, "series": "", "month": "", "file": "", "action": "CRASH",
                           "verdict": repr(e)[:200]})
            sys.argv = sys.argv_
            continue
        sys.argv = sys.argv_
        j = os.path.join(tmp, "rapports", "corrected", f"{cas.week}_corrections.csv")
        if not os.path.exists(j):
            lignes.append({"case_id": cas.case_id, "series": "", "month": "", "file": "", "action": "none", "verdict": ""})
            continue
        for _, r in la._lire(j, sep=";", dtype=str, keep_default_na=False).iterrows():
            nom = r.file.replace("_corrected", "")
            vrai = valeur(os.path.join(out, nom), r.month, r.series)
            o, c, v = num(r.original), num(r.corrected), num(vrai)
            if r.action == "value fixed":
                ok = pd.notna(v) and np.isclose(c, v, rtol=1e-6)
            else:
                ok = not (pd.notna(v) and np.isclose(o, v, rtol=1e-9))  # the cell was wrong in the case
            lignes.append({"case_id": cas.case_id, "series": r.series, "month": r.month, "file": r.file,
                           "action": r.action, "original": r.original, "corrected": r.corrected, "truth": vrai,
                           "verdict": "right" if ok else "WRONG"})
        print(cas.case_id, "done", flush=True)
    d = pd.DataFrame(lignes).reindex(columns=COLS)
    d.to_csv(sortie, sep=";", index=False, mode="a", header=not os.path.exists(sortie))


def code_du_test():
    return [os.path.join(la.PROD, f) for f in os.listdir(la.PROD) if f.endswith(".py")] + \
        [os.path.join(la.ICI, f) for f in os.listdir(la.ICI) if f.endswith(".py")] + \
        [os.path.join(la.PROD, "config_controles.json")]


def resume(jeu, sortie):
    if os.path.getmtime(sortie) < max(os.path.getmtime(f) for f in code_du_test()):
        sys.exit(f"{sortie} is older than the code: move it away and run copie_aveugle.py again first.")
    d = la._lire(sortie, sep=";", dtype=str, keep_default_na=False)
    cle = la._lire(os.path.join(jeu, "CLE_SCELLEE.csv"), sep=";", dtype=str)
    x = d[~d.action.isin(["none"])]
    print(f"{d.case_id.nunique()} cases; {len(x)} cells changed: {int((x.verdict == 'right').sum())} right, "
          f"{int((x.verdict == 'WRONG').sum())} wrong, {int((x.action == 'CRASH').sum())} crashes")
    if len(x):
        k = cle[cle.side == "inputs"][["case_id", "target", "error_kind"]].rename(columns={"target": "series"})
        print(x.merge(k, on=["case_id", "series"], how="left").to_string(index=False))


if __name__ == "__main__":
    main()
