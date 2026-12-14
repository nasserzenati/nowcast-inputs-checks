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

# ---------- résumé des nowcasts de la semaine (14.12.2026, demande de Daniel Hopp ; règles fixes, sans IA) ----------
import resume  # noqa: E402

try:
    semaine_nc, phrases = resume.resumes(d.lire_contributions(), jour)
except Exception:  # noqa: BLE001  (no published files: the section says so)
    semaine_nc, phrases = None, []
style.section("The nowcasts this week", "What moved each published nowcast, from the contributions published on "
              "UNCTADstat: the change, the three inputs that moved it most, the rest and the revisions of past data.")
if phrases:
    style.cartes_resume([x for _, _, x in phrases])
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

# ---------- indicateurs ----------
en_retard = set(al.loc[al.check.isin(["late data", "release later than usual"]), "series"])
muettes = set(al.loc[al.check == "silent in the nowcasts", "series"])
valeurs = set(al.loc[al.check.isin(["unusual new value", "possible scale error", "impossible value", "repeated value"]), "series"])
style.indicateurs([
    {"nom": "Series with an alert", "valeur": par_serie.series.nunique() if len(al) else 0, "ton": "normal",
     "detail": f"{int((par_serie.ordre <= 1).sum()) if len(al) else 0} new this week"},
    {"nom": "Late or behind", "valeur": len(en_retard), "ton": "eleve" if en_retard else "ok",
     "detail": "later than usual, or months behind"},
    {"nom": "Silent in the nowcasts", "valeur": len(muettes), "ton": "eleve" if muettes else "ok",
     "detail": "no news in the published nowcasts for 10 weeks or more"},
    {"nom": "Unusual values", "valeur": len(valeurs), "ton": "critique" if valeurs else "ok",
     "detail": "unusual change, scale, impossible or repeated value"},
])

# ---------- charge de la semaine (OPS-16) ----------
def charge(j):
    """New alerts of the week (inputs and published outputs) and the checking list: items to look at."""
    f_in = RAPPORTS / f"alerts_{j}_public.csv"
    a_in = lire(str(f_in), mtime(f_in))
    n_in = int((a_in.status.replace("", "new") == "new").sum()) if "status" in a_in else len(a_in)
    f_out = RAPPORTS / f"outputs_alerts_{j}_public.csv"
    a_out = lire(str(f_out), mtime(f_out)) if f_out.exists() else pd.DataFrame()
    n_out = int((a_out.status.replace("", "new") == "new").sum()) if "status" in a_out else len(a_out)
    f_l = RAPPORTS / f"checklist_{j}_public.csv"
    n_l = min(5, len(lire(str(f_l), mtime(f_l)))) if f_l.exists() else 0
    return n_in, n_out, n_l


try:
    import json
    BUDGET = json.load(open(PROD / "config_controles.json"))["inputs"].get("alert_budget_week", 10)
except Exception:  # noqa: BLE001
    BUDGET = 10
n_in, n_out, n_l = charge(jour)
total = n_in + n_out + n_l
style.section("Workload of the week", f"Items to look at: the new alerts (inputs and published nowcasts) and the "
              f"checking list, against a budget of about {BUDGET} a week. Alerts already seen stay open with nothing to do.")
historique = [(j, *charge(j)) for j in jours[-8:]]
style.tableau([("Week", ""), ("New input alerts", "ac-nombre"), ("New nowcast alerts", "ac-nombre"),
               ("Checking list", "ac-nombre"), ("Items to look at", "ac-nombre")],
              [[d.fmt_date(j), str(a), str(b), str(c),
                style.etiquette(f"{a + b + c} / {BUDGET}", "ok" if a + b + c <= BUDGET else "eleve")]
               for j, a, b, c in historique[::-1]], compact=True)

# ---------- alertes ----------
style.section("This week's alerts", "One line per series: new alerts first, then those still open from earlier weeks.")
if len(al):
    par_ordre = {v[0]: v for v in SUIVI.values()}
    lignes = [[style.etiquette(par_ordre.get(int(r.ordre), (4, "Other", "neutre"))[1], par_ordre.get(int(r.ordre), (4, "", "neutre"))[2])
               + f"<br><span class='ac-petit'>since {escape(str(r.since))}</span>",
               style.etiquette(NIVEAU[int(r.severity)], TON[int(r.severity)]),
               f"{escape(r['name'])}<br><span class='ac-petit'>{escape(r.series)}</span>",
               escape(", ".join(MODELES.get(m, m) for m in str(r.models).split("+") if m)),
               escape(r.checks), escape(r.detail)] for _, r in par_serie.iterrows()]
    style.tableau([("Status", "ac-serre"), ("Priority", "ac-serre"), ("Series", "ac-large"), ("Models", ""), ("Checks", ""),
                   ("Detail", "ac-large")], lignes, compact=True)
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
        style.tableau([("Status", "ac-serre"), ("Priority", "ac-serre"), ("Nowcast", ""), ("Period", ""), ("Check", ""),
                       ("Detail", "ac-large")],
                      [[statut(r.status), style.etiquette(NIVEAU[int(r.severity)], TON[int(r.severity)]), escape(r.nowcast),
                        escape(str(r.period)), escape(r.check), escape(r.detail)] for _, r in so.iterrows()], compact=True)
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
