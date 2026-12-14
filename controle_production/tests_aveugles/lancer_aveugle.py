"""Blind test of the checks (03.12.2026): runs the checks, unchanged, on test cases prepared by someone else.

A test case is a folder <set>/cases/<case_id>/fichiers/ that mirrors, from the project root, the production files
that were changed (for example fichiers/sharepoint/nowcasts/nowcast_data_update/output/2024-05-07_database.csv).
<set>/manifest.csv lists case_id;week. The answer key (<set>/CLE_SCELLEE.csv) is NOT read here.

For each case, the input checks (controle_hebdo.py) and the output checks (controle_sorties.py) run twice on that week:
on the original files, then with the case files read in their place (in memory; nothing is copied over the originals).
Writes <set>/alertes_aveugles.csv: every alert of the run on the case files that is not in the clean run.
Usage: python3 lancer_aveugle.py entrees   (or sorties)
"""
import contextlib, io, os, sys, tempfile
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
PROD = os.path.dirname(ICI)
RACINE = os.path.dirname(PROD)
NC = os.path.join(RACINE, "sharepoint", "nowcasts")
sys.path.insert(0, PROD)
import controle_hebdo as ch  # noqa: E402
ch.C["forest_mode"] = "off"  # these tests measure the rules; the forest is evaluated on its own (IN-41)
import controle_sorties as cs  # noqa: E402

_lire = pd.read_csv
REMPLACE = {}  # real path of an original file -> path of the case file read in its place


_CACHE = {}  # original files never change during a run: read once


def lire(chemin, *args, **kw):
    if not isinstance(chemin, (str, os.PathLike)):  # a buffer (e.g. a file read as text): nothing to replace
        return _lire(chemin, *args, **kw)
    c = str(chemin)
    vrai = os.path.realpath(c)
    if vrai in REMPLACE:
        return _lire(REMPLACE[vrai], *args, **kw)
    if args or callable(kw.get("usecols")):
        return _lire(c, *args, **kw)
    cle = (vrai, repr(sorted(kw.items())))
    if cle not in _CACHE:
        _CACHE[cle] = _lire(c, **kw)
    return _CACHE[cle].copy()


pd.read_csv = lire  # both check modules read through pandas: the case files are read in place of the originals


def lire_texte(chemin):  # the corrected copy reads the databases as text: the case files there too (06.12.2026)
    vrai = os.path.realpath(str(chemin))
    with open(REMPLACE.get(vrai, chemin), newline="") as g:
        return g.read()


ch.copie_corrigee.lire_texte = lire_texte


def executer(semaine, tmp):
    """Both checks for one week; returns their alerts in one table."""
    sortie = []
    ch.ICI, cs.ICI = tmp, tmp
    with contextlib.redirect_stdout(io.StringIO()):
        sys.argv = ["controle_hebdo.py", "--nowcasts", NC, "--date", semaine]
        try:
            ch.main()
            a = _lire(os.path.join(tmp, "rapports", f"alerts_{semaine}.csv"), sep=";", dtype=str, keep_default_na=False)
            sortie.append(a.assign(side="inputs", target=a.series)[["side", "check", "target", "detail"]])
        except BaseException as e:  # a check that crashes on bad data is itself a result
            sortie.append(pd.DataFrame([{"side": "inputs", "check": "CHECK CRASHED", "target": "", "detail": repr(e)[:300]}]))
        sys.argv = ["controle_sorties.py", "--source", "production", "--nowcasts", NC, "--date", semaine]
        try:
            cs.main()
            f = os.path.join(tmp, "rapports", f"outputs_alerts_{semaine}_production.csv")
            a = _lire(f, sep=";", dtype=str, keep_default_na=False) if os.path.exists(f) else pd.DataFrame(
                columns=["check", "nowcast", "period", "series", "detail"])
            a["target"] = a.nowcast + " " + a.period
            sortie.append(a.assign(side="outputs")[["side", "check", "target", "detail"]])
        except BaseException as e:
            sortie.append(pd.DataFrame([{"side": "outputs", "check": "CHECK CRASHED", "target": "", "detail": repr(e)[:300]}]))
    return pd.concat(sortie, ignore_index=True)


def main():
    args = list(sys.argv)  # sys.argv is reused to call the checks
    jeu = os.path.join(ICI, args[1])
    man = _lire(os.path.join(jeu, "manifest.csv"), sep=";", dtype=str)
    if len(args) > 3:  # optional: part i of n, to split a long run (python3 lancer_aveugle.py entrees 0 2)
        i, n = int(args[2]), int(args[3])
        man = man.iloc[i::n]
    lignes = []
    for _, cas in man.iterrows():
        tmp = tempfile.mkdtemp(prefix="aveugle_")
        REMPLACE.clear()
        propre = executer(cas.week, tmp)
        dossier = os.path.join(jeu, "cases", cas.case_id, "fichiers")
        for racine, _, fichiers in os.walk(dossier):
            for f in fichiers:
                rel = os.path.relpath(os.path.join(racine, f), dossier)
                REMPLACE[os.path.realpath(os.path.join(RACINE, rel))] = os.path.join(racine, f)
        try:
            teste = executer(cas.week, tmp)
        finally:
            REMPLACE.clear()
        cle = ["side", "check", "target", "detail"]
        neuf = teste.merge(propre, on=cle, how="left", indicator=True)
        neuf = neuf[neuf._merge == "left_only"].drop(columns="_merge")
        print(f"{cas.case_id} {cas.week}: {len(neuf)} new alerts", flush=True)
        lignes.append(neuf.assign(case_id=cas.case_id, week=cas.week)[["case_id", "week"] + cle])
    nom = "alertes_aveugles.csv" if len(args) <= 3 else f"alertes_aveugles_part{args[2]}.csv"
    pd.concat(lignes, ignore_index=True).to_csv(os.path.join(jeu, nom), sep=";", index=False)
    if len(args) > 3 and int(args[2]) == int(args[3]) - 1:  # last part: merge all parts
        parts = [os.path.join(jeu, f"alertes_aveugles_part{k}.csv") for k in range(int(args[3]))]
        code = [os.path.join(PROD, f) for f in os.listdir(PROD) if f.endswith(".py")] + \
            [os.path.join(PROD, "config_controles.json"), os.path.abspath(__file__)]
        recent = max(os.path.getmtime(f) for f in code)
        vieilles = [x for x in parts if os.path.exists(x) and os.path.getmtime(x) < recent]
        if vieilles:  # a part that stopped early leaves its previous file: never merge it (06.12.2026)
            sys.exit(f"parts older than the code, run them again: {', '.join(os.path.basename(x) for x in vieilles)}")
        if all(os.path.exists(x) for x in parts):
            pd.concat([_lire(x, sep=";", dtype=str, keep_default_na=False) for x in parts]).to_csv(
                os.path.join(jeu, "alertes_aveugles.csv"), sep=";", index=False)


if __name__ == "__main__":
    main()
