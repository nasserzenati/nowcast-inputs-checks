"""Weekly comparison of the production inputs with the public collection (04.12.2026). Validation level 5 (ESS):
the same series compared with another source.

The input checks (controle_hebdo.py) look at each source on its own. A value can be wrong and still look normal in its
own history: a series dated one month off looks normal on its own, and no check of one source alone can see
it. The public collection downloads the same 65 series from the sources'
websites (57 with the same source and code as production, 6 from an alternative public source, 2 different series),
so each week the two can be compared month by month. Checks, on the model inputs present in both:
  1. Dated off by months    (same source and code): the production series is identical to the public one once moved
                            by 1 or 2 months over the last 36 months, and not as dated. Reports since when, and which
                            month of the source the latest production month really is.
  2. Value differs from the source (same source and code): over the last 24 months, months that differ by more than
                            half a typical change of the series (robust, as in controle_hebdo.py).
  3. Newer data at the source: the public collection has later months than production, and already had them in the
                            previous week (production had a weekly update to pick them up). Also for alternative
                            sources: a frozen production series that a public source keeps up to date.
  4. Older data in the public collection: production has later months (a gap of the collection, not of production).
Thresholds: config_controles.json, "comparison". Follow-up and review log as the input checks (side "sources").
Before running: python3 sources/exporter_collecte_publique.py --rebuild (public export of the same Tuesday).
Usage:  python3 comparer_sources.py [--date YYYY-MM-DD] [--suivi] [--suivi-dir DIR] [--journal FILE] [--today YYYY-MM-DD]
Writes rapports/sources_check_YYYY-MM-DD.md and rapports/sources_alerts_YYYY-MM-DD.csv.
"""
import argparse, glob, json, os
from datetime import date

import numpy as np
import pandas as pd

import controle_hebdo as ch
import suivi_alertes as suivi

ICI = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(ICI, "config_controles.json")) as _f:
    _CONFIG = json.load(_f)
K = _CONFIG["comparison"]
SOURCES = {k: v for k, v in _CONFIG["sources"].items() if not k.startswith("_")}


def dossier(source, nowcasts=None):
    return nowcasts or os.path.normpath(os.path.join(ICI, SOURCES[source]["folder"]))


def semaines(nc):
    f = glob.glob(os.path.join(nc, "nowcast_data_update", "output", "20*_database.csv"))
    return {os.path.basename(x)[:10]: x for x in f}


def variations(s, niveau):
    return s.pct_change(fill_method=None) if niveau else s.diff()


def ecart(p, u, niveau):
    """Gap between production and public values: relative for level series, absolute for balances."""
    return (p / u - 1).where(u.abs() > 1e-12) if niveau else (p - u)


def decalage(p, u, niveau, mad):
    """Shift k (months) that makes the public series match production: {k: median gap, in typical changes of the
    series} over the window. Typical changes, not percentages: a smooth index (an OECD composite indicator) moves by
    0.1% a month, so a one-month shift changes it very little in % but by about one typical change."""
    fin = min(p.index.max(), u.index.max())
    debut = fin - pd.DateOffset(months=K["shift_window_months"])
    out = {}
    for k in range(-K["shift_max_months"], K["shift_max_months"] + 1):
        q = u.copy()
        q.index = q.index + pd.DateOffset(months=k)
        c = p.index.intersection(q.index)
        c = c[(c > debut) & (c <= fin)]
        if len(c) >= K["shift_min_months"]:
            out[k] = float((ecart(p[c], q[c], niveau).abs() / mad).median())
    return out


def depuis_decale(p, u, k, niveau, mad):
    """First month of the latest run of months where production equals the public series moved by k months, within a
    tenth of a typical change (small routine revisions, such as 0.1 point on a survey balance, do not break the run)."""
    q = u.copy()
    q.index = q.index + pd.DateOffset(months=k)
    c = p.index.intersection(q.index).sort_values()
    tol = 0.1 * mad if pd.notna(mad) and mad > 0 else 1e-6
    egal = ecart(p[c], q[c], niveau).abs().fillna(np.inf) <= tol
    debut = None
    for m in reversed(c):
        if not egal[m]:
            break
        debut = m
    return debut


def comparer(jour, prod_nc, pub_nc, alerte, remplace=None):
    """remplace: {"production": DataFrame, "public": DataFrame} to use instead of this week's files (injection tests)."""
    remplace = remplace or {}
    cat_p, modeles = ch.lire(prod_nc)
    cat_u = pd.read_csv(os.path.join(pub_nc, "nowcast_data_update", "helper", "catalog.csv")).set_index("code")
    sp, su = semaines(prod_nc), semaines(pub_nc)
    P = remplace["production"] if "production" in remplace else ch.lire_base(sp[jour]).set_index("date")
    U = remplace["public"] if "public" in remplace else ch.lire_base(su[jour]).set_index("date")
    avant = sorted(d for d in su if d < jour)
    U_prec = None
    if avant:
        with ch.garde(alerte, "ALL", f"reading the public database of {avant[-1]}"):  # only for "since when"
            U_prec = ch.lire_base(su[avant[-1]]).set_index("date")
    n = 0
    for v in sorted(set(modeles) & set(cat_u.index)):
        if v not in P or v not in U:
            continue  # a series missing on one side is reported by the input checks of that side
        with ch.garde(alerte, v, "comparison with the public collection"):  # one series never stops the others
            n += comparer_serie(v, P, U, U_prec, cat_p, cat_u, su, avant, jour, alerte)
    return n, cat_p, modeles


def comparer_serie(v, P, U, U_prec, cat_p, cat_u, su, avant, jour, alerte):
    """The four comparisons for one series; returns 1 if the series was compared."""
    p, u = P[v].dropna(), U[v].dropna()
    if not len(p) or not len(u):
        return 0
    match = cat_u.at[v, "match"] if "match" in cat_u else "same source and code"
    meme = match == "same source and code"
    niveau = str(cat_p.at[v, "transformation"] if v in cat_p.index else cat_u.at[v, "transformation"]).startswith("growthr")
    lp, lu = p.index.max(), u.index.max()
    ch_u = variations(u, niveau)  # typical change of the series (robust), the unit of every gap below
    hist = ch_u[ch_u.index >= lu - pd.DateOffset(years=K["history_years"])].dropna()
    mad = (hist - hist.median()).abs().median() * 1.4826 if len(hist) >= K["min_observations"] else np.nan
    # 1. dated off by k months
    if meme and pd.notna(mad) and mad > 0:
        g = decalage(p, u, niveau, mad)
        if g:
            k = min(g, key=g.get)
            if (k != 0 and g[k] <= K["shift_max_gap_typical_changes"]
                    and g.get(0, np.inf) >= K["shift_min_gap_as_dated_typical_changes"]):
                d = depuis_decale(p, u, k, niveau, mad)
                tot = "early" if k < 0 else "late"
                alerte("dated off by months", v, f"production is the public source dated {abs(k)} month(s) {tot}"
                       + (f" since {d:%Y-%m}" if d is not None else "") + f": production's {lp:%Y-%m} is the "
                       f"source's {lp - pd.DateOffset(months=k):%Y-%m} (median gap {g[k]:.2f} typical changes "
                       f"once moved, {g.get(0, np.nan):.1f} as dated)", 3, mois=d, valeur=p.iloc[-1], ref=u.iloc[-1])
                return 1  # the other comparisons would only repeat this one
    # 2. values that differ from the source (same source and code only)
    if meme:
        c = p.index.intersection(u.index)
        c = c[c > min(lp, lu) - pd.DateOffset(months=K["value_window_months"])]
        if len(c) and pd.notna(mad) and mad > 0:
            e = (ecart(p[c], u[c], niveau).abs() / mad).dropna()
            gros = e[e > K["value_gap_typical_changes"]]
            if len(gros):
                m = gros.idxmax()
                alerte("value differs from the source", v,
                       f"{len(gros)} of {len(c)} recent months differ, largest {m:%Y-%m}: {p[m]:.6g} in production, "
                       f"{u[m]:.6g} at the source ({gros[m]:.1f} typical changes)"
                       + ("; the whole window differs: another release or base year?" if len(gros) >= K["whole_window_share"] * len(c) else ""),
                       2, mois=m, valeur=p[m], ref=u[m])
    # 3-4. forecast series (fc_*): the public horizon is longer than production's, not newer data (07.12.2026)
    if v.startswith("fc_"):
        return 1
    # 3. newer data at the source, already there the week before
    if lu > lp:
        deja = U_prec is not None and v in U_prec and U_prec[v].dropna().index.max() > lp
        if deja:
            debut = jour
            for d in reversed(avant):
                x = ch.lire_base(su[d], usecols=lambda col: col in ("date", v))
                if v not in x or x.loc[x[v].notna(), "date"].max() <= lp:
                    break
                debut = d
            alt = "" if meme else f"; {match}: {cat_u.at[v, 'source']}"
            alerte("newer data at the source", v, f"public source up to {lu:%Y-%m} (since {debut} at least), "
                   f"production up to {lp:%Y-%m}{alt}", 2, mois=lp + pd.DateOffset(months=1), valeur=None)
    # 4. the public collection is behind production (a gap of the collection)
    elif lp > lu and meme:
        alerte("older data in the public collection", v, f"production up to {lp:%Y-%m}, public collection up to "
               f"{lu:%Y-%m}", 1, mois=lu + pd.DateOffset(months=1), part="public collection")
    return 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="week to compare, YYYY-MM-DD (default: latest week present in both sources)")
    ap.add_argument("--production", help="folder of the production source (default: config)")
    ap.add_argument("--public", help="folder of the public export (default: config)")
    ap.add_argument("--suivi", action="store_true", help="follow alerts across weeks even with --date")
    ap.add_argument("--suivi-dir", default=ch.ETAT, help="folder of the follow-up state (tests use a temporary one)")
    ap.add_argument("--journal", default=ch.JOURNAL, help="review log (journal_revue.csv)")
    ap.add_argument("--today", help="date of the run (default: today; tests set it)")
    a = ap.parse_args()
    prod_nc, pub_nc = dossier("production", a.production), dossier("public", a.public)
    communes = sorted(set(semaines(prod_nc)) & set(semaines(pub_nc)))
    if a.date:
        a.date = date.fromisoformat(a.date).isoformat()
        communes = [d for d in communes if d <= a.date]
    if not communes:
        raise SystemExit("No week present in both the production and the public export: run "
                         "sources/exporter_collecte_publique.py first.")
    jour = communes[-1]
    alertes = []
    cat_p = None

    def champ(v, c, defaut):  # a field of the production catalogue, whatever state the catalogue is in
        ok = isinstance(cat_p, pd.DataFrame) and c in cat_p.columns and v in cat_p.index
        x = cat_p.at[v, c] if ok else defaut
        return defaut if not isinstance(x, str) and pd.isna(x) or str(x).strip() == "" else x

    nom = lambda v: champ(v, "name", "whole database" if v == "ALL" else v)

    def alerte(check, v, detail, gravite, mois=None, valeur=None, base="", part="", ref=None):
        num = lambda x: f"{float(x):.10g}" if x is not None and pd.notna(x) else ""
        alertes.append({"date": jour, "check": check, "series": v,
                        "name": nom(v), "source": champ(v, "source", ""),
                        "models": "+".join(modeles.get(v, [])) if cat_p is not None else "",
                        "detail": detail, "severity": gravite, "month": f"{mois:%Y-%m}" if mois is not None else "",
                        "value": num(valeur), "base": base, "part": part, "ref": num(ref)})

    modeles, n = {}, 0
    with ch.garde(alerte, "ALL", "reading the production catalogue"):
        cat_p, modeles = ch.lire(prod_nc)
    if a.date and jour != a.date:
        alerte("week missing", "ALL", f"no week {a.date} in both sources; compared {jour}", 3)
    with ch.garde(alerte, "ALL", "reading the databases to compare"):  # a damaged file: a report all the same
        n, cat_p, modeles = comparer(jour, prod_nc, pub_nc, alerte)
    if n == 0 and not any(x["check"] == "check could not run" for x in alertes):  # nothing compared: open alerts are
        alerte("check could not run", "ALL", "no model input present in both sources", 3)  # not verified, not resolved
    cols = ["date", "check", "series", "name", "source", "models", "detail", "severity", "month", "value", "base", "part", "ref"]
    al = pd.DataFrame(alertes, columns=cols).sort_values(["severity", "check"], ascending=[False, True])
    fermees = pd.DataFrame()
    suivi_actif = a.suivi or not a.date
    if suivi_actif:
        vue, fermees = suivi.suivre(al.rename(columns={"series": "target"}), "sources", jour, a.suivi_dir, a.journal,
                                    None, _CONFIG["inputs"]["value_alert_open_weeks"])
        al = vue.rename(columns={"target": "series"}) if len(vue) else al.iloc[0:0].assign(status="", first_seen="")
        fermees = fermees.rename(columns={"target": "series"}) if len(fermees) else fermees
        if len(al):  # rows carried from the state come back without name, source, models, date (review lot 3)
            for c, f in [("name", nom), ("source", lambda v: champ(v, "source", "")),
                         ("models", lambda v: "+".join(modeles.get(v, []))), ("date", lambda v: jour)]:
                if c not in al:
                    al[c] = ""
                m = al[c].isna() | al[c].astype(str).isin(["", "nan"])
                al.loc[m, c] = al.loc[m, "series"].map(f)
    os.makedirs(os.path.join(ICI, "rapports"), exist_ok=True)
    al.to_csv(os.path.join(ICI, "rapports", f"sources_alerts_{jour}.csv"), sep=";", index=False)
    lignes = [f"# Production inputs compared with the public collection – week of {jour}", "",
              f"{n} model inputs present in both sources (same Tuesday). The public collection is downloaded from the "
              "sources' websites; see collecte_entrees/correspondance_series_cnuced.csv for the match of each series.", ""]
    for c in ["dated off by months", "value differs from the source", "newer data at the source",
              "older data in the public collection"]:
        lignes.append(f"- {c.capitalize()}: {(al.check == c).sum()} series")
    lignes += ch.rapport_suivi(al, fermees) if suivi_actif else ch.rapport_simple(al)
    lignes += ["", "A gap is a question to check with the source, not a confirmed error: the public collection can be "
               "wrong too (a source changed, a download failed)."]
    with open(os.path.join(ICI, "rapports", f"sources_check_{jour}.md"), "w") as f:
        f.write("\n".join(lignes) + "\n")
    print("\n".join(lignes[:8]))
    print(f"... {len(al)} alerts -> rapports/sources_check_{jour}.md")


if __name__ == "__main__":
    main()
