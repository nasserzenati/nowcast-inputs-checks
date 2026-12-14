"""Page « Pipeline health » : état des entrées du pipeline de production des nowcasts (03.12.2026).

04.12.2026 : les mêmes contrôles tournent aussi sur la collecte publique (sélecteur « Data checked ») et la production
est comparée chaque semaine à la collecte publique (section « Production compared with the public collection »).
Lit, sans les modifier : controle_production/rapports/alerts_<date>[_public].csv (contrôle hebdomadaire),
controle_production/rapports/sources_alerts_<date>.csv (comparaison des deux sources),
controle_production/data_dictionary_production.csv, sharepoint/audit/part_entrees_en_panne.csv et episodes_pannes.csv.
Les données brutes du SharePoint ne sont nécessaires que pour relancer le contrôle (bouton en bas de page).
"""
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import donnees as d
import style

PROD = d.RACINE / "controle_production"
AUDIT = d.RACINE / "sharepoint" / "audit"
DONNEES_PROD = d.RACINE / "sharepoint" / "nowcasts"
TON = {3: "critique", 2: "eleve", 1: "normal"}
NIVEAU = {3: "To check first", 2: "To check", 1: "For information"}
MODELES = [("x_world", "Merchandise, values"), ("x_vol_world2", "Merchandise, volumes"),
           ("x_servs_world", "Services"), ("gdp_world", "GDP")]
NOM_MODELE = {"merchandise values": "x_world", "merchandise volumes": "x_vol_world2", "services": "x_servs_world",
              "GDP": "gdp_world"}
COULEUR_MODELE = {"x_world": style.BLEU_ONU, "x_vol_world2": "#E07B39", "x_servs_world": "#5B8C5A", "gdp_world": "#8A8F98"}


@st.cache_data(show_spinner=False)
def lire_alertes(chemin, _mtime):
    return pd.read_csv(chemin, sep=";", dtype=str, keep_default_na=False)


@st.cache_data(show_spinner=False)
def lire_csv(chemin, _mtime, **kw):
    return pd.read_csv(chemin, sep=";", keep_default_na=False, **kw)


def mtime(p):
    return p.stat().st_mtime if p.exists() else 0


import re  # noqa: E402

SOURCES = {"Production pipeline": "", "Public collection": "_public"}  # suffix of the report files of each source
fichiers = sorted(f for f in (PROD / "rapports").glob("alerts_*.csv") if re.fullmatch(r"alerts_\d{4}-\d{2}-\d{2}(_public)?", f.stem))
dico_p = PROD / "data_dictionary_production.csv"
if not fichiers or not dico_p.exists():
    style.entete("Production pipeline", "Pipeline health", "No weekly check found")
    st.warning("No file controle_production/rapports/alerts_<date>.csv or data_dictionary_production.csv. "
               "Run controle_production/controle_hebdo.py first.")
    st.stop()

gauche, milieu, droite = st.columns([4, 2, 2], vertical_alignment="bottom")
source = milieu.selectbox("Data checked", list(SOURCES), help="The same checks and thresholds run on the production "
                          "pipeline and on the public collection (the same 65 series downloaded from the sources' websites).")
suffixe = SOURCES[source]
jours = [f.stem[7:17] for f in fichiers if f.stem[17:] == suffixe]
if not jours:
    st.warning(f"No weekly check of the {source.lower()} yet: run controle_production/controle_hebdo.py"
               + (" --source public" if suffixe else "") + ".")
    st.stop()
jour = droite.selectbox("Weekly database", jours[::-1], format_func=d.fmt_date)
f_al = PROD / "rapports" / f"alerts_{jour}{suffixe}.csv"
al = lire_alertes(str(f_al), mtime(f_al))
al["severity"] = pd.to_numeric(al.severity, errors="coerce").fillna(1).astype(int)
dico = lire_csv(str(dico_p), mtime(dico_p), dtype=str)
entrees = dico[dico.is_model_input == "yes"]
date_dico = dico.as_of.iloc[0] if "as_of" in dico and len(dico) else ""

with gauche:
    style.entete("Production pipeline", "Pipeline health",
                 f"{source}, weekly database of {d.fmt_date(jour)}  ·  {len(entrees)} input series used by the 4 models",
                 filet=False)
style.filet()

# ---------- indicateurs ----------
SUIVI = {"new": (0, "New", "critique"), "confirmed error": (1, "Confirmed error", "critique"),
         "ongoing": (2, "Still open", "eleve"), "known issue": (3, "Known issue", "neutre")}
if "status" not in al:  # report written without the follow-up (an earlier week replayed): every alert counts as this week's
    al["status"], al["first_seen"] = "new", jour
al["status"] = al.status.replace("", "new")
al["ordre"] = al.status.map(lambda x: SUIVI.get(x, (4,))[0])
par_serie = (al.groupby("series").agg(severity=("severity", "max"), name=("name", "first"), models=("models", "first"),
                                     ordre=("ordre", "min"), since=("first_seen", "min"),
                                     checks=("check", lambda x: ", ".join(dict.fromkeys(x))),
                                     detail=("detail", lambda x: "; ".join(dict.fromkeys(x))))
             .reset_index().sort_values(["ordre", "severity", "series"], ascending=[True, False, True])) if len(al) else al
en_retard = set(al.loc[al.check == "late data", "series"])
muettes = set(al.loc[al.check == "silent in the nowcasts", "series"])
a_jour = len(entrees) - len(en_retard & set(entrees.code))
style.indicateurs([
    {"nom": "Inputs up to date", "valeur": f"{a_jour} / {len(entrees)}", "ton": "ok" if not en_retard else "normal",
     "detail": "latest month within the usual publication lag"},
    {"nom": "Late inputs", "valeur": len(en_retard), "ton": "critique" if en_retard else "ok",
     "detail": "2+ months behind their usual lag"},
    {"nom": "Silent in the nowcasts", "valeur": len(muettes), "ton": "eleve" if muettes else "ok",
     "detail": "no news for 10 weeks or more"},
    {"nom": "New this week", "valeur": int((par_serie.ordre <= 1).sum()) if len(al) else 0,
     "ton": "critique" if len(al) and (par_serie.ordre <= 1).any() else "ok",
     "detail": f"series with a new alert or a confirmed error; {int((par_serie.ordre >= 2).sum()) if len(al) else 0} still open"},
])
if jour != date_dico and date_dico:
    style.petit(f"Status by model and by source below: data dictionary of {d.fmt_date(date_dico)}.")

# ---------- alertes de la semaine ----------
style.section("This week's alerts", "One line per series: new alerts first, then those still open from earlier weeks. "
              "Alerts are things to check, not confirmed errors.")
if len(al):
    par_ordre = {v[0]: v for v in SUIVI.values()}  # a series shows its most urgent status
    lignes = [[style.etiquette(par_ordre.get(int(r.ordre), (4, "Other", "neutre"))[1], par_ordre.get(int(r.ordre), (4, "", "neutre"))[2])
               + f"<br><span class='ac-petit'>since {escape(str(r.since))}</span>",
               style.etiquette(NIVEAU[int(r.severity)], TON[int(r.severity)]),
               f"{escape(r['name'])}<br><span class='ac-petit'>{escape(r.series)}</span>",
               escape(", ".join(dict(MODELES).get(m, m) for m in str(r.models).split("+") if m)),
               escape(r.checks), escape(r.detail)] for _, r in par_serie.iterrows()]
    style.tableau([("Status", "ac-serre"), ("Priority", "ac-serre"), ("Series", "ac-large"), ("Models", ""), ("Checks", ""),
                   ("Detail", "ac-large")], lignes, compact=True)
    style.petit("Status comes from the follow-up of alerts (controle_production/suivi_alertes.py); verdicts are recorded "
                "in controle_production/journal_revue.csv.")
else:
    style.note("<b>No alert this week.</b> All model inputs arrived on time and no unusual value was found.")

# ---------- liste de contrôle (IN-39) ----------
f_liste = PROD / "rapports" / f"checklist_{jour}{suffixe}.csv"
if f_liste.exists():
    liste = lire_alertes(str(f_liste), mtime(f_liste))
    if len(liste):
        style.section("Checking list", "The 5 items of the week most likely to move the nowcasts, whatever the thresholds: "
                      "size of the change (robust z, or typical changes for revisions) x weight of the series in the "
                      "nowcasts' weekly news. Things to look at, not alerts.")
        style.tableau([("Rank", "ac-serre"), ("Series", "ac-large"), ("Item", ""), ("Detail", "ac-large"),
                       ("Weight (%)", "ac-nombre"), ("Alert", "")],
                      [[escape(str(r["rank"])), escape(r.series), escape(r["item"]), escape(r.detail),
                        f"{float(r.weight):.1f}" if r.weight != "" else "", escape(str(r.alert))]
                       for _, r in liste.head(5).iterrows()], compact=True)

# ---------- comparaison des deux sources ----------
comp = sorted(f for f in (PROD / "rapports").glob("sources_alerts_*.csv") if f.stem[15:] <= jour)
style.section("Production compared with the public collection",
              "The same series month by month: a series dated one month off, values that differ from the source, "
              "newer data at the source that production has not picked up. A gap is a question for the source, "
              "not a confirmed error.")
if comp:
    co = lire_alertes(str(comp[-1]), mtime(comp[-1]))
    if len(co):
        co["severity"] = pd.to_numeric(co.severity, errors="coerce").fillna(1).astype(int)
        if "status" not in co:
            co["status"], co["first_seen"] = "new", comp[-1].stem[15:]
        co = co.sort_values(["severity", "series"], ascending=[False, True])
        style.tableau([("Priority", "ac-serre"), ("Series", "ac-large"), ("Check", ""), ("Since", "ac-serre"),
                       ("Detail", "ac-large")],
                      [[style.etiquette(NIVEAU[int(r.severity)], TON[int(r.severity)]),
                        f"{escape(r['name'])}<br><span class='ac-petit'>{escape(r.series)}</span>", escape(r.check),
                        escape(str(r.first_seen)), escape(r.detail)] for _, r in co.iterrows()], compact=True)
    else:
        style.note("<b>No gap between production and the public collection.</b>")
    style.petit(f"Week of {d.fmt_date(comp[-1].stem[15:])}. Rules: controle_production/comparer_sources.py; "
                "match of each series: collecte_entrees/correspondance_series_cnuced.csv.")
else:
    style.petit("No comparison yet: run controle_production/comparer_sources.py.")

# ---------- sorties ----------
sorties = {}
for f in sorted((PROD / "rapports").glob("outputs_alerts_*.csv")):
    jour_s, source_s = f.stem.replace("outputs_alerts_", "").split("_", 1)
    sorties.setdefault(source_s, {})[jour_s] = f
style.section("Nowcast outputs", "What comes out of the models: large weekly changes, a nowcast moved by a single input, "
              "large revisions, a nowcast missing from the published files.")
if sorties:
    lignes, sources_vues, vues = [], [], set()  # the same alert in both sources is shown once (production first)
    for source_s in ["production", "public"]:
        dates_s = [j for j in sorted(sorties.get(source_s, {})) if j <= jour]
        if not dates_s:
            continue
        f = sorties[source_s][dates_s[-1]]
        sources_vues.append(f"{'production output' if source_s == 'production' else 'published files'} of {d.fmt_date(dates_s[-1])}")
        so = lire_alertes(str(f), mtime(f))
        so["severity"] = pd.to_numeric(so.severity, errors="coerce").fillna(1).astype(int)
        for _, r in so.sort_values("severity", ascending=False).iterrows():
            if (r.nowcast, r.period, r.check) in vues:
                continue
            vues.add((r.nowcast, r.period, r.check))
            lignes.append((int(r.severity), [style.etiquette(NIVEAU[int(r.severity)], TON[int(r.severity)]),
                                             escape(r.nowcast), escape(r.period), escape(r.check), escape(r.detail),
                                             "Production" if source_s == "production" else "Published"]))
    lignes = [l for _, l in sorted(lignes, key=lambda x: -x[0])]
    if lignes:
        style.tableau([("Priority", "ac-serre"), ("Nowcast", ""), ("Period", ""), ("Check", ""), ("Detail", "ac-large"),
                       ("Source", "")], lignes, compact=True)
    else:
        style.note("<b>No alert on the nowcast outputs.</b>")
    style.petit("Checked: " + "; ".join(sources_vues) + ". Replay since 2020 and rules: controle_production/README.md.")
else:
    style.petit("No output check yet: run controle_production/controle_sorties.py.")

# ---------- par modèle ----------
style.section("By model", f"Model inputs and their status in the database of {d.fmt_date(date_dico)}.")
lignes = []
for code, nom in MODELES:
    ent = entrees[entrees.used_in_models.str.split(", ").apply(lambda m: any(NOM_MODELE.get(x) == code for x in m))]
    late = ent[ent.status == "late"]
    noms = ", ".join(sorted(late.code)) if len(late) else "none"
    part = len(late) / len(ent) if len(ent) else 0
    lignes.append([escape(nom), str(len(ent)), f"{len(late)}{style.barre(part)}", escape(noms)])
style.tableau([("Model", ""), ("Inputs", "ac-nombre"), ("Late now", "ac-nombre"), ("Late inputs", "ac-large")], lignes, compact=True)

# ---------- historique ----------
part_p = AUDIT / "part_entrees_en_panne.csv"
if part_p.exists():
    style.section("Inputs with stale data since 2020",
                  "Share of each model's inputs at least 2 months behind their usual lag, in every weekly database.")
    part = lire_csv(str(part_p), mtime(part_p))
    part = part.rename(columns={part.columns[0]: "base"})
    part["base"] = pd.to_datetime(part.base)
    fig = go.Figure()
    for code, nom in MODELES:
        if code in part:
            fig.add_trace(go.Scatter(x=part.base, y=pd.to_numeric(part[code]), name=nom, mode="lines",
                                     line=dict(color=COULEUR_MODELE[code], width=1.4 if code == "gdp_world" else 2,
                                               dash="dot" if code == "gdp_world" else "solid"),
                                     hovertemplate="%{y:.0f}%"))
    fig.update_yaxes(title_text="% of inputs late", rangemode="tozero")
    style.habiller_graphique(fig, 360)
    st.plotly_chart(fig, **style.LARGE, config=style.CONFIG_PLOTLY)
    ep_p = AUDIT / "episodes_pannes.csv"
    if ep_p.exists():
        ep = lire_csv(str(ep_p), mtime(ep_p))
        style.petit(f"{len(ep)} failure episodes on the model inputs since March 2020 "
                    f"({int((pd.to_numeric(ep.semaines) >= 4).sum())} of 4 weeks or more). Details: sharepoint/audit/episodes_pannes.csv.")

# ---------- sources ----------
style.section("By source", "Where the model inputs come from, how many are late, and how many have a documented backup source.")
src = (entrees.assign(late=entrees.status == "late",
                      backup=entrees.backup_status.str.match("validated|close"),
                      remplacement=entrees.public_collection_match.str.match("alternative|different|same content")
                      & (entrees.status == "late"))
       .groupby("source").agg(inputs=("code", "size"), late=("late", "sum"), remplacement=("remplacement", "sum"),
                              backup=("backup", "sum"))
       .sort_values("inputs", ascending=False))
style.tableau([("Source", ""), ("Inputs", "ac-nombre"), ("Late now", "ac-nombre"),
               ("Late, with a public replacement", "ac-nombre"), ("With a backup source", "ac-nombre")],
              [[escape(s), str(r.inputs), str(int(r.late)), str(int(r.remplacement)), str(int(r.backup))]
               for s, r in src.iterrows()], compact=True)
style.petit("Public replacement: a current public source for a series whose original is discontinued or paid "
            "(see controle_production/data_dictionary_production.csv, column public_collection_match).")
style.note("<b>CPB.</b> The CPB file name changes at each release and is typed by hand in the catalogue, so the six CPB "
           "inputs fall behind after each release. A fix for the R pipeline, with tests, is in "
           "<code>sharepoint/correctifs/cpb/</code>. <b>Backup sources</b> are documented only: they never replace the "
           "production inputs automatically.")

# ---------- modèle (à venir) ----------
style.section("Model", "Accuracy of the current nowcasts and, later, of the new model.")
style.note("To come (goal 2): accuracy of the published nowcasts against the actual values, and comparison with the new model. "
           "A first look at the current models is in <code>sharepoint/SYNTHESE_SHAREPOINT.md</code>, section 6.")

# ---------- relancer le contrôle ----------
style.section("Run the weekly checks", "Inputs (production and public collection), the comparison of the two, outputs "
              "(production and published files) and the data dictionary.")
if DONNEES_PROD.exists():
    if st.columns([2, 5])[0].button("Run the checks on the latest database", type="primary", **style.LARGE):
        with st.spinner("Checking the latest weekly database…"):
            code, sortie = d.lancer_script("controle_hebdo.py")
            for script, args in [("exporter_collecte_publique.py", ("--rebuild",)),
                                 ("controle_hebdo.py", ("--source", "public")), ("comparer_sources.py", ()),
                                 ("controle_sorties.py", ()), ("controle_sorties.py", ("--source", "public")),
                                 ("construire_dictionnaire_production.py", ())]:
                if code == 0:
                    code, sortie2 = d.lancer_script(script, *args)
                    sortie += "\n" + sortie2
        (st.success if code == 0 else st.error)("Done." if code == 0 else "The check failed.")
        st.code(sortie[-3000:] or "(no output)")
else:
    style.petit("The production data is not on this computer: download the SharePoint folder 'nowcasts' into sharepoint/nowcasts/ "
                "to run the check here.")
