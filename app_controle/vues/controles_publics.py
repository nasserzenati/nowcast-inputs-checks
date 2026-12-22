"""Page « Weekly checks » of the public page (14.12.2026): the input and output checks run on public data only.

The same checks and thresholds as on the production pipeline (controle_production/), run each week on the public
collection of the 65 input series and on the nowcast files published on UNCTADstat. Reads, without changing them:
controle_production/rapports/alerts_<date>_public.csv, checklist_<date>_public.csv, outputs_alerts_<date>_public.csv
and controle_production/catalogue_controles.csv. Shown instead of « Pipeline health » on the public page.
"""
import re
from html import escape

import pandas as pd
import streamlit as st

import donnees as d
import style

PROD = d.RACINE / "controle_production"
RAPPORTS = PROD / "rapports"
TON = {3: "critique", 2: "eleve", 1: "normal"}
NIVEAU = {3: "To check first", 2: "To check", 1: "For information"}
MODELES = {"merch_val": "Merchandise, values", "merch_vol": "Merchandise, volumes", "serv": "Services", "gdp": "GDP"}
SUIVI = {"new": (0, "New", "critique"), "confirmed error": (1, "Confirmed error", "critique"),
         "ongoing": (2, "Still open", "eleve"), "known issue": (3, "Known issue", "neutre")}


@st.cache_data(show_spinner=False)
def lire(chemin, _mtime):
    return pd.read_csv(chemin, sep=";", dtype=str, keep_default_na=False)


def mtime(p):
    return p.stat().st_mtime if p.exists() else 0


fichiers = sorted(f for f in RAPPORTS.glob("alerts_*_public.csv") if re.fullmatch(r"alerts_\d{4}-\d{2}-\d{2}_public", f.stem))
if not fichiers:
    style.entete("Public data", "Weekly checks", "No weekly check found")
    st.warning("No weekly check of the public collection yet.")
    st.stop()
jours = [f.stem[7:17] for f in fichiers]
gauche, droite = st.columns([6, 2], vertical_alignment="bottom")
jour = droite.selectbox("Weekly database", jours[::-1], format_func=d.fmt_date)
with gauche:
    style.entete("Public data", "Weekly checks",
                 f"Public collection of the 65 input series, weekly database of {d.fmt_date(jour)}", filet=False)
style.filet()
style.note("The same checks and thresholds as on UNCTAD's production pipeline, run each week on public data only: the "
           "65 input series downloaded from their sources' websites, and the nowcast files published on UNCTADstat. "
           "<b>Alerts are questions to check, not confirmed errors.</b>")

# ---------- résumé des nowcasts de la semaine (14.12.2026 ; règles fixes, sans IA) ----------
import resume  # noqa: E402

try:
    semaine_nc, phrases = resume.resumes(d.lire_contributions(), jour)
except Exception:  # noqa: BLE001  (no published files: the section says so)
    semaine_nc, phrases = None, []
style.section("The nowcasts this week", "What moved each published nowcast, from the contributions published on "
              "UNCTADstat: the change, the three inputs that moved it most, the rest and the revisions of past data.")
if phrases:
    _cat = d.lire_catalogue()
    style.cartes_resume([x for _, _, x in phrases], liens=dict(zip(_cat["series"], _cat.index)))  # each driver opens its page
    style.lien_page("Each nowcast week by week, with every contribution \u2192", "nowcasts")
    with st.expander("The same in words"):
        st.markdown("\n".join(f"- {x['phrase']}" for _, _, x in phrases))
    if semaine_nc != jour:
        style.petit(f"Latest published nowcasts on or before this week: {d.fmt_date(semaine_nc)}.")
else:
    style.petit("No published nowcast on or before this week.")

f_al = RAPPORTS / f"alerts_{jour}_public.csv"
al = lire(str(f_al), mtime(f_al))
al["severity"] = pd.to_numeric(al.severity, errors="coerce").fillna(1).astype(int)
if "status" not in al:
    al["status"], al["first_seen"] = "new", jour
al["status"] = al.status.replace("", "new")
al["ordre"] = al.status.map(lambda x: SUIVI.get(x, (4,))[0])
par_serie = (al.groupby("series").agg(severity=("severity", "max"), name=("name", "first"), models=("models", "first"),
                                     ordre=("ordre", "min"), since=("first_seen", "min"),
                                     checks=("check", lambda x: ", ".join(dict.fromkeys(x))),
                                     detail=("detail", lambda x: "; ".join(dict.fromkeys(x))))
             .reset_index().sort_values(["ordre", "severity", "series"], ascending=[True, False, True])) if len(al) else al

# production code (x_kr) -> id of the series page (merchandise_exports_south_korea), from the data dictionary
try:
    _dico = d.lire_dictionnaire()
    VERS_PAGE = {c: i for i, c in _dico["unctad_code_2024"].items() if c}
except Exception:  # noqa: BLE001
    VERS_PAGE = {}


try:
    NOMS = d.lire_catalogue()["series"].to_dict()  # series page id -> name
except Exception:  # noqa: BLE001
    NOMS = {}


def _serie(code, nom=""):
    """Series name as a link to its page when it has one."""
    if not nom and VERS_PAGE.get(code) in NOMS:
        nom = NOMS[VERS_PAGE[code]]
    texte = escape(nom or code)
    if code in VERS_PAGE:
        texte = f'<a href="series?id={escape(VERS_PAGE[code], quote=True)}" target="_self">{texte}</a>'
    return texte + (f' <span class="ac-petit">{escape(code)}</span>' if nom else "")


# ---------- indicateurs ----------
en_retard = set(al.loc[al.check.isin(["late data", "release later than usual"]), "series"])
muettes = set(al.loc[al.check == "silent in the nowcasts", "series"])
valeurs = set(al.loc[al.check.isin(["unusual new value", "possible scale error", "impossible value", "repeated value"]), "series"])


def _liste(series):
    """The series behind a card, each a link to its page, with what was seen."""
    x = al[al.series.isin(series)]
    return [f"{_serie(s, g['name'].iloc[0])}<br><span class='ac-petit'>{escape(', '.join(dict.fromkeys(g.check)))}</span>"
            for s, g in x.groupby("series", sort=True)]


style.indicateurs([
    {"nom": "Series with an alert", "valeur": par_serie.series.nunique() if len(al) else 0, "ton": "normal",
     "detail": f"{int((par_serie.ordre == 0).sum()) if len(al) else 0} new this week",
     "items": _liste(set(al.series)) if len(al) else []},
    {"nom": "Late or behind", "valeur": len(en_retard), "ton": "eleve" if en_retard else "ok",
     "detail": "later than usual, or months behind", "items": _liste(en_retard)},
    {"nom": "Silent in the nowcasts", "valeur": len(muettes), "ton": "eleve" if muettes else "ok",
     "detail": "no news in the published nowcasts for 10 weeks or more", "items": _liste(muettes)},
    {"nom": "Unusual values", "valeur": len(valeurs), "ton": "critique" if valeurs else "ok",
     "detail": "unusual change, scale, impossible or repeated value", "items": _liste(valeurs)},
])

# ---------- charge de la semaine (OPS-16) ----------
def _nouvelles(a):
    return a[a.status.replace("", "new") == "new"] if "status" in a else a


def charge(j):
    """New alerts of the week (inputs and published outputs) and the checking list: the items themselves."""
    f_in = RAPPORTS / f"alerts_{j}_public.csv"
    a_in = _nouvelles(lire(str(f_in), mtime(f_in)))
    f_out = RAPPORTS / f"outputs_alerts_{j}_public.csv"
    a_out = _nouvelles(lire(str(f_out), mtime(f_out))) if f_out.exists() else pd.DataFrame()
    f_l = RAPPORTS / f"checklist_{j}_public.csv"
    a_l = lire(str(f_l), mtime(f_l)).head(5) if f_l.exists() else pd.DataFrame()
    return a_in, a_out, a_l


def _items(a_in, a_out, a_l):
    """The items of a week, grouped like the columns."""
    entrees = [f"{_serie(r.series, r.get('name', ''))} \u00b7 <b>{escape(r.check)}</b><br>"
               f"<span class='ac-petit'>{escape(str(r.detail))}</span>" for _, r in a_in.iterrows()]
    sorties = [f'<a href="nowcasts" target="_self">{escape({"ALL": "All nowcasts"}.get(str(r.nowcast), MODELES.get(str(r.nowcast).lower(), str(r.nowcast))))}</a>'
               f"{(' ' + escape(str(r.period))) if str(r.get('period', '')) else ''} \u00b7 <b>{escape(r.check)}</b><br>"
               f"<span class='ac-petit'>{escape(str(r.detail))}</span>" for _, r in a_out.iterrows()]
    liste = [f"{_serie(r.series)} \u00b7 <b>{escape(str(r["item"]))}</b><br><span class='ac-petit'>{escape(str(r.detail))}</span>"
             for _, r in a_l.iterrows()]
    return [("New input alerts", entrees), ("New nowcast alerts", sorties), ("Checking list", liste)]


try:
    import json
    BUDGET = json.load(open(PROD / "config_controles.json"))["inputs"].get("alert_budget_week", 10)
except Exception:  # noqa: BLE001
    BUDGET = 10
style.section("Workload of the week", f"Items to look at: the new alerts (inputs and published nowcasts) and the "
              f"checking list, against a budget of about {BUDGET} a week. Alerts already seen stay open with nothing to do. "
              f"Click a week to see its items.")
semaines = []
for j in jours[-8:][::-1]:
    a_in, a_out, a_l = charge(j)
    a, b, c = len(a_in), len(a_out), len(a_l)
    semaines.append({"cellules": [d.fmt_date(j), str(a), str(b), str(c),
                                  style.etiquette(f"{a + b + c} / {BUDGET}", "ok" if a + b + c <= BUDGET else "eleve")],
                     "groupes": _items(a_in, a_out, a_l)})
style.semaines_depliables(["Week", "New input alerts", "New nowcast alerts", "Checking list", "Items to look at"], semaines)

# ---------- alertes (14.12.2026 : les séries arrêtées d'abord, de plus en plus visibles avec le
# retard ; ce qui ne demande rien, comme le mois de révision annuelle habituel, à part et replié) ----------
from alertes import TEMPS, echecs_collecte, niveau_retard, retard  # noqa: E402




def rangees(x, colonne_niveau):
    """Clickable rows: the series name opens its page (history, versions, arrivals)."""
    style.rangees_alertes([{
        "badge": colonne_niveau(r), "nom": r["name"] or r.series,
        "code": " \u00b7 ".join([r.series] + [MODELES.get(m, m) for m in str(r.models).split("+") if m]),
        "page": "series" if r.series in VERS_PAGE else None, "params": {"id": VERS_PAGE.get(r.series)},
        "checks": r.checks, "detail": r.detail} for _, r in x.iterrows()])


COLS = [("Priority", "ac-serre"), ("Series", "ac-large"), ("Models", ""), ("Checks", ""), ("Detail", "ac-large")]
if len(al):
    al["temps"] = al.check.isin(TEMPS)
    al["pour_info"] = al.severity <= 1
    g = (al.groupby("series").agg(name=("name", "first"), models=("models", "first"), severity=("severity", "max"),
                                  temps=("temps", "any"), pour_info=("pour_info", "all"), since=("first_seen", "min"),
                                  checks=("check", lambda x: ", ".join(dict.fromkeys(x))),
                                  detail=("detail", lambda x: "; ".join(dict.fromkeys(x))))
           .reset_index())
    g[["mois", "jours"]] = [retard(x) for x in g.detail]
    # shorter detail for stopped or late series: the badge already says how late; "probably discontinued" and "silent
    # in the nowcasts" repeat it, so only the other details are kept (all of them if nothing else is left)
    REDITES = {"probably discontinued", "silent in the nowcasts"}
    _court = al[~al.check.isin(REDITES)].groupby("series").detail.apply(lambda x: "; ".join(dict.fromkeys(x)))
    g["detail"] = [(_court.get(s) or d_) if t_ else d_ for s, d_, t_ in zip(g.series, g.detail, g.temps)]
    arretees = g[g.temps & ~g.pour_info].copy()
    valeurs = g[~g.temps & ~g.pour_info].copy()
    infos = g[g.pour_info].copy()

    style.section("Series stopped or late: to fix first",
                  "Series that stopped arriving, the latest first in importance: a year or more behind is treated as "
                  "stopped and needs a fix at the source or in the download.")
    # the collection code itself failing (14.12.2026): read in the daily collection log, not in the data
    try:
        _journal = pd.read_csv(d.COLLECTE / "archive" / "journal.csv", sep=";", dtype=str, keep_default_na=False)
        _echecs = echecs_collecte(_journal, jour)
        _jour_coll = _journal[_journal.date <= jour].date.max()
    except Exception:  # noqa: BLE001
        _echecs, _jour_coll = None, None
    if _echecs is not None and len(_echecs):
        _cat = d.lire_catalogue()
        style.rangees_alertes([{
            "badge": style.etiquette(f"Download failing \u00b7 {int(r.jours)} day{'s' if r.jours > 1 else ''}",
                                     "critique" if r.jours >= 3 else "eleve"),
            "nom": _cat.at[r.serie, "series"] if r.serie in _cat.index else r.serie, "code": r.serie,
            "page": "series" if r.serie in _cat.index else None, "params": {"id": r.serie},
            "checks": "download failed in the collection",
            "detail": f"{r.erreur}; last successful download {d.fmt_date(r.dernier_succes) if r.dernier_succes else 'never'}"}
            for _, r in _echecs.sort_values("jours", ascending=False).iterrows()])
    elif _jour_coll:
        style.petit(f"Collection code: every series downloaded without error on {d.fmt_date(_jour_coll)}, the last "
                    "collection day of this week.")
    if len(arretees):
        arretees["rang"] = [niveau_retard(r)[2] for _, r in arretees.iterrows()]
        arretees = arretees.sort_values(["rang", "mois", "jours"], ascending=[True, False, False])
        rangees(arretees, lambda r: style.etiquette(*niveau_retard(r)[:2]))
    else:
        _tard = int((infos.temps).sum())  # later than usual, for information only: listed at the bottom of the page
        style.note("<b>No series stopped or late beyond the usual.</b>"
                   + (f" {_tard} later than usual, for information below." if _tard else ""))

    style.section("Values to check", "Unusual, impossible, repeated or rescaled values and large revisions.")
    if len(valeurs):
        valeurs = valeurs.sort_values(["severity", "series"], ascending=[False, True])
        rangees(valeurs, lambda r: style.etiquette(NIVEAU[int(r.severity)], TON[int(r.severity)]))
    else:
        style.note("<b>No unusual value this week.</b>")

    if len(infos):
        with st.expander(f"For information, nothing to do ({len(infos)})"):
            rangees(infos, lambda r: style.etiquette("For information", "normal"))
else:
    style.note("<b>No alert this week.</b>")

# ---------- liste de contrôle ----------
f_liste = RAPPORTS / f"checklist_{jour}_public.csv"
if f_liste.exists():
    liste = lire(str(f_liste), mtime(f_liste))
    if len(liste):
        style.section("Checking list", "The 5 items of the week most likely to move the nowcasts, whatever the thresholds: "
                      "size of the change x weight of the series in the published nowcasts' weekly news. "
                      "Things to look at, not alerts.")
        style.tableau([("Rank", "ac-serre"), ("Series", "ac-large"), ("Item", ""), ("Detail", "ac-large"),
                       ("Weight (%)", "ac-nombre"), ("Alert", "")],
                      [[escape(str(r["rank"])), escape(r.series), escape(r["item"]), escape(r.detail),
                        f"{float(r.weight):.1f}" if r.weight != "" else "", escape(str(r.alert))]
                       for _, r in liste.head(5).iterrows()], compact=True)
        a_ouvrir = [s for s in dict.fromkeys(liste.head(5).series) if s in VERS_PAGE]
        if a_ouvrir:  # each series of the list opens its page
            for col, s in zip(st.columns(len(a_ouvrir)), a_ouvrir):
                style.lien_page(f"{s} \u2192", "series", {"id": VERS_PAGE[s]}, col)

# ---------- sorties ----------
style.section("Published nowcasts", "What comes out of the models, in the files published on UNCTADstat: nowcast not "
              "published, large weekly change, a nowcast moved by one input, news that do not add up, frozen nowcast, "
              "level out of range, one input dominating a quarter, stale inputs, information thinner than usual.")
sorties = sorted(f for f in RAPPORTS.glob("outputs_alerts_*_public.csv") if f.stem[15:25] <= jour)
if sorties:
    so = lire(str(sorties[-1]), mtime(sorties[-1]))
    if len(so):
        so["severity"] = pd.to_numeric(so.severity, errors="coerce").fillna(1).astype(int)
        so["status"] = so.status.replace("", "new") if "status" in so else "new"
        so["ordre"] = so.status.map(lambda x: SUIVI.get(x, (4,))[0])  # known issues (review log) go last
        so = so.sort_values(["ordre", "severity"], ascending=[True, False])
        statut = lambda s: style.etiquette(SUIVI.get(s, (4, s.capitalize(), "neutre"))[1], SUIVI.get(s, (4, "", "neutre"))[2])
        style.rangees_alertes([{
            "badge": style.etiquette(NIVEAU[int(r.severity)], TON[int(r.severity)]) + "<br>" + statut(r.status),
            "nom": f"{r.nowcast} {r.period}".strip(), "code": "published nowcast", "page": "nowcasts", "params": None,
            "checks": r.check, "detail": r.detail} for _, r in so.iterrows()])
    else:
        style.note("<b>No alert on the published nowcasts.</b>")
    style.petit(f"Published files of {d.fmt_date(sorties[-1].stem[15:25])}.")
else:
    style.petit("No output check of the published files yet.")

# ---------- sources de substitution (IN-26) ----------
style.section("Backup sources", "Each series with a validated backup source (another public provider of the same "
              "data) is compared with it every week. Backups are never used automatically.")
secours = sorted(RAPPORTS.glob("backup_alerts_*.csv"))  # the latest download, whatever the week shown
if secours:
    bs = lire(str(secours[-1]), mtime(secours[-1]))
    if len(bs):
        bs["severity"] = pd.to_numeric(bs.severity, errors="coerce").fillna(1).astype(int)
        style.tableau([("Priority", "ac-serre"), ("Series", "ac-large"), ("Check", ""), ("Month", ""), ("Detail", "ac-large")],
                      [[style.etiquette(NIVEAU[int(r.severity)], TON[int(r.severity)]), escape(r["name"]), escape(r.check),
                        escape(str(r.month)), escape(r.detail)] for _, r in bs.sort_values("severity", ascending=False).iterrows()],
                      compact=True)
    else:
        style.note("<b>No gap with the backup sources.</b>")
    style.petit(f"Backup sources downloaded on {d.fmt_date(secours[-1].stem[14:24])}. The backup of each series: page « Series ».")
else:
    style.petit("No comparison with the backup sources yet.")

style.petit("Every check, its rule and its status: page « Checks overview ». Thresholds: "
            "controle_production/config_controles.json. Code: github.com/nasserzenati/nowcast-inputs-checks.")
