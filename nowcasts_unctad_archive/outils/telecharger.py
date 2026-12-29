"""Télécharge la dernière publication des nowcasts sur UNCTADstat, sans passer par le bouton CSV (14.12.2026).

La page https://unctadstat.unctad.org/EN/Nowcasts.html lit des fichiers fixes, publics :
  Nowcasts/index.json                       périodes disponibles, période par défaut, nowcasts annuels (PIB)
  Nowcasts/dictionary.csv                   code de série -> nom affiché
  Nowcasts/<code>/<code>-<année>-<trim>.csv un fichier par nowcast trimestriel (x_merch_vol, x_merch_val, x_serv)
  Nowcasts/gdp/gdp-<année>.csv              le PIB annuel
Ces fichiers ont un autre format que le CSV du bouton « Download » (codes au lieu des noms, point décimal, dates
m/j/aaaa, pas de pied de page). Le script :
  1. télécharge index.json, dictionary.csv et les fichiers de la période en cours, plus ceux de la période précédente
     tant qu'elle est encore mise à jour (même dernière semaine que la période en cours), et ceux de la période
     suivante dès que le site la publie (23.12.2026 : le T1 2027 est en ligne depuis la semaine du 08.12, alors que la
     période par défaut du site est encore le T4 2026) ;
  2. date la publication par la dernière semaine des fichiers de la période en cours ; si raw/<date>/ existe déjà,
     ne fait rien (règle 3 du README : une mise à jour archivée n'est jamais retéléchargée) ;
  3. garde les fichiers du site tels quels dans raw/<date>/source/ (jamais modifiés) ;
  4. écrit à côté, dans raw/<date>/, la même table au format du bouton « Download » (<date>_<nowcast>_<période>.csv,
     séparateur ;, virgule décimale, pied de page avec « Last updated »), pour que l'archive, ses contrôles et
     l'application les lisent sans changement ; le manifest note que ce fichier est converti et d'où il vient.
Puis lancer outils/mettre_a_jour.py, qui contrôle les colonnes, l'addition des news et le passé non réécrit.

Usage (depuis le dossier de l'archive) :  python3 outils/telecharger.py [--dry-run]
"""
import argparse, csv, hashlib, io, json, os, sys
from datetime import date, datetime

import pandas as pd
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://unctadstat.unctad.org/Nowcasts/"
UA = {"User-Agent": "Mozilla/5.0 (research archive of public statistics)"}
CODES = {"x_merch_vol": ("merch_vol", "trade in merchandise (volumes)"),
         "x_merch_val": ("merch_val", "trade in merchandise (values)"),
         "x_serv": ("serv", "trade in services"),
         "gdp": ("gdp", "GDP")}


# GDP is no longer shown on the page since the release of 10 November 2026: it is not part of what is published, so it is
# not downloaded.
NON_PUBLIES = {"gdp"}


def get(chemin):
    r = requests.get(BASE + chemin, headers=UA, timeout=60)
    r.raise_for_status()
    return r.content


def table(contenu):
    d = pd.read_csv(io.BytesIO(contenu), dtype=str, keep_default_na=False, encoding="utf-8-sig")
    d["_date"] = pd.to_datetime(d.date_forecast, format="%m/%d/%Y")
    return d


def convertir(d, noms, titre, maj):
    """The same table in the layout of the « Download » CSV."""
    cols = [c for c in d.columns if c not in ("date_forecast", "_date")]
    entete = ["DateTime"] + [noms.get(c, c) for c in cols]
    lignes = [";".join(f'"{h}"' for h in entete)]
    for _, r in d.sort_values("_date").iterrows():
        vals = [f'"{r._date:%Y-%m-%d} 00:00:00"'] + [r[c].replace(".", ",") for c in cols]
        lignes.append(";".join(vals))
    pied = [f'#,"Nowcasts: {titre}"', '#,"All values expressed in percentage"', '#,"Source: UNCTADstat"',
            '#,"Detailed information can be found on UNCTADstat at https://unctadstat.unctad.org/EN/Nowcasts.html."',
            f'#,"Last updated: {maj:%b} {maj.day}, {maj.year}"']
    return "\n".join(lignes + pied) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="download and report, write nothing")
    a = ap.parse_args()
    index_b, dico_b = get("index.json"), get("dictionary.csv")
    index = json.loads(index_b)
    dico = pd.read_csv(io.BytesIO(dico_b), header=None, dtype=str, encoding="utf-8-sig")
    noms = dict(zip(dico[0], dico[1]))
    an, tr = int(index["defaultPeriod"]["year"]), int(index["defaultPeriod"]["quarter"])
    prec = (an, tr - 1) if tr > 1 else (an - 1, 4)
    suiv = (an, tr + 1) if tr < 4 else (an + 1, 1)
    annuels = set(index.get("yearly", []))
    fichiers = {}  # (code, period label) -> (site path, content, table)
    for code in index["series"]:
        if code in NON_PUBLIES:
            continue
        if code not in CODES:
            sys.exit(f"Unknown nowcast on the site: {code} (add it to CODES)")
        periodes = [(an, None), (an - 1, None)] if code in annuels else [(an, tr), prec, suiv]
        for i, (y, q) in enumerate(periodes):
            chemin = f"{code}/{code}-{y}.csv" if q is None else f"{code}/{code}-{y}-{q}.csv"
            try:
                c = get(chemin)
            except requests.HTTPError as e:
                if i == 0 or e.response is None or e.response.status_code != 404:
                    raise  # only "no such file" is normal, for the previous or the next period
                continue
            fichiers[(code, str(y) if q is None else f"{y}Q{q}", i)] = (chemin, c, table(c))
    courants = [t for (code, _, i), (_, _, t) in fichiers.items() if i == 0]
    maj = max(t._date.max() for t in courants).date()
    garder = {k: v for k, v in fichiers.items() if k[2] == 0 or v[2]._date.max().date() == maj}
    dossier = os.path.join(ROOT, "raw", maj.isoformat())
    print(f"Latest release on UNCTADstat: {maj} ({len(garder)} files: "
          + ", ".join(f"{CODES[k[0]][0]} {k[1]}" for k in sorted(garder)) + ")")
    if os.path.exists(dossier):
        print(f"Already archived: raw/{maj} (nothing written).")
        return
    if a.dry_run:
        print("--dry-run: nothing written.")
        return
    os.makedirs(os.path.join(dossier, "source"))
    for nom, contenu in [("index.json", index_b), ("dictionary.csv", dico_b)]:
        open(os.path.join(dossier, "source", nom), "wb").write(contenu)
    man_path = os.path.join(ROOT, "manifest.csv")
    man = pd.read_csv(man_path, dtype=str)
    lignes = []
    for (code, per, _), (chemin, contenu, t) in sorted(garder.items()):
        open(os.path.join(dossier, "source", os.path.basename(chemin)), "wb").write(contenu)
        nowcast, titre = CODES[code]
        rel = f"raw/{maj}/{maj}_{nowcast}_{per}.csv"
        with open(os.path.join(ROOT, rel), "w", encoding="utf-8") as f:
            f.write(convertir(t, noms, titre, maj))
        lignes.append({"fichier_archive": rel,
                       "nom_original": f"{BASE}{chemin} (site file, converted to the Download layout; original in "
                                       f"raw/{maj}/source/)",
                       "maj_unctad": maj.isoformat(), "nowcast": nowcast, "periode_cible": per,
                       "recu_le": date.today().isoformat(),
                       "sha256": hashlib.sha256(open(os.path.join(ROOT, rel), "rb").read()).hexdigest()})
    pd.concat([man, pd.DataFrame(lignes)], ignore_index=True).to_csv(man_path, index=False, quoting=csv.QUOTE_MINIMAL)
    print(f"Written: raw/{maj}/ ({len(lignes)} files) and raw/{maj}/source/. Now run outils/mettre_a_jour.py.")


if __name__ == "__main__":
    main()
