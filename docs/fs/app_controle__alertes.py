"""Classement des alertes de retard pour la page publique (14.12.2026) : les séries arrêtées
d'abord, de plus en plus visibles avec le retard. Fonctions pures, testées (controle_production/tests, class Alertes)."""
import re

TEMPS = {"late data", "probably discontinued", "silent in the nowcasts", "download failure", "release later than usual",
         "group back to an older version", "group partly updated", "latest month went back", "series missing"}


def retard(details):
    """Months behind (late data) and days later (release later than usual) read in the alert details."""
    mois = [int(m) for m in re.findall(r"(\d+) months behind", details)]
    jours_ = [int(m) for m in re.findall(r"\((\d+) days later\)", details)]
    return (max(mois) if mois else 0), (max(jours_) if jours_ else 0)


def niveau_retard(r):
    """Label and colour, more urgent the later the series: stopped (a year or more) > very late > late > behind."""
    if r.mois >= 12 or "probably discontinued" in r.checks:
        return f"Stopped, to fix \u00b7 {r.mois} months", "critique", 0
    if r.mois >= 6:
        return f"Very late \u00b7 {r.mois} months", "critique", 1
    if r.mois >= 2:
        return f"Late \u00b7 {r.mois} months", "eleve", 2
    if r.jours:
        return f"Behind \u00b7 {r.jours} days", "normal", 3
    return "Not updated", "normal", 3


OK_COLLECTE = {"ok", "inchangée", "modifiée"}
ECHEC_COLLECTE = {"échec", "suspecte"}  # suspecte: series shorter than the version in force, not used (22.12.2026)


def echecs_collecte(journal, jour):
    """Download failures of the public collection (collecte_entrees/archive/journal.csv), the ideal case of
    14.12.2026: an alert from the collection code failing, not from the data being late. For each series whose last
    collected day on or before `jour` ended in failure (no successful pass that day), the number of failing days in a row,
    the last success and the last error. Days with only manual or information rows do not count either way."""
    import pandas as pd
    j = journal[journal.date <= jour]
    j = j[j.statut.isin(OK_COLLECTE | ECHEC_COLLECTE)]
    if j.empty:
        return pd.DataFrame(columns=["serie", "jours", "dernier_succes", "erreur"])
    par_jour = j.groupby(["serie", "date"]).statut.apply(lambda s: bool(set(s) & OK_COLLECTE)).reset_index(name="ok")
    out = []
    for serie, g in par_jour.sort_values("date").groupby("serie"):
        if g.ok.iloc[-1]:
            continue
        reussis = g[g.ok]
        depuis = g[g.date > reussis.date.max()] if len(reussis) else g
        erreur = j[(j.serie == serie) & j.statut.isin(ECHEC_COLLECTE)].detail.iloc[-1]
        out.append({"serie": serie, "jours": len(depuis),
                    "dernier_succes": reussis.date.max() if len(reussis) else "", "erreur": erreur})
    return pd.DataFrame(out, columns=["serie", "jours", "dernier_succes", "erreur"])
