"""Topline summary of the week for each published nowcast, written by fixed rules (no AI, no external call).

Asked by Daniel Hopp on 14.12.2026: « Q4 Merchandise trade nowcast revised up by x points from x to x, driven by
[top 3 drivers, remainder summarized] ». Input: the published contributions, one row per week, nowcast, target and
series (nowcasts_unctad_archive/derived/contributions_long.csv: vintage, nowcast, target, week, series,
contribution_pp, nowcast_pct). Pure functions, tested on fabricated cases (controle_production/tests, class Resume).
"""
import pandas as pd

NOMS = {"merch_val": "Merchandise trade, values", "merch_vol": "Merchandise trade, volumes",
        "serv": "Services trade", "gdp": "GDP"}
REVISIONS = "Impact of revisions"
TOP = 3          # drivers named one by one
SEUIL_PP = 0.005  # below this (points), a change is "unchanged" and revisions are not mentioned


def periode(cible):
    """2026Q4 -> Q4 2026; 2026 -> 2026."""
    c = str(cible)
    return f"{c[4:]} {c[:4]}" if "Q" in c else c


def court(serie):
    """'Industrial production - Industrial production index, Brazil' -> 'Industrial production index, Brazil'."""
    return str(serie).split(" - ", 1)[-1]


def pp(x):
    return f"{x:+.2f}".replace("-", "−")


def pct(x):
    return f"{x:.2f}%".replace("-", "−")


def phrase(nowcast, cible, avant, apres, contributions, top=TOP):
    """One sentence. contributions: {series: points} of the week, revisions under REVISIONS."""
    tete = f"{NOMS.get(nowcast, nowcast)}, {periode(cible)}"
    if avant is None:
        return f"{tete}: first published nowcast, {pct(apres)}."
    ecart = apres - avant
    if abs(ecart) < SEUIL_PP:
        texte = f"{tete}: unchanged at {pct(apres)}"
    else:
        texte = (f"{tete}: revised {'up' if ecart > 0 else 'down'} by {abs(ecart):.2f} points, "
                 f"from {pct(avant)} to {pct(apres)}")
    rev = contributions.get(REVISIONS, 0.0)
    news = {s: v for s, v in contributions.items() if s != REVISIONS and abs(v) > 1e-12}
    if news:
        tri = sorted(news, key=lambda s: -abs(news[s]))
        noms = [f"{court(s)} ({pp(news[s])})" for s in tri[:top]]
        texte += ", driven by " + (noms[0] if len(noms) == 1 else ", ".join(noms[:-1]) + " and " + noms[-1])
        reste = tri[top:]
        if reste:
            total = sum(news[s] for s in reste)
            texte += (f"; {len(reste)} other series together {pp(total)}" if abs(total) >= SEUIL_PP
                      else f"; {len(reste)} other series with almost no effect")
    elif abs(ecart) >= SEUIL_PP:
        texte += ", with no new data"
    if abs(rev) >= SEUIL_PP:
        texte += f"; revisions of past data {pp(rev)}"
    return texte + "."


def detail(nowcast, cible, avant, apres, contributions, top=TOP):
    """The same content as phrase(), as data for a card: level, change, top drivers, rest and revisions."""
    news = {s: v for s, v in contributions.items() if s != REVISIONS and abs(v) > 1e-12}
    tri = sorted(news, key=lambda s: -abs(news[s]))
    reste = tri[top:]
    return {"nowcast": nowcast, "cible": str(cible), "nom": NOMS.get(nowcast, nowcast), "periode": periode(cible), "avant": avant,
            "apres": apres, "ecart": None if avant is None else apres - avant,
            "moteurs": [(court(s), news[s]) for s in tri[:top]],
            "reste": (len(reste), sum(news[s] for s in reste)), "revisions": contributions.get(REVISIONS, 0.0),
            "phrase": phrase(nowcast, cible, avant, apres, contributions, top)}


def resumes(c, semaine):
    """Sentences for every nowcast and target published in the week `semaine` (YYYY-MM-DD), latest published week on
    or before it; each compared with the previous week of the same target. Returns (week used, [(nowcast, target,
    detail)]) ordered as NOMS, then by target; detail["phrase"] is the sentence."""
    c = c.copy()
    c["week"] = c["week"].astype(str)
    c["target"] = c["target"].astype(str)
    c = c.sort_values("vintage").drop_duplicates(["nowcast", "target", "week", "series"], keep="last")
    semaines = sorted(w for w in c.week.unique() if w <= semaine)
    if not semaines:
        return None, []
    w = semaines[-1]
    out = []
    for n in [k for k in NOMS if k in set(c.nowcast)]:
        for t in sorted(c[(c.nowcast == n) & (c.week == w)].target.unique()):
            x = c[(c.nowcast == n) & (c.target == t)]
            niveaux = x.groupby("week").nowcast_pct.last().sort_index()
            avant = niveaux[niveaux.index < w]
            ici = x[x.week == w]
            contrib = ici.groupby("series").contribution_pp.sum().to_dict()
            out.append((n, t, detail(n, t, float(avant.iloc[-1]) if len(avant) else None, float(niveaux[w]), contrib)))
    return w, out
