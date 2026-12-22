"""
Test 3 : fausses alertes des règles du rapport hebdomadaire sur des données réelles, sans erreur injectée
(TM, sous-question 2). Une règle qui alerte sur tout détecte tout : il faut savoir ce qu'elle coûte.

A. Règle « variation atypique » sur les nouvelles valeurs, pour toutes les séries de la base, de 2010 à aujourd'hui :
   chaque mois est jugé comme s'il venait d'arriver, face à l'historique d'avant (médiane/MAD), à plusieurs seuils.
   Données : version actuelle (base_versions.csv). Avec et sans la période Covid (2020-03 à 2021-06).
   Contrôle : pour les 4 séries ALFRED, même calcul sur les premières publications au lieu de la version actuelle.
B. Règles de révision (grosse révision, signe inversé) sur toutes les publications ALFRED des 4 séries FRED,
   avec et sans le calendrier des révisions annuelles (paramètre externe : calendrier_revisions.csv).
C. Compromis : pour chaque règle, part des erreurs qui comptent attrapées (erreurs injectées de
   replique_nowcast/resultats/evaluation_classement_<date>.csv) contre nombre de valeurs justes à vérifier par semaine.

Lancement (n'importe quel Python avec pandas) :
    python collecte_entrees/fausses_alertes.py
Résultats : collecte_entrees/rapports/test3_fausses_alertes.md et .csv
"""
import glob
import os
import sys

import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
sys.path.insert(0, ICI)
import rapport_controle as rc  # noqa: E402

SORTIE = os.path.join(ICI, "rapports")
ALFRED = os.path.join(ICI, "alfred")
SEUILS_Z = [2, 3, 4, 5, 6]
SEUILS_REV = [0.5, 1, 2, 3]
COVID = ("2020-03", "2021-06")
DEBUT = "2010-01"
SEMAINES_PAR_MOIS = 52 / 12


def z_glissant(ch, debut=DEBUT):
    """z robuste de chaque variation face aux seules variations d'avant (comme si elle venait d'arriver)."""
    ch = ch.dropna()
    out = {}
    for i, p in enumerate(ch.index):
        if p < debut:
            continue
        med, sc = rc.echelle(ch.iloc[:i])
        if pd.notna(sc):
            out[p] = (ch.iloc[i] - med) / sc
    return pd.Series(out, dtype=float)


def hors_covid(idx):
    return np.array([not (COVID[0] <= p[:7] <= COVID[1]) for p in idx])


def main():
    os.makedirs(SORTIE, exist_ok=True)
    base = pd.read_csv(os.path.join(ICI, "base_versions.csv"), sep=";", dtype=str, keep_default_na=False)
    base["valeur"] = pd.to_numeric(base["valeur"], errors="coerce")
    cor = pd.read_csv(os.path.join(ICI, "correspondance_series_cnuced.csv"), sep=";", dtype=str).set_index("id")
    audit = sorted(glob.glob(os.path.join(ICI, "audit_series_*.csv")))[-1]
    aud = pd.read_csv(audit, sep=";").set_index("id")
    col_now = [c for c in aud.columns if c.startswith("nowcasts_au_")][-1]
    modele = set(aud.index[aud[col_now].astype(str).str.contains("values")
                           & ~aud.statut_detail.astype(str).str.contains("silencieuse")]) - {"merchandise_exports_world"}
    date = base.debut_validite.max()
    etat = rc.etat(base, date)

    # ---------- A. Nouvelles valeurs, toutes séries ----------
    lignes = []
    for sid, s in etat.items():
        tr = cor.at[sid, "transformation_cnuced"] if sid in cor.index else "growthr"
        z = z_glissant(rc.variations(s.dropna().astype(float), tr))
        for p, v in z.items():
            lignes.append({"id": sid, "periode": p, "z": v, "modele": sid in modele, "trimestrielle": "Q" in p})
    A = pd.DataFrame(lignes)
    A["hors_covid"] = hors_covid(A.periode)
    A.to_csv(os.path.join(SORTIE, "test3_z_nouvelles_valeurs.csv"), sep=";", index=False)
    mens = A[~A.trimestrielle]
    nb_mois = mens.periode.nunique()
    nouv_par_semaine = len(mens[mens.modele]) / nb_mois / SEMAINES_PAR_MOIS  # nouvelles valeurs du modèle par semaine

    md = [f"# Test 3: false alerts of the weekly report rules on real data (no injected error), {date}", "",
          "## A. 'Unusual change' rule on new values", "",
          f"Each monthly or quarterly value since {DEBUT} is judged as if it had just arrived, against the series' "
          f"earlier changes only (robust z, median/MAD). Current vintage of {len(etat)} series ({len(A)} values). "
          f"The {len(modele)} series of the merchandise value nowcast bring about {nouv_par_semaine:.1f} new values per week.", "",
          "| Threshold \\|z\\| ≥ | Share of values flagged, all series | Same, without Covid (2020-03 to 2021-06) | "
          "Nowcast series, without Covid | Correct values to check per week (nowcast series, without Covid) |",
          "|---|---|---|---|---|"]
    resA = {}
    for t in SEUILS_Z:
        tout = (A.z.abs() >= t).mean()
        hc = (A.loc[A.hors_covid, "z"].abs() >= t).mean()
        mod = (A.loc[A.hors_covid & A.modele, "z"].abs() >= t).mean()
        resA[t] = mod * nouv_par_semaine
        md.append(f"| {t} | {tout:.1%} | {hc:.1%} | {mod:.1%} | {resA[t]:.2f} |")
    pire = (A[A.hors_covid].assign(alerte=lambda d: d.z.abs() >= 5).groupby("id").alerte.mean()
            .sort_values(ascending=False).head(5))
    md += ["", "Series with the most flags at |z| ≥ 5 (without Covid): "
           + "; ".join(f"{i} {v:.1%}" for i, v in pire.items()) + ".", ""]

    # contrôle : premières publications ALFRED contre version actuelle
    md += ["Check on first releases (ALFRED, 4 FRED series): share of values flagged at |z| ≥ 3 and ≥ 5, "
           "first release vs current vintage (without Covid).", "", "| Series | First release ≥3 | Current ≥3 | First release ≥5 | Current ≥5 |",
           "|---|---|---|---|---|"]
    for f in sorted(glob.glob(os.path.join(ALFRED, "donnees", "*_versions.csv"))):
        code = os.path.basename(f).split("_")[0]
        v = pd.read_csv(f, sep=";", dtype={"periode": str, "fin_validite": str})
        v = v.sort_values("debut_validite")
        premiere = v.groupby("periode").valeur.first().sort_index()
        actuelle = v.groupby("periode").valeur.last().sort_index()
        # z de la première publication : variation entre la 1re valeur de p et la valeur de p-1 connue au même moment
        dates1 = v.groupby("periode").debut_validite.first()
        ch1 = {}
        for p in premiere.index[1:]:
            d = dates1[p]
            prev = v[(v.periode < p) & (v.debut_validite <= d)].groupby("periode").valeur.last()
            if len(prev):
                ch1[p] = (premiere[p] / prev.iloc[-1] - 1) * 100
        ch1 = pd.Series(ch1).sort_index()
        cha = rc.variations(actuelle, "growthr")
        z1, za = z_glissant(ch1), z_glissant(cha)
        z1, za = z1[hors_covid(z1.index)], za[hors_covid(za.index)]
        md.append(f"| {code} | {(z1.abs() >= 3).mean():.1%} | {(za.abs() >= 3).mean():.1%} | "
                  f"{(z1.abs() >= 5).mean():.1%} | {(za.abs() >= 5).mean():.1%} |")

    # ---------- B. Révisions, publications ALFRED ----------
    cal = pd.read_csv(os.path.join(ALFRED, "analyse", "calendrier_revisions.csv"), sep=";")
    lignesB = []
    for code, c in cal.groupby("code"):
        v = pd.read_csv(os.path.join(ALFRED, "donnees", f"{code}_versions.csv"), sep=";", dtype={"periode": str, "fin_validite": str})
        etat_a = lambda d: v[v.debut_validite <= d].sort_values("debut_validite").groupby("periode").valeur.last().sort_index()
        cour = etat_a("9999-12-31")
        _, sc = rc.echelle(rc.variations(cour, "growthr"))
        for _, r in c[c.periodes_revisees > 0].iterrows():
            d = r.date_publication
            veille = (pd.Timestamp(d) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            av, ap = etat_a(veille), etat_a(d)
            limite = (pd.Timestamp(d) - pd.DateOffset(months=rc.MOIS_RECENTS)).strftime("%Y-%m")
            ga, gp = rc.variations(av, "growthr"), rc.variations(ap, "growthr")
            com = [p for p in ga.index.intersection(gp.index) if p >= limite and pd.notna(ga[p]) and pd.notna(gp[p])]
            if not com:
                continue
            dg = (gp[com] - ga[com]).abs()
            signe = any(np.sign(ga[p]) != np.sign(gp[p]) and min(abs(ga[p]), abs(gp[p])) > 0.25 * sc for p in com)
            lignesB.append({"code": code, "date": d, "annuelle": bool(r.revision_annuelle), "max_sd": dg.max() / sc,
                            "signe_inverse": signe, "covid": COVID[0] <= d[:7] <= "2021-12"})
    B = pd.DataFrame(lignesB)
    B.to_csv(os.path.join(SORTIE, "test3_revisions_alfred.csv"), sep=";", index=False)
    Bh = B[~B.covid]
    md += ["", "## B. Revision rules on every ALFRED release (4 FRED series, revisions of the last 24 months)", "",
           f"{len(B)} releases with revisions ({int(B.annuelle.sum())} annual revisions). Without 2020-2021: {len(Bh)}.", "",
           "| Rule | Releases flagged | Of which annual revisions | Flagged once the annual-revision calendar is known |",
           "|---|---|---|---|"]
    for t in SEUILS_REV:
        al = Bh.max_sd >= t
        md.append(f"| Large revision ≥ {t:g} SD | {al.mean():.0%} ({int(al.sum())}) | {int((al & Bh.annuelle).sum())} | "
                  f"{(al & ~Bh.annuelle).mean():.0%} ({int((al & ~Bh.annuelle).sum())}) |")
    al = Bh.signe_inverse
    md.append(f"| Sign reversed | {al.mean():.0%} ({int(al.sum())}) | {int((al & Bh.annuelle).sum())} | "
              f"{(al & ~Bh.annuelle).mean():.0%} ({int((al & ~Bh.annuelle).sum())}) |")

    # ---------- C. Compromis ----------
    ev = sorted(glob.glob(os.path.join(RACINE, "replique_nowcast", "resultats", "evaluation_classement_*.csv")))
    if ev:
        E = pd.read_csv(ev[-1], sep=";")
        Ec = E[E.impact_max_abs >= 0.10]
        n_el = int(E.n_elements.iloc[0])
        md += ["", "## C. Trade-off: errors that matter caught vs correct values to check", "",
               f"Errors that matter: the {len(Ec)} hidden errors of {os.path.basename(ev[-1])} with an impact ≥ 0.1 pp "
               "(discrete errors, 0.5 to 4 SD). Correct values to check per week: from part A (nowcast series, without Covid).", "",
               "| Rule | Errors that matter caught | Correct values to check per week |", "|---|---|---|"]
        for t in SEUILS_Z:
            md.append(f"| Alert if \\|z\\| ≥ {t} | {(Ec.z_faux >= t).mean():.0%} | {resA[t]:.2f} |")
        for n in (3, 5):
            md.append(f"| Check the top {n} by \\|z\\| each week | {(Ec.rang_z <= n).mean():.0%} | about {n} (fixed budget) |")
            md.append(f"| Check the top {n} by stake each week | {(Ec.rang_enjeu <= n).mean():.0%} | about {n} (fixed budget) |")
        md += ["", f"Note: the hidden errors come from one calm week ({n_el} items); a fixed budget of checks costs the same every week."]
    open(os.path.join(SORTIE, "test3_fausses_alertes.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
