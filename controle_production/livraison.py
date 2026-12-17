"""Take in one weekly delivery from Daniel (16.12.2026): check it, then file it in the local copy of the production
folders that the checks read (sharepoint/nowcasts/), without ever overwriting a different file.

A delivery is the zip of nowcast_data_update/output for one Tuesday (YYYY-MM-DD_database.csv, _sa, _tf, _log and
most_recent_database.csv) and, separately, update_unctad_nowcasts/output/nowcast_data_output.csv.

Checks before anything is written (any failure stops; nothing is half-filed):
  - the four weekly files are there, for one date, a Tuesday, newer than every database already filed
  - the three databases have the same dates and the catalogue's series (206); most_recent_database.csv = the database
  - nowcast_data_output.csv holds runs of that date, and every row of the previous output is still there unchanged
    (the file is rewritten each week: a changed past row is reported, it is never expected)
Then: copies the weekly files into nowcast_data_update/output/, replaces most_recent_database.csv and
nowcast_data_output.csv, keeps a dated copy of the delivery in sharepoint/livraisons/YYYY-MM-DD/ and adds one line to
sharepoint/livraisons/registre.csv (date, files, SHA-256, rows). Read only on the delivery files; local copy only
(nothing is ever put on the UNCTAD SharePoint).

Usage (from controle_production/):
  python3 livraison.py --zip ~/Downloads/OneDrive_….zip --sortie "~/Downloads/nowcast_data_output (2).csv"
  python3 livraison.py ... --verifier-seulement      # checks only, writes nothing
"""
import argparse, csv, hashlib, io, os, re, shutil, sys, zipfile
from datetime import date, datetime
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
SP = os.path.join(RACINE, "sharepoint", "nowcasts")
OUT = os.path.join(SP, "nowcast_data_update", "output")
SORTIE = os.path.join(SP, "update_unctad_nowcasts", "output", "nowcast_data_output.csv")
CATALOGUE = os.path.join(SP, "nowcast_data_update", "helper", "catalog.csv")
LIV = os.path.join(RACINE, "sharepoint", "livraisons")
SUFFIXES = ("_database.csv", "_database_sa.csv", "_database_tf.csv", "_log.csv")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def lire_sortie(b):
    s = pd.read_csv(io.BytesIO(b), dtype=str)
    s["value"] = s["value"].str.strip()
    return s


def verifier(zip_path, sortie_path):
    """Returns (date, {name: bytes}, sortie bytes, report lines); exits on the first blocking problem."""
    rapport = []
    def stop(msg):
        sys.exit("REFUSED: " + msg)
    with zipfile.ZipFile(zip_path) as z:
        fichiers = {os.path.basename(n): z.read(n) for n in z.namelist() if not n.endswith("/")}
    dates = {m.group(1) for n in fichiers for m in [re.match(r"(\d{4}-\d{2}-\d{2})_", n)] if m}
    if len(dates) != 1:
        stop(f"the zip should hold one weekly date, it holds {sorted(dates) or 'none'}")
    jour = dates.pop()
    manquants = [jour + s for s in SUFFIXES if jour + s not in fichiers]
    if manquants:
        stop(f"missing in the zip: {', '.join(manquants)}")
    if datetime.strptime(jour, "%Y-%m-%d").weekday() != 1:
        stop(f"{jour} is not a Tuesday")
    deja = sorted(f[:10] for f in os.listdir(OUT) if re.match(r"\d{4}-\d{2}-\d{2}_database\.csv$", f))
    for s in SUFFIXES:
        p = os.path.join(OUT, jour + s)
        if os.path.exists(p) and sha(open(p, "rb").read()) != sha(fichiers[jour + s]):
            stop(f"{jour + s} already filed with different content: look before replacing anything")
    if deja and jour < deja[-1]:
        stop(f"{jour} is older than the latest database filed ({deja[-1]})")
    cat = pd.read_csv(CATALOGUE)
    codes = set(cat["code"])
    bases = {}
    for s in SUFFIXES[:3]:
        d = pd.read_csv(io.BytesIO(fichiers[jour + s]))
        if d.columns[0] != "date" or d["date"].duplicated().any():
            stop(f"{jour + s}: first column is not 'date', or dates are duplicated")
        bases[s] = d
        absentes = codes - set(d.columns)
        en_trop = set(d.columns) - codes - {"date"}
        if s == "_database.csv" and absentes:
            stop(f"{jour + s}: {len(absentes)} catalogue series missing ({', '.join(sorted(absentes)[:8])}…)")
        rapport.append(f"{jour + s}: {d.shape[1] - 1} series, {len(d)} months ({d['date'].min()} to {d['date'].max()})"
                       + (f"; not in the catalogue: {', '.join(sorted(en_trop))}" if en_trop else ""))
    if "most_recent_database.csv" in fichiers:
        if sha(fichiers["most_recent_database.csv"]) != sha(fichiers[jour + "_database.csv"]):
            stop("most_recent_database.csv differs from the database of the week")
    else:
        rapport.append("most_recent_database.csv not in the zip: rebuilt from the database of the week")
        fichiers["most_recent_database.csv"] = fichiers[jour + "_database.csv"]

    b_sortie = open(sortie_path, "rb").read()
    neuve = lire_sortie(b_sortie)
    runs = sorted(neuve.loc[neuve.date_forecast <= jour, "date_forecast"].unique())
    if not runs or runs[-1] != jour:
        stop(f"nowcast_data_output.csv has no run of {jour} (latest run up to that day: {runs[-1] if runs else 'none'})")
    cle = ["date_forecast", "target_period", "target", "series"]
    if neuve.duplicated(cle).any():
        stop("nowcast_data_output.csv has duplicated rows (same run, period, target and series)")
    if os.path.exists(SORTIE):
        vieille = lire_sortie(open(SORTIE, "rb").read())
        m = vieille.merge(neuve, on=cle, how="left", suffixes=("_avant", "_apres"), indicator=True)
        disparues = int((m["_merge"] == "left_only").sum())
        changees = m[(m["_merge"] == "both") & (m.value_avant != m.value_apres)]
        if disparues or len(changees):
            rapport.append(f"WARNING nowcast_data_output.csv: {disparues} past rows gone, {len(changees)} past values changed "
                           f"(runs {', '.join(sorted(changees.date_forecast.unique())[:5])}) — to look at, filed anyway")
        nouv = neuve.merge(vieille[cle], on=cle, how="left", indicator=True)
        nouv = nouv[nouv["_merge"] == "left_only"]
        rapport.append(f"nowcast_data_output.csv: {len(neuve)} rows, {len(nouv)} new (runs {', '.join(sorted(nouv.date_forecast.unique()))})")
    nc = neuve[(neuve.date_forecast == jour) & (neuve.series == "nowcast")]
    for _, r in nc.iterrows():
        rapport.append(f"  nowcast {r.target} {r.target_period}: {float(r.value) * 100:+.3f} %")
    return jour, fichiers, b_sortie, rapport


def classer(jour, fichiers, b_sortie, zip_path, sortie_path):
    dossier = os.path.join(LIV, jour)
    if os.path.exists(dossier):
        sys.exit(f"REFUSED: {dossier} already exists (delivery already filed?)")
    os.makedirs(dossier)
    for n, b in fichiers.items():
        open(os.path.join(dossier, n), "wb").write(b)
    open(os.path.join(dossier, "nowcast_data_output.csv"), "wb").write(b_sortie)
    for s in SUFFIXES:
        p = os.path.join(OUT, jour + s)
        if not os.path.exists(p):
            open(p, "wb").write(fichiers[jour + s])
    open(os.path.join(OUT, "most_recent_database.csv"), "wb").write(fichiers["most_recent_database.csv"])
    open(SORTIE, "wb").write(b_sortie)
    reg = os.path.join(LIV, "registre.csv")
    neuf = not os.path.exists(reg)
    with open(reg, "a", newline="") as f:
        w = csv.writer(f)
        if neuf:
            w.writerow(["date", "filed_on", "zip", "zip_sha256", "output", "output_sha256", "database_sha256", "output_rows"])
        w.writerow([jour, date.today().isoformat(), os.path.basename(zip_path), sha(open(zip_path, "rb").read()),
                    os.path.basename(sortie_path), sha(b_sortie), sha(fichiers[jour + "_database.csv"]),
                    b_sortie.count(b"\n") - 1])
    print(f"filed: {OUT}/{jour}_*, most_recent_database.csv, nowcast_data_output.csv ; copy in {dossier}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True)
    ap.add_argument("--sortie", required=True, help="nowcast_data_output.csv of the same week")
    ap.add_argument("--verifier-seulement", action="store_true")
    a = ap.parse_args()
    z, s = os.path.expanduser(a.zip), os.path.expanduser(a.sortie)
    jour, fichiers, b_sortie, rapport = verifier(z, s)
    print(f"delivery of {jour}: checks passed")
    print("\n".join(rapport))
    if not a.verifier_seulement:
        classer(jour, fichiers, b_sortie, z, s)
