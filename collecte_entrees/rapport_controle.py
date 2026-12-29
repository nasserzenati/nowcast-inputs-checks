"""Rapport de contrôle hebdomadaire des séries d'entrée (prototype, première itération).

04.12.2026 : remplacé pour les contrôles par le cadre commun de controle_production/ : la collecte publique y est
exportée au format de la production (sources/exporter_collecte_publique.py) et contrôlée par les mêmes règles et les
mêmes seuils (controle_hebdo.py --source public), puis comparée à la production (comparer_sources.py). Ce script reste
la première itération du TM et alimente encore les pages « This week » et « My work so far » de l'app ; ses idées
propres (calendrier officiel, fenêtres de révision annuelle, liste des 5 points les plus inhabituels) sont listées dans
controle_production/catalogue_controles.csv (IN-37 à IN-39). Ses seuils ne sont plus ceux du cadre commun.

À lancer le mardi, après la collecte de 9h30 et, si possible, après l'archivage des nowcasts du jour :
    python3 rapport_controle.py               (semaine qui se termine aujourd'hui)
    python3 rapport_controle.py --date 2026-11-10

La fenêtre couvre les 7 jours qui se terminent à la date donnée. Le script reconstruit d'abord la
base de versions, puis écrit dans rapports/ :
  - rapport_controle_<date>.md  : le rapport (en anglais, pour l'équipe) ;
  - alertes_<date>.csv          : une ligne par alerte.
Données publiques uniquement : la collecte, l'archive des nowcasts et le calendrier officiel.
"""
import argparse
import glob
import os
from datetime import date as Date

import sys

import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import construire_base_versions  # noqa: E402

RACINE = os.path.dirname(ICI)
SORTIE = os.path.join(ICI, "rapports")

# Seuils (provisoires, à régler avec l'historique : c'est l'objet de la sous-question 2 du TM)
Z_ATYPIQUE = 5.0          # 14.12.2026 : aligné sur le moteur (controle_production, robust_z = 5) ; 3 du 16.11 au 13.12.2026.
                          # Historique : variation nouvelle > 3 écarts robustes (médiane/MAD) ; 5 avant le 16.11.2026 (test 3 : à 5, aucune
                          # erreur discrète qui compte n'était signalée ; à 3, ~1 fausse alerte toutes les 10 semaines)
Z_REVISION = 1.0          # révision plus grande qu'une variation typique de la série
RATIO_ECHELLE = 9.0       # niveau multiplié ou divisé par ~10 ou plus d'une période à l'autre
MOIS_RECENTS = 24         # les contrôles de révision portent sur les 24 derniers mois
REPETITIONS = 3           # même valeur sur les 3 dernières périodes = série possiblement figée
TAILLE_LISTE = 5          # liste de vérification de la semaine : les 5 éléments les plus inhabituels, sans seuil
MUETTE_MENS, MUETTE_TRIM = 10, 15  # semaines sans contribution dans un nowcast (seuils du test 5 du 16.11.2026)

GRAVITE = {"possible scale error": 3, "unusual change": 2, "sign of change reversed": 2, "silent in the nowcasts": 2,
           "large revision": 1, "expected but not collected": 1, "behind usual lag": 1,
           "repeated value": 1, "collection failed": 1}


# ---------- outils sur les périodes ----------
def fin_de_periode(p):
    """Dernier jour de la période (« 2026-08 » ou « 2026-Q3 »)."""
    if "Q" in p:
        y, q = int(p[:4]), int(p[-1])
        return pd.Timestamp(y, 3 * q, 1) + pd.offsets.MonthEnd(0)
    return pd.Timestamp(p + "-01") + pd.offsets.MonthEnd(0)


def periodes_avant(p, n):
    """Période située n périodes avant p, dans la même fréquence."""
    if "Q" in p:
        k = int(p[:4]) * 4 + int(p[-1]) - 1 - n
        return f"{k // 4}-Q{k % 4 + 1}"
    k = int(p[:4]) * 12 + int(p[5:7]) - 1 - n
    return f"{k // 12}-{k % 12 + 1:02d}"


def periode_sure(freq_q, lag, d):
    """Dernière période dont la fin + le délai annoncé (en mois) tombe au plus tard à la date d."""
    m = d.year * 12 + d.month - 1
    for back in range(0, 40):
        if freq_q:
            k = (m // 3) - back
            p = f"{k // 4}-Q{k % 4 + 1}"
        else:
            k = m - back
            p = f"{k // 12}-{k % 12 + 1:02d}"
        if fin_de_periode(p) + pd.DateOffset(months=lag) <= d:
            return p
    return None


# ---------- état de la base à une date ----------
def etat(base, d):
    """Valeurs en vigueur à la date d (incluse) : {id: Series indexée par période}."""
    b = base[(base.debut_validite <= d) & ((base.fin_validite == "") | (base.fin_validite > d))]
    return {sid: g.set_index("periode").valeur.sort_index() for sid, g in b.groupby("id")}


def variations(s, transfo):
    s = s.dropna()
    if transfo == "growthr":
        prev = s.shift(1)
        return ((s - prev) / prev.abs() * 100).where(prev.abs() > 0)
    return s.diff()


def echelle(ch):
    ch = ch.dropna()
    if len(ch) < 12:
        return np.nan, np.nan
    med = ch.median()
    mad = 1.4826 * (ch - med).abs().median()
    return med, (mad if mad > 0 else np.nan)


def traduire(f):
    for a, b in [("borne haute : ", "upper bound: "), ("cache OCDE", "OECD cache"), ("API OCDE injoignable 26-27.10", "OECD API unreachable 26-27.10"),
                 ("changement de source", "source change"), ("pas de collecte réussie la veille", "no successful run the day before"),
                 ("fiable (±1 jour)", "±1 day"), ("début de collecte (date réelle inconnue)", "start of collection")]:
        f = f.replace(a, b)
    return f


def fmt(x, nd=2):
    return "" if pd.isna(x) else f"{x:,.{nd}f}".replace(",", " ")


def table_md(df):
    if df.empty:
        return "_None._\n"
    cols = list(df.columns)
    out = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n"
    for _, r in df.iterrows():
        out += "| " + " | ".join(str(r[c]).replace("|", "/") for c in cols) + " |\n"
    return out


def bandeau_pannes(fin):
    """21.12.2026 : bloc en tête du rapport si des séries sont en panne de collecte le jour du rapport."""
    import alerte_pannes
    pannes, absente = alerte_pannes.etat_pannes(fin, heure="23:59")
    if absente:
        return [f"> **COLLECTION ALERT: no collection recorded on {fin}.** Check logs/collecte.log.\n"]
    if not pannes:
        return []
    out = [f"> **COLLECTION ALERT: {len(pannes)} series failing on {fin}.** Their last valid version stays in the archive; no substitute is used.\n>"]
    for p in pannes:
        depuis = f"last success {p['dernier_succes']}" + (f" ({p['jours']} days ago)" if p["jours"] else "")
        out.append(f"> - {p['serie']} ({p['methode']}): {depuis}. {p['detail'][:100]}")
    return out + [""]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=Date.today().isoformat())
    a = ap.parse_args()
    fin = a.date
    debut = (pd.Timestamp(fin) - pd.Timedelta(days=7)).strftime("%Y-%m-%d")  # exclu
    jour = pd.Timestamp(fin)

    construire_base_versions.main()
    base = pd.read_csv(os.path.join(ICI, "base_versions.csv"), sep=";", dtype=str, keep_default_na=False)
    base["valeur"] = pd.to_numeric(base.valeur, errors="coerce")
    cat = pd.read_csv(os.path.join(ICI, "catalogue_series.csv"), sep=";", dtype=str, keep_default_na=False).set_index("id")
    cor = pd.read_csv(os.path.join(ICI, "correspondance_series_cnuced.csv"), sep=";", dtype=str).set_index("id")
    audits = sorted(glob.glob(os.path.join(ICI, "audit_series_*.csv")))
    poids = (pd.read_csv(audits[-1], sep=";").set_index("id").part_total_pct if audits else pd.Series(dtype=float))
    journal = pd.read_csv(os.path.join(ICI, "archive", "journal.csv"), sep=";", dtype=str, keep_default_na=False)

    actives = [i for i in cat.index if cat.at[i, "nowcasts"] != "aucun"]
    nom = lambda i: cat.at[i, "series"]
    A, E = etat(base, debut), etat(base, fin)
    sem = base[(base.debut_validite > debut) & (base.debut_validite <= fin)]

    # Révisions sensibles : celles qui changent la croissance (ou la différence) d'une période d'au moins un dixième
    # d'une variation typique de la série. Les autres (arrondis, recalculs de l'ajustement saisonnier sur tout
    # l'historique) gonflent le nombre de valeurs révisées sans rien changer d'utile (constat du 12.11.2026).
    sensibles = 0
    for sid in set(sem.loc[sem.type == "révisée", "id"]):
        if sid not in A or sid not in E:
            continue
        tr_ = cor.at[sid, "transformation_cnuced"] if sid in cor.index else "growthr"
        ca_, ce_ = variations(A[sid], tr_), variations(E[sid], tr_)
        _, sc_ = echelle(ce_)
        com_ = ca_.index.intersection(ce_.index)
        dlt = (ce_[com_] - ca_[com_]).abs().dropna()
        sensibles += int((dlt >= 0.1 * sc_).sum()) if pd.notna(sc_) else 0
    alertes = []
    liste = []  # liste de vérification de la semaine (nouvelles valeurs et lots de révisions), classée par écart

    # Fenêtres de révision annuelle des sources (paramètre externe) : une révision vue pendant ces mois est attendue
    rev_ann = {}
    ra_path = os.path.join(ICI, "calendrier_revisions_annuelles.csv")
    if os.path.exists(ra_path):
        ra = pd.read_csv(ra_path, sep=";", dtype=str)
        rev_ann = {r.id: set(r.mois.split(",")) for _, r in ra.iterrows()}

    def alerte(sid, per, controle, detail):
        alertes.append({"id": sid, "series": nom(sid), "period": per, "check": controle, "detail": detail,
                        "weight_pct": poids.get(sid, np.nan), "gravite": GRAVITE[controle]})

    # 1. Nouvelles périodes : variation atypique, erreur d'échelle
    nouv = sem[sem.type == "nouvelle"].copy()
    lignes_nouv = []
    for _, r in nouv.iterrows():
        sid, per = r.id, r.periode
        s = E.get(sid, pd.Series(dtype=float))
        tr = cor.at[sid, "transformation_cnuced"] if sid in cor.index else "growthr"
        ch = variations(s, tr)
        c = ch.get(per, np.nan)
        med, sc = echelle(ch.drop(per, errors="ignore"))
        z = (c - med) / sc if pd.notna(c) and pd.notna(sc) else np.nan
        prev = s.get(periodes_avant(per, 1), np.nan)
        if pd.notna(prev) and prev > 0 and pd.notna(r.valeur) and r.valeur > 0 and tr == "growthr":
            ratio = r.valeur / prev
            if ratio >= RATIO_ECHELLE or ratio <= 1 / RATIO_ECHELLE:
                alerte(sid, per, "possible scale error", f"level x{ratio:.2f} vs previous period")
        if pd.notna(z) and abs(z) >= Z_ATYPIQUE and sid in actives:
            alerte(sid, per, "unusual change", f"change {fmt(c)}{' %' if tr == 'growthr' else ''}, {z:+.1f} robust SD")
        if pd.notna(z) and sid in actives:
            liste.append({"Series": nom(sid), "Item": f"new value {per}", "score": abs(z),
                          "Detail": f"change {fmt(c)}{' %' if tr == 'growthr' else ''}, {z:+.1f} robust SD from the series' usual change",
                          "weight": poids.get(sid, np.nan)})
        lignes_nouv.append({"Series": nom(sid), "Period": per, "Value": fmt(r.valeur, 4),
                            "Change": fmt(c) + (" %" if tr == "growthr" and pd.notna(c) else ""),
                            "Robust z": fmt(z, 1), "Seen on": r.debut_validite,
                            "Date reliability": traduire(r.fiabilite_date)})

    # 2. Révisions (24 derniers mois) : taille et changement de signe
    lignes_rev = []
    for sid in sorted(set(sem[sem.type == "révisée"].id)):
        a_, e_ = A.get(sid), E.get(sid)
        if a_ is None or e_ is None:
            continue
        tr = cor.at[sid, "transformation_cnuced"] if sid in cor.index else "growthr"
        commun = a_.index.intersection(e_.index)
        dern = e_.index.max()
        recent = [p for p in commun if p > periodes_avant(dern, MOIS_RECENTS if "Q" not in dern else MOIS_RECENTS // 3)]
        revs = (e_[commun] - a_[commun]).abs()
        n_rev = int((revs > 1e-9 * a_[commun].abs().clip(lower=1)).sum())
        chA, chE = variations(a_, tr), variations(e_, tr)
        _, sc = echelle(chE)
        pire, pire_p, signes = 0.0, "", []
        for p in recent:
            if not pd.notna(a_[p]) or not pd.notna(e_[p]) or abs(e_[p] - a_[p]) <= 1e-9 * max(1, abs(a_[p])):
                continue
            # révision mesurée sur la croissance (ce que reçoit le modèle), pas sur le niveau : une révision annuelle
            # qui décale tout le niveau change peu les croissances (constat ALFRED du 11.11.2026)
            rv = chE.get(p, np.nan) - chA.get(p, np.nan)
            zr = abs(rv) / sc if pd.notna(sc) and pd.notna(rv) else np.nan
            if pd.notna(zr) and zr > pire:
                pire, pire_p = zr, p
            ca, ce = chA.get(p, np.nan), chE.get(p, np.nan)
            if pd.notna(ca) and pd.notna(ce) and np.sign(ca) != np.sign(ce) and pd.notna(sc) and min(abs(ca), abs(ce)) > 0.25 * sc:
                signes.append(p)
        jours = sorted(set(sem[(sem.id == sid) & (sem.type == "révisée")].debut_validite))
        attendue = any(j[5:7] in rev_ann.get(sid, set()) for j in jours)
        if sid in actives and not attendue:
            if pire >= Z_REVISION:
                alerte(sid, pire_p, "large revision", f"{pire:.1f} x a typical monthly/quarterly change")
            for p in signes:
                alerte(sid, p, "sign of change reversed", f"change {fmt(chA[p])} -> {fmt(chE[p])}")
            if pire > 0:
                liste.append({"Series": nom(sid), "Item": f"revisions ({n_rev} values)", "score": pire,
                              "Detail": f"largest recent revision {pire:.1f} x typical change ({pire_p})"
                                        + (f"; sign reversed in {', '.join(signes)}" if signes else ""),
                              "weight": poids.get(sid, np.nan)})
        lignes_rev.append({"Series": nom(sid), "Revised periods": n_rev,
                           "Oldest revised": min(p for p in commun if abs(e_[p] - a_[p]) > 1e-9 * max(1, abs(a_[p]))) if n_rev else "",
                           "Largest recent revision (x typical change)": fmt(pire, 1) if pire else "",
                           "Sign reversals": ", ".join(signes), "Seen on": ", ".join(jours),
                           "Expected (annual revision)": "yes" if attendue else "",
                           "Source": cat.at[sid, "source"]})

    # 3. Attendues mais pas collectées : calendrier officiel, puis délai habituel
    cal_path = os.path.join(RACINE, "tableau_de_bord", "calendrier_officiel.csv")
    lignes_att = []
    if os.path.exists(cal_path):
        cal = pd.read_csv(cal_path, sep=";", dtype=str)
        cpb = [i for i in cat.index if i.startswith("export_volumes_") and "incl_forecasts" not in i]
        for _, r in cal.iterrows():
            ids = cpb if r.serie.startswith("Export volumes (CPB") else list(cat.index[cat.series == r.serie])
            for sid in ids:
                s = E.get(sid)
                if r.date_annoncee <= fin and (s is None or r.periode not in s.index):
                    alerte(sid, r.periode, "expected but not collected", f"announced for {r.date_annoncee}")
                    lignes_att.append({"Series": nom(sid), "Period": r.periode, "Announced": r.date_annoncee, "Basis": "official calendar"})
    for sid in actives:
        if "incl_forecasts" in sid or sid not in cor.index or sid not in E:
            continue
        lag = int(cor.at[sid, "publication_lag_mois"])
        dern = E[sid].dropna().index.max()
        sure = periode_sure("Q" in dern, lag, jour)
        if sure and dern < sure and not any(x["Series"] == nom(sid) for x in lignes_att):
            alerte(sid, sure, "behind usual lag", f"latest collected {dern}, {sure} expected with a {lag}-month lag")
            lignes_att.append({"Series": nom(sid), "Period": sure, "Announced": "", "Basis": f"usual lag ({lag} months), latest {dern}"})

    # 4. Valeur répétée (série possiblement figée)
    for sid in actives:
        s = E.get(sid)
        if s is not None and len(s.dropna()) >= REPETITIONS:
            der = s.dropna().iloc[-REPETITIONS:]
            if der.nunique() == 1:
                alerte(sid, der.index[-1], "repeated value", f"same value over the last {REPETITIONS} periods")

    # 5. Collecte : dernier essai de la semaine en échec
    jw = journal[(journal.date > debut) & (journal.date <= fin)]
    dernier = jw.groupby("serie").tail(1)
    for _, r in dernier[dernier.statut.isin(["échec", "suspecte"])].iterrows():
        if r.serie in cat.index:
            alerte(r.serie, "", "collection failed", f"last attempt {r.date}: {r.detail[:80]}")

    # 6. Après la mise à jour CNUCED du jour (si l'archive des nowcasts la contient)
    contrib_path = os.path.join(RACINE, "nowcasts_unctad_archive", "derived", "contributions_long.csv")
    apres = None
    if os.path.exists(contrib_path):
        co_all = pd.read_csv(contrib_path)
        co_all = co_all[(co_all.vintage == fin) & (co_all.series != "Impact of revisions") & co_all.contribution_pp.notna()]
        co = co_all[co_all.week == fin]
        if len(co):
            cle = {f"{cat.at[i, 'grouping']} - {cat.at[i, 'series']}": i for i in cat.index}
            co_all = co_all.assign(id=co_all.series.map(cle))
            news = set(co.series.map(cle).dropna())
            arr = set(nouv.id) | set(sem[sem.type == "révisée"].id)
            avant = co_all[co_all.week < fin].groupby("id").week.max()
            sans = []
            for i in sorted((set(nouv.id) - news) & set(actives)):
                w = avant.get(i)
                vu = nouv[nouv.id == i].debut_validite.min()  # premier jour où la collecte a vu une nouvelle valeur
                # « Déjà dans les nowcasts » seulement si leur dernière contribution est postérieure à ce jour :
                # sinon la nouvelle valeur n'a pas encore été utilisée (ex. CPB de septembre, vue le 26.11).
                deja = w is not None and pd.Timestamp(w) >= jour - pd.Timedelta(days=28) and str(w)[:10] >= str(vu)[:10]
                sans.append(nom(i) + (f" (already in the nowcasts on {pd.Timestamp(w).strftime('%d.%m')})" if deja else ""))
            apres = {"news": sorted(news), "news_sans_collecte": sorted(news - arr), "collecte_sans_news": sans}

    # 7. Séries muettes dans les nowcasts publiés : cochées dans la Metadata, mais sans contribution depuis N semaines
    lignes_muettes = []
    metas = sorted(f for f in glob.glob(os.path.join(RACINE, "nowcasts_unctad_archive", "metadata", "*_input_series.csv"))
                   if os.path.basename(f)[:10] <= fin)
    if os.path.exists(contrib_path) and metas:
        cc = pd.read_csv(contrib_path)
        cc = cc[(cc.week <= fin) & (cc.vintage <= fin) & (cc.series != "Impact of revisions") & cc.contribution_pp.notna()]
        meta = pd.read_csv(metas[-1], sep=";")
        cle_m = {f"{cat.at[i, 'grouping']} - {cat.at[i, 'series']}": i for i in cat.index}
        for nc, col in {"merch_vol": "volumes", "merch_val": "values", "serv": "services"}.items():
            ccn = cc[cc.nowcast == nc]
            if ccn.empty or col not in meta.columns:
                continue
            debut_nc = pd.Timestamp(ccn.week.min())
            derniere = ccn.groupby("series").week.max()
            for _, m in meta[meta[col] == 1].iterrows():
                k = f"{m.grouping} - {m.series}"
                sid = cle_m.get(k)
                if sid is None:
                    continue
                w = derniere.get(k)
                depuis = pd.Timestamp(w) if w is not None else debut_nc
                nsem = (jour - depuis).days / 7
                if nsem >= (MUETTE_TRIM if m.frequency == "Quarterly" else MUETTE_MENS):
                    quand = pd.Timestamp(w).strftime("%d.%m.%Y") if w is not None else f"none since {debut_nc:%d.%m.%Y} (start of the archived files)"
                    alerte(sid, "", "silent in the nowcasts", f"no contribution in {nc} for {nsem:.0f} weeks (last: {quand})")
                    lignes_muettes.append({"Series": nom(sid), "Nowcast": nc, "Last contribution": quand, "Weeks": f"{nsem:.0f}"})

    # ---------- écriture ----------
    os.makedirs(SORTIE, exist_ok=True)
    al = pd.DataFrame(alertes, columns=["id", "series", "period", "check", "detail", "weight_pct", "gravite"])
    al = al.sort_values(["gravite", "weight_pct"], ascending=[False, False])
    al.drop(columns="gravite").to_csv(os.path.join(SORTIE, f"alertes_{fin}.csv"), sep=";", index=False)

    d1 = (pd.Timestamp(debut) + pd.Timedelta(days=1)).strftime("%d.%m")
    md = [f"# Input data control report – week of {d1} to {pd.Timestamp(fin).strftime('%d.%m.%Y')}\n",
          "_Prototype. Public data only: daily collection of the 65 public input series, the published nowcast files "
          "and the sources' release calendars. Alerts are questions to check, not confirmed errors._\n",
          *bandeau_pannes(fin),
          "## 1. Summary\n",
          f"- **{len(nouv)} new periods** in {nouv.id.nunique()} series.",
          f"- **{int((sem.type == 'révisée').sum())} revised values** in {sem[sem.type == 'révisée'].id.nunique()} series "
          f"({sensibles} of them move a growth rate or change by at least a tenth of the series' typical change).",
          f"- **{len(al)} alerts** ({int((al.gravite >= 2).sum())} high priority), on the {len(actives)} series that currently feed a nowcast.",
          f"- {len(lignes_att)} releases expected but not yet collected.",
          f"- {len(lignes_muettes)} series x nowcast pairs without any contribution for {MUETTE_MENS} weeks or more.\n",
          f"## 2. This week's checking list (top {TAILLE_LISTE})\n",
          f"_The {TAILLE_LISTE} most unusual items of the week, whatever their size: new values ranked by robust z, revision "
          "batches by the size of their largest recent revision (in typical changes). Revisions inside a source's annual "
          "revision window are left out. In tests on hidden errors, a list of 3 to 5 checks caught 84 to 93% of the errors "
          "that move the nowcast, against none at the former threshold._\n",
          table_md(pd.DataFrame(liste).sort_values("score", ascending=False).head(TAILLE_LISTE)
                   .assign(Rank=lambda d: range(1, len(d) + 1), score=lambda d: d.score.map(lambda x: fmt(x, 1)),
                           weight=lambda d: d.weight.map(lambda x: fmt(x, 1)))
                   [["Rank", "Series", "Item", "Detail", "score", "weight"]]
                   .rename(columns={"score": "Score (SD)", "weight": "Weight (%)"}) if liste else pd.DataFrame()),
          "## 3. Alerts to check\n",
          "_Sorted by type, then by the series' share of nowcast movements since June (weight)._\n",
          table_md(al.assign(weight_pct=al.weight_pct.map(lambda x: fmt(x, 1)))
                   [["series", "period", "check", "detail", "weight_pct"]]
                   .rename(columns={"series": "Series", "period": "Period", "check": "Check", "detail": "Detail", "weight_pct": "Weight (%)"})),
          "## 4. Series silent in the published nowcasts\n",
          f"_Ticked in the Metadata list, but no contribution (news or revisions) for {MUETTE_MENS} weeks or more "
          f"({MUETTE_TRIM} for quarterly series)._\n",
          table_md(pd.DataFrame(lignes_muettes)),
          "## 5. New data this week\n", table_md(pd.DataFrame(lignes_nouv)),
          "## 6. Expected but not yet collected\n", table_md(pd.DataFrame(lignes_att)),
          "## 7. Revisions\n",
          "_Revision size is the change in the period's growth rate (or change), compared with the series' typical change (robust SD of month-on-month or quarter-on-quarter changes), over the last 24 months._\n",
          table_md(pd.DataFrame(lignes_rev).sort_values("Largest recent revision (x typical change)", ascending=False, key=lambda c: pd.to_numeric(c, errors="coerce")) if lignes_rev else pd.DataFrame()),
          "## 8. After today's UNCTAD update\n"]
    if apres is None:
        md.append("_Today's nowcast files are not archived yet: run `outils/mettre_a_jour.py`, then this script again._\n")
    else:
        md += [f"- Series with news this week: {len(apres['news'])}.",
               f"- News without a new or revised value in the collection: {', '.join(nom(i) for i in apres['news_sans_collecte']) or 'none'}.",
               "- New data collected without news in the nowcasts this week (a date in brackets means the nowcasts used it earlier, "
               "i.e. the collection saw it late): " + ("; ".join(apres["collecte_sans_news"]) or "none") + ".\n"]
    md += ["## Notes\n",
           f"- Thresholds are provisional: unusual change ≥ {Z_ATYPIQUE:g} robust SD (same as the engine in controle_production since 14.12.2026; was 3 from 16.11 to 13.12.2026); large revision ≥ 1 typical change, "
           "except inside a source's annual revision window (calendrier_revisions_annuelles.csv); scale error = level ×10 or ÷10; "
           f"silent series = no contribution for {MUETTE_MENS} weeks ({MUETTE_TRIM} if quarterly); checking list = top {TAILLE_LISTE} items by robust z.",
           "- Collection dates are reliable to one day, except OECD series up to 10.11.2026 (stale cache, fixed) and 26-27.10.2026 (OECD API unreachable).",
           "- Series that no longer feed any nowcast are collected but not checked."]
    with open(os.path.join(SORTIE, f"rapport_controle_{fin}.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print(f"\nRapport : rapports/rapport_controle_{fin}.md ; {len(al)} alertes")
    print(al.groupby("check").size().to_string() if len(al) else "aucune alerte")


if __name__ == "__main__":
    main()
