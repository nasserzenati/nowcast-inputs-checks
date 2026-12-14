"""Met à jour l'archive après l'ajout de nouveaux fichiers dans raw/.

Usage (depuis le dossier de l'archive) :  python outils/mettre_a_jour.py

Ce que fait le script :
1. Ajoute au manifest les fichiers bruts qui n'y sont pas encore (avec leur empreinte SHA-256).
2. Vérifie qu'aucun fichier déjà archivé n'a été modifié.
3. Contrôle chaque fichier :
   - colonnes conformes à la dernière liste Metadata ;
   - variation hebdomadaire du nowcast = somme des contributions ;
   - semaines déjà publiées identiques à la version précédente (le passé n'est pas réécrit).
4. Reconstruit derived/contributions_long.csv et derived/controles.csv.
Les fichiers bruts ne sont jamais modifiés. Ceux de non_publies.csv (gardés, mais pas publiés par la CNUCED) restent
dans le manifest et ne vont pas dans derived/.
"""
import csv, glob, hashlib, os, re
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = re.compile(r"(\d{4}-\d{2}-\d{2})_(merch_vol|merch_val|serv|gdp)_(\d{4}(?:Q[1-4])?)\.csv$")
META_COLS = {"merch_vol": "volumes", "merch_val": "values", "serv": "services", "gdp": "gdp"}
TOL = 1e-6  # tolérance d'arrondi, en points de %


def sha256(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def load(path):
    d = pd.read_csv(path, sep=";", decimal=",", comment="#")
    return d.dropna(subset=["DateTime"]).set_index("DateTime")


# 1-2. Manifest
man_path = os.path.join(ROOT, "manifest.csv")
man = pd.read_csv(man_path, dtype=str)
problems = []
for _, r in man.iterrows():
    if sha256(os.path.join(ROOT, r.fichier_archive)) != r.sha256:
        problems.append(f"MODIFIÉ depuis l'archivage : {r.fichier_archive}")
new_rows = []
for path in sorted(glob.glob(os.path.join(ROOT, "raw", "*", "*.csv"))):
    rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
    m = NAME.search(rel)
    if not m:
        problems.append(f"Nom non conforme, ignoré : {rel}")
        continue
    if rel not in set(man.fichier_archive):
        new_rows.append({"fichier_archive": rel, "nom_original": "non noté", "maj_unctad": m.group(1),
                         "nowcast": m.group(2), "periode_cible": m.group(3), "recu_le": "non noté",
                         "sha256": sha256(path)})
if new_rows:
    man = pd.concat([man, pd.DataFrame(new_rows)], ignore_index=True)
    man.to_csv(man_path, index=False, quoting=csv.QUOTE_MINIMAL)

# 3. Contrôles
# Chaque version est contrôlée avec la liste Metadata en vigueur à sa date
# (la plus récente capturée ce jour-là ou avant), pas avec la toute dernière.
META = {}
for f in sorted(glob.glob(os.path.join(ROOT, "metadata", "*_input_series.csv"))):
    m = pd.read_csv(f, sep=";")
    m["key"] = m.grouping + " - " + m.series
    META[os.path.basename(f)[:10]] = (os.path.basename(f), m)
def meta_for(date):
    dates = [d for d in META if d <= date] or [min(META)]
    return META[max(dates)]
meta_file = META[max(META)][0]

# files kept in the archive but not published by UNCTAD (non_publies.csv, 14.12.2026): left out of derived/
np_path = os.path.join(ROOT, "non_publies.csv")
NON_PUBLIES = set(pd.read_csv(np_path, sep=";", dtype=str).fichier_archive) if os.path.exists(np_path) else set()
checks, long_rows, previous = [], [], {}
for _, r in man[~man.fichier_archive.isin(NON_PUBLIES)].sort_values(["nowcast", "periode_cible", "maj_unctad"]).iterrows():
    d = load(os.path.join(ROOT, r.fichier_archive))
    contrib = [c for c in d.columns if c not in ("Nowcast", "Actual ")]
    series = set(contrib) - {"Impact of revisions"}
    mname, meta = meta_for(r.maj_unctad)
    expected = set(meta.loc[meta[META_COLS[r.nowcast]] == 1, "key"])
    gap = (d.Nowcast.diff() - d[contrib].sum(axis=1, min_count=1).fillna(0)).iloc[1:].abs().max()
    key = (r.nowcast, r.periode_cible)
    rewritten = None
    if key in previous:
        old = previous[key]
        common = old.index.intersection(d.index)
        rewritten = float((d.loc[common, old.columns].fillna(0) - old.loc[common].fillna(0))
                          .select_dtypes("number").abs().max().max())
    previous[key] = d
    checks.append({"fichier": r.fichier_archive, "semaines": len(d), "derniere_semaine": d.index.max()[:10],
                   "nowcast_final": round(d.Nowcast.iloc[-1], 4),
                   "colonnes_conformes": series == expected, "metadata": mname,
                   "somme_ok": bool(gap < TOL),
                   "passe_inchange": None if rewritten is None else bool(rewritten < TOL)})
    for w, row in d.iterrows():
        for c in contrib:
            if pd.notna(row[c]):
                long_rows.append({"vintage": r.maj_unctad, "nowcast": r.nowcast, "target": r.periode_cible,
                                  "week": w[:10], "series": c, "contribution_pp": row[c],
                                  "nowcast_pct": row.Nowcast})

os.makedirs(os.path.join(ROOT, "derived"), exist_ok=True)
pd.DataFrame(checks).to_csv(os.path.join(ROOT, "derived", "controles.csv"), index=False)
pd.DataFrame(long_rows).to_csv(os.path.join(ROOT, "derived", "contributions_long.csv"), index=False)

# 4. Rapport
c = pd.DataFrame(checks)
print(c.to_string(index=False))
print(f"\n{len(new_rows)} fichier(s) ajouté(s) au manifest. Metadata utilisée : {os.path.basename(meta_file)}")
bad = c[(~c.colonnes_conformes) | (~c.somme_ok) | (c.passe_inchange == False)]
for p in problems:
    print("ATTENTION :", p)
print("Tous les contrôles sont OK." if bad.empty and not problems else f"ATTENTION : {len(bad)} fichier(s) à vérifier.")
