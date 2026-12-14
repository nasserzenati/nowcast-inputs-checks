"""Classement des alertes de retard pour la page publique (14.12.2026, retour de Daniel Hopp) : les séries arrêtées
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
