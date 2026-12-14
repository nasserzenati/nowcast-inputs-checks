"""
Expérience « erreurs injectées » sur la réplique du nowcast marchandises en valeur (TM, sous-questions 2 et 3).

Pour les séries qui pèsent le plus, on injecte une erreur (échelle, signe, série figée, révision anormale) dans les
données en vigueur à --date, on relance la réplique et on mesure l'écart avec le nowcast sans erreur (même graine).
On regarde aussi si les règles du rapport hebdomadaire (rapport_controle.py) auraient signalé l'erreur :
- si elle arrive comme une nouvelle valeur (erreur d'échelle, variation atypique, valeur répétée) ;
- si elle arrive comme la révision d'une valeur déjà publiée (grosse révision, signe inversé).

Lancement (environnement conda « nowcast ») :
    python replique_nowcast/experience_erreurs.py                       # 5 séries x 4 erreurs x 3 graines
    python replique_nowcast/experience_erreurs.py --series 2 --graines 1   # essai rapide
Le script reprend là où il s'est arrêté : les combinaisons déjà dans le fichier de résultats sont sautées.
Résultats : replique_nowcast/resultats/experience_erreurs_<date>.csv et .md (synthèse).
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time

import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
COLLECTE = os.path.join(RACINE, "collecte_entrees")
SORTIE = os.path.join(ICI, "resultats")
sys.path.insert(0, ICI)
sys.path.insert(0, COLLECTE)
from replique import TYPES_ERREURS, injecter  # noqa: E402
import rapport_controle as rc  # noqa: E402

NOMS = {"echelle": "scale x10", "signe": "sign flipped", "figee": "frozen 3 periods", "revision": "revision +3 SD"}


def lancer(args_base, graine, injection):
    with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
        chemin = f.name
    cmd = [sys.executable, os.path.join(ICI, "replique.py"), *args_base, "--graine", str(graine), "--fichier", chemin]
    if injection:
        cmd += ["--injecter", injection]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-500:], r.stderr[-500:])
        return None
    res = pd.read_csv(chemin, sep=";")
    os.remove(chemin)
    return dict(zip(res.trimestre, res.replique_pct))


def detection(s, s2, tr):
    """Règles du rapport hebdomadaire appliquées à la série avec erreur (s2) face à la série juste (s)."""
    nouvelle, revision = [], []
    ch, ch2 = rc.variations(s, tr), rc.variations(s2, tr)
    modifiees = [p for p in s.index if not np.isclose(s[p], s2[p])]
    # comme une nouvelle valeur : la dernière période est jugée face à l'historique d'avant les périodes modifiées
    per = s2.index[-1]
    histo = ch2.drop(modifiees, errors="ignore")
    med, sc = rc.echelle(histo)
    c = ch2.get(per, np.nan)
    z = (c - med) / sc if pd.notna(c) and pd.notna(sc) else np.nan
    prev = s2.iloc[-2]
    if tr == "growthr" and prev > 0 and s2.iloc[-1] > 0:
        ratio = s2.iloc[-1] / prev
        if ratio >= rc.RATIO_ECHELLE or ratio <= 1 / rc.RATIO_ECHELLE:
            nouvelle.append("scale")
    if pd.notna(z) and abs(z) >= rc.Z_ATYPIQUE:
        nouvelle.append(f"unusual (z={z:+.1f})")
    if s2.iloc[-rc.REPETITIONS:].nunique() == 1:
        nouvelle.append("repeated")
    # comme une révision : on compare les variations avant/après sur les périodes touchées
    _, sc2 = rc.echelle(ch)
    touchees = [p for p in ch.index if pd.notna(ch[p]) and pd.notna(ch2.get(p)) and not np.isclose(ch[p], ch2[p])]
    if touchees and pd.notna(sc2):
        d = max(abs(ch2[p] - ch[p]) for p in touchees)
        if d >= rc.Z_REVISION * sc2:
            revision.append(f"large revision ({d / sc2:.1f} SD)")
        if any(np.sign(ch[p]) != np.sign(ch2[p]) and min(abs(ch[p]), abs(ch2[p])) > 0.25 * sc2 for p in touchees):
            revision.append("sign reversed")
    return " + ".join(nouvelle) or "none", " + ".join(revision) or "none", round(z, 1) if pd.notna(z) else np.nan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-11-10")
    ap.add_argument("--series", type=int, default=5, help="nombre de séries, par poids décroissant dans le nowcast en valeur")
    ap.add_argument("--types", default=",".join(TYPES_ERREURS))
    ap.add_argument("--graines", default="1,2,3")
    ap.add_argument("--remplissage", default="ARMA")
    a = ap.parse_args()
    graines = [int(g) for g in a.graines.split(",")]
    types = a.types.split(",")

    audit = sorted(f for f in os.listdir(COLLECTE) if f.startswith("audit_series_") and f.endswith(".csv"))[-1]
    aud = pd.read_csv(os.path.join(COLLECTE, audit), sep=";")
    aud = aud[~aud.statut_detail.astype(str).str.contains("silencieuse") & (aud.poids_valeur_pp > 0)]
    choix = aud.sort_values("poids_valeur_pp", ascending=False).head(a.series)

    base = pd.read_csv(os.path.join(COLLECTE, "base_versions.csv"), sep=";", dtype=str, keep_default_na=False)
    base["valeur"] = pd.to_numeric(base["valeur"], errors="coerce")
    etat = rc.etat(base, a.date)
    cor = pd.read_csv(os.path.join(COLLECTE, "correspondance_series_cnuced.csv"), sep=";", dtype=str).set_index("id")

    os.makedirs(SORTIE, exist_ok=True)
    fichier = os.path.join(SORTIE, f"experience_erreurs_{a.date}.csv")
    fait = pd.read_csv(fichier, sep=";") if os.path.exists(fichier) else pd.DataFrame()
    deja = set(zip(fait.get("graine", []), fait.get("id", []), fait.get("type", [])))
    args_base = ["--date", a.date, "--remplissage", a.remplissage]

    combos = [(g, "", "") for g in graines] + [(g, r.id, t) for g in graines for _, r in choix.iterrows() for t in types]
    combos = [c for c in combos if (c[0], c[1] or "aucune", c[2] or "aucune") not in deja]
    print(f"{len(combos)} lancements à faire (déjà faits : {len(deja)}). Séries : {', '.join(choix.id)}")
    t0 = time.time()
    for i, (g, sid, typ) in enumerate(combos, 1):
        res = lancer(args_base, g, f"{typ}:{sid}" if sid else "")
        if res is None:
            continue
        ligne = {"graine": g, "id": sid or "aucune", "type": typ or "aucune"}
        if sid:
            tr = cor.at[sid, "transformation_cnuced"] if sid in cor.index else "growthr"
            s = etat[sid].dropna().astype(float)
            s2 = injecter(s, typ, tr)
            ligne.update({"periode": s.index[-1], "valeur_juste": s.iloc[-1], "valeur_erronee": s2.iloc[-1],
                          "poids_valeur_pp": float(choix.set_index("id").at[sid, "poids_valeur_pp"])})
            ligne["alertes_si_nouvelle"], ligne["alertes_si_revision"], ligne["z_robuste"] = detection(s, s2, tr)
        for t, v in sorted(res.items()):
            ligne[f"nowcast_{t}"] = round(v, 3)
        fait = pd.concat([fait, pd.DataFrame([ligne])], ignore_index=True)
        fait.to_csv(fichier, sep=";", index=False)
        reste = (time.time() - t0) / i * (len(combos) - i)
        print(f"[{i}/{len(combos)}] graine {g} {typ or 'sans erreur'} {sid} -> "
              f"{', '.join(f'{t} {v:.2f}' for t, v in sorted(res.items()))}  (reste ~{reste / 60:.0f} min)")

    # synthèse : écart avec le nowcast sans erreur de la même graine
    cols = [c for c in fait.columns if c.startswith("nowcast_")]
    ref = fait[fait.id == "aucune"].set_index("graine")[cols]
    err = fait[fait.id != "aucune"].copy()
    if err.empty or "periode" not in err.columns:
        print("Aucune erreur injectée n'a abouti : pas de synthèse.")
        return
    for c in cols:
        err["ecart_" + c[8:]] = err[c] - err.graine.map(ref[c])
    ec = [c for c in err.columns if c.startswith("ecart_")]
    syn = (err.groupby(["id", "type"])
           .agg(poids_valeur_pp=("poids_valeur_pp", "first"), periode=("periode", "first"),
                **{f"{c}_moy": (c, "mean") for c in ec}, **{f"{c}_min": (c, "min") for c in ec},
                **{f"{c}_max": (c, "max") for c in ec}, graines=("graine", "nunique"),
                z_robuste=("z_robuste", "first"), alertes_si_nouvelle=("alertes_si_nouvelle", "first"),
                alertes_si_revision=("alertes_si_revision", "first"))
           .reset_index().sort_values(["poids_valeur_pp", "type"], ascending=[False, True]))
    syn.to_csv(os.path.join(SORTIE, f"experience_erreurs_{a.date}_synthese.csv"), sep=";", index=False)
    bruit = ref[cols].std().round(2).to_dict() if len(ref) > 1 else {}
    md = [f"# Injected errors, replica of the merchandise value nowcast, data as of {a.date}", "",
          f"Seeds: {', '.join(map(str, sorted(ref.index)))}. Baseline nowcasts (no error): "
          + "; ".join(f"{c[8:]} {ref[c].mean():.2f}" for c in cols)
          + (f". Spread across seeds (SD): {bruit}." if bruit else "."), "",
          "| Series | Error | Period | " + " | ".join(f"Impact {c[6:]} (mean, min to max)" for c in ec)
          + " | Robust z | Flagged as new value | Flagged as revision |",
          "|" + "---|" * (5 + len(ec))]
    for _, r in syn.iterrows():
        md.append(f"| {r.id} | {NOMS.get(r.type, r.type)} | {r.periode} | "
                  + " | ".join(f"{r[c + '_moy']:+.2f} ({r[c + '_min']:+.2f} to {r[c + '_max']:+.2f})" for c in ec)
                  + f" | {r.z_robuste} | {r.alertes_si_nouvelle} | {r.alertes_si_revision} |")
    open(os.path.join(SORTIE, f"experience_erreurs_{a.date}.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
