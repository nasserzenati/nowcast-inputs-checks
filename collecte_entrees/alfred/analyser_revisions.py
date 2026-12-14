"""Analyse des révisions passées des séries FRED, à partir de l'historique ALFRED (sous-question 1 du TM).

Usage :  python3 alfred/analyser_revisions.py      (depuis collecte_entrees/, sans internet)
Entrées : alfred/donnees/<code>_versions.csv et <code>_dates.csv (telecharger_alfred.py),
          base_versions.csv et catalogue_series.csv (pour vérifier notre collecte).
Sorties : alfred/analyse/
  resume_series.csv          une ligne par série : délais, fréquence et taille des révisions, biais, signes, stabilité
  revisions_par_periode.csv  une ligne par série et par période : croissance publiée d'abord, après 1, 2, 3 publications,
                             après 12 mois et aujourd'hui
  evenements_revision.csv    une ligne par valeur révisée (série, période, date, ancienne et nouvelle valeur, écart en %,
                             écart robuste), avec le repère « anormale »
  calendrier_revisions.csv   une ligne par série et par date de publication : nombre de périodes révisées
  verification_collecte.csv  notre collecte comparée à ALFRED (mêmes valeurs ? même jour d'arrivée ?)
  graphiques/*.png

Conventions (comme la CNUCED, src/transform_data.r) : la croissance d'une période est x(t) / x(t-1) - 1, en %,
calculée avec les deux valeurs en vigueur le même jour. Une révision de croissance est en points de pourcentage.
Seules les périodes publiées pour la première fois après le début de l'historique ALFRED de la série comptent :
pour elles, la « première publication » est vraiment la première.
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ICI = os.path.dirname(os.path.abspath(__file__))
COLLECTE = os.path.dirname(ICI)
DONNEES = os.path.join(ICI, "donnees")
SORTIE = os.path.join(ICI, "analyse")
GRAPH = os.path.join(SORTIE, "graphiques")
Z_ANORMALE = 5.0  # même seuil que « unusual change » du rapport hebdomadaire
SEUIL_SIGNE = 0.1  # un changement de signe ne compte que si les deux croissances dépassent 0,1 point en valeur absolue
SOUS_PERIODES = {"2011-2019": ("2011-01", "2019-12"), "2020": ("2020-01", "2020-12"), "2021-2025": ("2021-01", "2025-12")}


def periode_avant(p):
    y, m = int(p[:4]), int(p[5:7])
    y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return f"{y}-{m:02d}"


def valeurs_aux_dates(v, requetes):
    """Valeur en vigueur pour chaque (periode, date) demandée (dernière publication au plus tard ce jour-là)."""
    g = v[["periode", "debut_validite", "valeur"]].rename(columns={"debut_validite": "date"}).copy()
    g["date"] = pd.to_datetime(g["date"])
    q = requetes.copy()
    q["date"] = pd.to_datetime(q["date"])
    q["_i"] = range(len(q))
    res = pd.merge_asof(q.sort_values("date"), g.sort_values("date"), on="date", by="periode", direction="backward")
    return res.sort_values("_i")["valeur"].to_numpy()


def analyser(code):
    v = pd.read_csv(os.path.join(DONNEES, f"{code}_versions.csv"), sep=";", dtype={"fin_validite": str, "periode": str})
    v["fin_validite"] = v["fin_validite"].fillna("")
    dates = sorted(pd.read_csv(os.path.join(DONNEES, f"{code}_dates.csv"), sep=";")["date_publication"])
    debut_alfred = dates[0]
    premiere = v.groupby("periode")["debut_validite"].min()
    periodes = sorted(p for p, d in premiere.items() if d > debut_alfred and periode_avant(p) in premiere.index)

    # croissance de chaque période à chaque date de publication postérieure à sa première publication
    req = [(p, d) for p in periodes for d in dates if d >= premiere[p]]
    q = pd.DataFrame(req, columns=["periode", "date"])
    x = valeurs_aux_dates(v, q)
    x1 = valeurs_aux_dates(v, q.assign(periode=q["periode"].map(periode_avant)))
    q["croissance"] = (x / x1 - 1) * 100
    q["rang"] = q.groupby("periode").cumcount()  # 0 = première publication

    lignes = []
    for p, g in q.groupby("periode"):
        g = g.reset_index(drop=True)
        d0 = pd.Timestamp(premiere[p])
        a12 = g[pd.to_datetime(g["date"]) >= d0 + pd.Timedelta(days=365)]
        fin_mois = pd.Timestamp(p + "-01") + pd.offsets.MonthEnd(0)
        lignes.append({
            "code": code, "periode": p, "premiere_publication": premiere[p],
            "delai_jours": (d0 - fin_mois).days,
            "croissance_1re": g.loc[0, "croissance"],
            "croissance_pub2": g.loc[1, "croissance"] if len(g) > 1 else np.nan,
            "croissance_pub3": g.loc[2, "croissance"] if len(g) > 2 else np.nan,
            "croissance_pub4": g.loc[3, "croissance"] if len(g) > 3 else np.nan,
            "croissance_12_mois": a12["croissance"].iloc[0] if len(a12) else np.nan,
            "croissance_actuelle": g["croissance"].iloc[-1],
            "nb_valeurs_publiees": int(v[v.periode == p]["valeur"].nunique()),
        })
    rp = pd.DataFrame(lignes)
    for k, c in [("pub2", "croissance_pub2"), ("pub3", "croissance_pub3"), ("pub4", "croissance_pub4"),
                 ("12_mois", "croissance_12_mois"), ("actuelle", "croissance_actuelle")]:
        rp[f"revision_{k}_pp"] = rp[c] - rp["croissance_1re"]
    rp["signe_change"] = ((np.sign(rp["croissance_1re"]) != np.sign(rp["croissance_actuelle"]))
                          & (rp["croissance_1re"].abs() > SEUIL_SIGNE) & (rp["croissance_actuelle"].abs() > SEUIL_SIGNE))

    # événements : chaque valeur remplacée, après la première publication
    e = v.sort_values(["periode", "debut_validite"]).copy()
    e["ancienne_valeur"] = e.groupby("periode")["valeur"].shift(1)
    e = e[e["ancienne_valeur"].notna() & e["periode"].isin(periodes)].copy()
    e["ecart_pct"] = (e["valeur"] / e["ancienne_valeur"] - 1) * 100
    med = e["ecart_pct"].median()
    mad = 1.4826 * (e["ecart_pct"] - med).abs().median()
    e["ecart_robuste"] = (e["ecart_pct"] - med) / mad if mad > 0 else np.nan
    e["anormale"] = e["ecart_robuste"].abs() >= Z_ANORMALE
    # 2e règle, celle du rapport hebdomadaire : révision plus grande qu'une variation mensuelle typique de la série
    # (écart robuste des croissances mensuelles, dernière version)
    cour = v[v.fin_validite == ""].set_index("periode")["valeur"].sort_index()
    cr = (cour / cour.shift(1) - 1) * 100
    typique = 1.4826 * (cr - cr.median()).abs().median()
    e["en_variations_typiques"] = e["ecart_pct"].abs() / typique
    e["grande_revision"] = e["en_variations_typiques"] >= 1
    e["age_jours"] = (pd.to_datetime(e["debut_validite"]) - pd.to_datetime(e["periode"].map(premiere))).dt.days
    e = e.rename(columns={"debut_validite": "date_revision", "valeur": "nouvelle_valeur"})[
        ["code", "periode", "date_revision", "age_jours", "ancienne_valeur", "nouvelle_valeur", "ecart_pct",
         "ecart_robuste", "anormale", "en_variations_typiques", "grande_revision"]]

    # calendrier : combien de périodes chaque publication révise-t-elle ?
    cal = e.groupby("date_revision").agg(periodes_revisees=("periode", "size"),
                                         plus_ancienne=("periode", "min"),
                                         anormales=("anormale", "sum")).reset_index()
    cal.insert(0, "code", code)
    cal = pd.DataFrame({"code": code, "date_publication": dates}).merge(
        cal.rename(columns={"date_revision": "date_publication"}).drop(columns="code"), on="date_publication", how="left")
    cal["periodes_revisees"] = cal["periodes_revisees"].fillna(0).astype(int)
    cal["anormales"] = cal["anormales"].fillna(0).astype(int)
    cal["revision_annuelle"] = cal["periodes_revisees"] > 13  # plus d'un an de périodes révisées d'un coup

    # résumé
    ok = rp.dropna(subset=["revision_actuelle_pp"])
    r = {"code": code, "periodes_analysees": len(rp), "premiere": rp["periode"].min(), "derniere": rp["periode"].max(),
         "publications": len(dates),
         "delai_median_jours": rp["delai_jours"].median(),
         "delai_p10_p90_jours": f"{rp['delai_jours'].quantile(.1):.0f}-{rp['delai_jours'].quantile(.9):.0f}",
         "part_periodes_revisees_pct": 100 * (rp["nb_valeurs_publiees"] > 1).mean(),
         "valeurs_par_periode_mediane": rp["nb_valeurs_publiees"].median(),
         "croissance_moyenne_abs_pp": ok["croissance_actuelle"].abs().mean()}
    for k in ["pub2", "12_mois", "actuelle"]:
        s = rp[f"revision_{k}_pp"].dropna()
        r[f"rev_{k}_moy_abs_pp"] = s.abs().mean()
        r[f"rev_{k}_mediane_abs_pp"] = s.abs().median()
        r[f"rev_{k}_p95_abs_pp"] = s.abs().quantile(.95)
        r[f"rev_{k}_biais_pp"] = s.mean()
    r["bruit_sur_signal"] = r["rev_actuelle_moy_abs_pp"] / r["croissance_moyenne_abs_pp"]
    r["part_signe_change_pct"] = 100 * ok["signe_change"].mean()
    r["evenements_revision"] = len(e)
    r["evenements_anormaux"] = int(e["anormale"].sum())
    r["part_anormaux_pct"] = 100 * e["anormale"].mean() if len(e) else np.nan
    # même règle, mais sur la croissance (ce que le modèle reçoit) : variation de la croissance d'une période
    # d'une publication à la suivante, comparée à la variation mensuelle typique
    qq = q.sort_values(["periode", "date"]).copy()
    qq["delta"] = qq.groupby("periode")["croissance"].diff()
    qq = qq[qq["delta"].abs() > 1e-9]
    qq["annuelle"] = qq["date"].isin(cal.loc[cal["revision_annuelle"], "date_publication"])
    grandes_g = qq[qq["delta"].abs() >= typique]
    r["revisions_croissance"] = len(qq)
    r["grandes_revisions_croissance"] = len(grandes_g)
    r["part_grandes_revisions_croissance_pct"] = 100 * len(grandes_g) / len(qq) if len(qq) else np.nan
    r["grandes_revisions_croissance_hors_annuelles"] = int((~grandes_g["annuelle"]).sum())
    r["variation_typique_pct"] = typique
    r["grandes_revisions"] = int(e["grande_revision"].sum())
    r["part_grandes_revisions_pct"] = 100 * e["grande_revision"].mean() if len(e) else np.nan
    r["publications_avec_grande_revision"] = int(e[e["grande_revision"]]["date_revision"].nunique())
    r["grandes_revisions_hors_annuelles"] = int(e[e["grande_revision"] & ~e["date_revision"].isin(
        cal.loc[cal["revision_annuelle"], "date_publication"])].shape[0])
    r["revisions_annuelles"] = int(cal["revision_annuelle"].sum())
    mois = pd.to_datetime(cal.loc[cal["revision_annuelle"], "date_publication"]).dt.month
    r["mois_revisions_annuelles"] = ", ".join(f"{m:02d}" for m in sorted(mois.value_counts().index[:3])) if len(mois) else ""
    for nom, (a, b) in SOUS_PERIODES.items():
        s = rp[(rp.periode >= a) & (rp.periode <= b)]["revision_12_mois_pp"].dropna()
        r[f"rev_12_mois_moy_abs_{nom}"] = s.abs().mean() if len(s) else np.nan
    return rp, e, cal, r


def verifier_collecte(codes):
    """Nos valeurs FRED en vigueur et nos dates d'arrivée, comparées à ALFRED."""
    cat = pd.read_csv(os.path.join(COLLECTE, "catalogue_series.csv"), sep=";", dtype=str, keep_default_na=False)
    base = pd.read_csv(os.path.join(COLLECTE, "base_versions.csv"), sep=";", dtype=str, keep_default_na=False)
    lignes = []
    for code in codes:
        ids = cat.loc[(cat.method == "fred") & (cat.code == code), "id"]
        if ids.empty:
            continue
        sid = ids.iloc[0]
        b = base[base.id == sid].copy()
        b["valeur"] = pd.to_numeric(b["valeur"])
        v = pd.read_csv(os.path.join(DONNEES, f"{code}_versions.csv"), sep=";", dtype={"fin_validite": str, "periode": str})
        v["fin_validite"] = v["fin_validite"].fillna("")
        a = v[v.fin_validite == ""].set_index("periode")["valeur"]
        n = b[b.fin_validite == ""].set_index("periode")["valeur"]
        com = a.index.intersection(n.index)
        diff = (n[com] - a[com]).abs() > 1e-6 * a[com].abs().clip(lower=1)
        arr = b[b.type.isin(["nouvelle", "révisée"])]
        for _, x in arr.iterrows():
            pa = v[(v.periode == x.periode) & (v.valeur.sub(x.valeur).abs() <= 1e-6 * max(1, abs(x.valeur)))]
            d_alfred = pa["debut_validite"].min() if len(pa) else ""
            lignes.append({"code": code, "id": sid, "periode": x.periode, "type": x.type,
                           "vue_par_la_collecte": x.debut_validite, "publiee_selon_alfred": d_alfred,
                           "ecart_jours": (pd.Timestamp(x.debut_validite) - pd.Timestamp(d_alfred)).days if d_alfred else np.nan,
                           "fiabilite_collecte": x.fiabilite_date})
        lignes.append({"code": code, "id": sid, "periode": "(toutes)", "type": "valeurs en vigueur",
                       "vue_par_la_collecte": f"{len(com)} périodes communes", "publiee_selon_alfred": f"{int(diff.sum())} différentes",
                       "ecart_jours": np.nan, "fiabilite_collecte": ""})
    return pd.DataFrame(lignes)


def graphiques(rp, e):
    os.makedirs(GRAPH, exist_ok=True)
    codes = sorted(rp.code.unique())
    fig, axes = plt.subplots(len(codes), 1, figsize=(9, 2.6 * len(codes)), sharex=False)
    for ax, c in zip(np.atleast_1d(axes), codes):
        s = rp[rp.code == c].dropna(subset=["revision_actuelle_pp"])
        ax.bar(pd.to_datetime(s.periode), s.revision_actuelle_pp, width=25, color="#009EDB")
        ax.axhline(0, color="#5F6672", lw=.6)
        ax.set_title(f"{c} : révision de la croissance mensuelle, de la 1re publication à aujourd'hui (pp)", fontsize=9)
        ax.tick_params(labelsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(GRAPH, "revisions_par_periode.png"), dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 3.2))
    for c, col in zip(codes, ["#009EDB", "#D95926", "#199E70", "#C98500"]):
        s = e[e.code == c]
        ax.scatter(pd.to_datetime(s.date_revision), s.ecart_robuste.abs(), s=6, color=col, label=c, alpha=.6)
    ax.axhline(Z_ANORMALE, color="#D03B3B", lw=.8, ls="--")
    ax.set_yscale("log")
    ax.set_title("Taille de chaque révision (écart robuste, échelle log) ; ligne : seuil « anormale »", fontsize=9)
    ax.legend(fontsize=7, markerscale=2)
    ax.tick_params(labelsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(GRAPH, "evenements_revision.png"), dpi=130)
    plt.close(fig)


def main():
    codes = sorted(f[:-len("_versions.csv")] for f in os.listdir(DONNEES) if f.endswith("_versions.csv"))
    os.makedirs(SORTIE, exist_ok=True)
    rps, evs, cals, res = [], [], [], []
    for c in codes:
        rp, e, cal, r = analyser(c)
        rps.append(rp), evs.append(e), cals.append(cal), res.append(r)
        print(f"{c} : {r['periodes_analysees']} périodes, {r['evenements_revision']} révisions, "
              f"{r['evenements_anormaux']} anormales, révision moyenne 1re -> aujourd'hui {r['rev_actuelle_moy_abs_pp']:.2f} pp")
    rp, e, cal = pd.concat(rps), pd.concat(evs), pd.concat(cals)
    rp.to_csv(os.path.join(SORTIE, "revisions_par_periode.csv"), sep=";", index=False)
    e.to_csv(os.path.join(SORTIE, "evenements_revision.csv"), sep=";", index=False)
    cal.to_csv(os.path.join(SORTIE, "calendrier_revisions.csv"), sep=";", index=False)
    pd.DataFrame(res).to_csv(os.path.join(SORTIE, "resume_series.csv"), sep=";", index=False)
    verifier_collecte(codes).to_csv(os.path.join(SORTIE, "verification_collecte.csv"), sep=";", index=False)
    graphiques(rp, e)
    print("Fichiers dans alfred/analyse/")


if __name__ == "__main__":
    main()
