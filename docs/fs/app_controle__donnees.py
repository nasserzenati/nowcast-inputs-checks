"""Toutes les lectures de fichiers de l'application (lecture seule).

Les chemins sont définis ici, une seule fois, à partir de la racine CNUCED_TM
(le dossier parent de app_controle/). L'application n'écrit rien en dehors de
app_controle/ ; seuls les trois scripts existants, lancés par lancer_script(),
écrivent leurs propres sorties.
"""
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

# ---------- chemins ----------
RACINE = Path(__file__).resolve().parent.parent
# Public page (14.12.2026): the app runs in the browser (stlite, Pyodide) from the public files on GitHub Pages. No
# script is run, nothing is rewritten, the pages of the working copy only are left out.
SITE = sys.platform == "emscripten" or (RACINE / "app_controle" / ".site").exists()
COLLECTE = RACINE / "collecte_entrees"
RAPPORTS = COLLECTE / "rapports"
NOWCASTS = RACINE / "nowcasts_unctad_archive"
TABLEAU = RACINE / "tableau_de_bord"

# Scripts que l'application a le droit de lancer (collecter.py n'en fait pas partie) :
# nom -> (dossier de travail, chemin du script depuis ce dossier).
SCRIPTS_AUTORISES = {
    "rapport_controle.py": (COLLECTE, "rapport_controle.py"),
    "construire_base_versions.py": (COLLECTE, "construire_base_versions.py"),
    "tableau_de_bord.py": (RACINE, "tableau_de_bord/tableau_de_bord.py"),
    "mettre_a_jour.py": (NOWCASTS, "outils/mettre_a_jour.py"),
    "actualiser_audit.py": (COLLECTE, "actualiser_audit.py"),
    "construire_dictionnaire.py": (COLLECTE, "construire_dictionnaire.py"),
    "controle_hebdo.py": (RACINE / "controle_production", "controle_hebdo.py"),
    "controle_sorties.py": (RACINE / "controle_production", "controle_sorties.py"),
    "construire_dictionnaire_production.py": (RACINE / "controle_production", "construire_dictionnaire_production.py"),
    "exporter_collecte_publique.py": (RACINE / "controle_production", "sources/exporter_collecte_publique.py"),
    "comparer_sources.py": (RACINE / "controle_production", "comparer_sources.py"),
}

# Gravité de chaque type d'alerte : même table que GRAVITE dans rapport_controle.py.
# « High priority » dans le rapport = niveau 2 ou plus.
GRAVITE = {
    "possible scale error": 3,
    "unusual change": 2,
    "silent in the nowcasts": 2,  # règle ajoutée le 16.11.2026 (rapport_controle.py)
    "sign of change reversed": 2,
    "large revision": 1,
    "expected but not collected": 1,
    "behind usual lag": 1,
    "repeated value": 1,
    "collection failed": 1,
}
NOM_GRAVITE = {3: "Critical", 2: "High", 1: "To check"}

# Couleurs des graphiques : bleu de l'ONU d'abord, puis des teintes vérifiées ensemble
# (écart suffisant entre elles, y compris pour les daltoniens, en mode clair et en mode sombre).
COULEURS = ["#009EDB", "#D95926", "#199E70", "#C98500", "#D55181", "#008300", "#9085E9", "#E66767"]
GRIS = "#8A8F98"  # séries qui n'alimentent plus aucun nowcast, et regroupement « Other »
GRIS_FONCE = "#5F6672"  # « Impact of revisions » (barres hachurées)
REVISIONS = "Impact of revisions"  # nom de la ligne des révisions dans les fichiers publiés

NOM_NOWCAST = {"merch_vol": "Merchandise trade, volume", "merch_val": "Merchandise trade, value",
               "serv": "Services trade", "gdp": "GDP"}
ORDRE_NOWCAST = ["merch_vol", "merch_val", "serv", "gdp"]
NOM_TYPE = {"initiale": "initial", "nouvelle": "new period", "révisée": "revised", "marque changée": "flag changed"}
# Statut d'une publication du calendrier : (libellé affiché, ton de l'étiquette).
STATUT_CALENDRIER = {
    "a_venir": ("Upcoming", "normal"),
    "date_passee": ("Date passed", "eleve"),
    "en_retard": ("Overdue", "eleve"),
    "collectee": ("Collected", "ok"),
    "avant_collecte": ("Already collected", "neutre"),
}
# Libellés français des fichiers de calendrier -> anglais (les valeurs inconnues restent telles quelles).
TRADUCTIONS_CALENDRIER = [
    ("5 séries", "5 series"), ("Commission européenne (enquêtes BCS)", "European Commission (BCS surveys)"),
    ("Douane (DGDDI)", "French customs (DGDDI)"), ("Corée du Sud", "South Korea"), (", le 1er du mois", ", 1st of the month"),
    ("Royaume-Uni", "United Kingdom"), ("(Inde)", "(India)"), ("rapport complet", "full report"),
    ("CPB direct", "CPB (direct)"), ("IBGE direct", "IBGE (direct)"),
    ("Borne haute : cache OCDE corrigé le 10.11", "upper bound (OECD cache, fixed on 10.11)"), ("OCDE", "OECD"),
    ("Date fiable (à un jour près)", "reliable to one day"),
    ("Déjà présente au 1er passage", "at the first run"),
    ("Pas encore dans la collecte", "not yet in the collection"), ("À venir", "upcoming"),
]
# Statuts du journal de collecte : (libellé affiché, ton de l'étiquette, couleur dans les graphiques).
STATUT_JOURNAL = {
    "échec": ("Failed", "critique", "#D03B3B"),
    "suspecte": ("Shortened, not used", "critique", "#D55181"),  # stops earlier than the version in force (22.12.2026)
    "à faire à la main": ("Manual", "eleve", "#C98500"),
    "modifiée": ("Changed", "normal", "#009EDB"),
    "ok": ("First version", "ok", "#199E70"),
    "inchangée": ("Unchanged", "neutre", "#8A8F98"),
}
STATUTS_REUSSIS = ("ok", "inchangée", "modifiée")

# Valeurs françaises du fichier d'audit -> anglais (les valeurs inconnues restent telles quelles).
TRADUCTIONS_AUDIT = [
    ("à jour", "up to date"), ("en avance de 1 période(s)", "1 period ahead"), ("en retard de 1 période(s)", "1 period behind"),
    ("en avance de", "ahead by"), ("en retard de", "behind by"), ("période(s)", "period(s)"),
    ("(délai de la série Eikon d'origine, pas forcément celui du MOTS)", "(lag of the original Eikon series, not necessarily that of MOTS)"),
    ("sans objet (le fichier contient des prévisions jusqu'en 2027-T4)", "not applicable (the file includes forecasts up to 2027-Q4)"),
    ("arrêtée en", "stopped in"), ("(série I9)", "(series I9)"),
    ("PIB retiré (nowcast PIB plus publié)", "GDP removed"), (" ; ", "; "),
    ("plus aucune coche", "no tick left"), ("ajoutée en Services", "added to Services"),
    ("cochée en Services au 10.11 mais absente des fichiers Services du 10.11",
     "ticked for Services on 10.11 but absent from the Services files of 10.11"),
]
TON_STATUT_AUDIT = {"active": "ok", "alternative": "eleve", "plus utilisée": "neutre"}
NOM_STATUT_AUDIT = {"active": "active", "alternative": "alternative source",
                    "plus utilisée": "no longer used"}


# ---------- mise en forme ----------
def fmt_date(iso):
    """« 2026-11-10 » -> « 10.11.2026 ». Renvoie le texte tel quel s'il n'est pas une date."""
    try:
        return pd.Timestamp(iso).strftime("%d.%m.%Y")
    except (ValueError, TypeError):
        return iso


def fmt_entier(n):
    """2381 -> « 2 381 » (espace insécable). None -> « n/a »."""
    if n is None or pd.isna(n):
        return "n/a"
    return f"{int(n):,}".replace(",", " ")


def periode_vers_date(p):
    """Premier jour de la période : « 2026-08 » -> 01.08.2026, « 2026-Q3 » -> 01.07.2026."""
    if "Q" in p:
        return pd.Timestamp(int(p[:4]), 3 * int(p[-1]) - 2, 1)
    return pd.Timestamp(p + "-01")


def fmt_signe(x, nd=2):
    """Nombre avec son signe : « +0.14 », « −0.11 ». Vide si la valeur manque."""
    if x is None or pd.isna(x):
        return ""
    return f"{x:+.{nd}f}".replace("-", "\u2212")


def nom_cible(cible):
    """« 2026Q3 » -> « Q3 2026 » ; « 2026 » reste « 2026 »."""
    return f"{cible[4:]} {cible[:4]}" if "Q" in cible else cible


def traduire_fiabilite(f):
    """Fiabilité de la date en anglais : mêmes remplacements que traduire() dans rapport_controle.py."""
    for a, b in [("borne haute : ", "upper bound: "), ("cache OCDE", "OECD cache"),
                 ("API OCDE injoignable 26-27.10", "OECD API unreachable 26-27.10"), ("changement de source", "source change"),
                 ("pas de collecte réussie la veille", "no successful run the day before"),
                 ("fiable (±1 jour)", "±1 day"), ("début de collecte (date réelle inconnue)", "start of collection")]:
        f = f.replace(a, b)
    return f


# ---------- rapports hebdomadaires ----------
def semaines_disponibles():
    """Dates (AAAA-MM-JJ) des rapports présents dans rapports/, la plus récente d'abord."""
    dates = [p.stem.replace("rapport_controle_", "") for p in RAPPORTS.glob("rapport_controle_*.md")]
    return sorted(dates, reverse=True)


@st.cache_data(show_spinner=False)
def lire_rapport(date):
    """Texte Markdown du rapport de la semaine qui se termine à `date`."""
    return (RAPPORTS / f"rapport_controle_{date}.md").read_text(encoding="utf-8")


def resume_rapport(texte):
    """Indicateurs de la section « Summary » du rapport. Une valeur absente vaut None."""
    def chercher(motif):
        m = re.search(motif, texte)
        return tuple(int(x) for x in m.groups()) if m else None

    titre = re.search(r"^# .*week of (.+)$", texte, flags=re.M)
    nouv = chercher(r"\*\*(\d+) new periods?\*\* in (\d+) series")
    rev = chercher(r"\*\*(\d+) revised values?\*\* in (\d+) series")
    al = chercher(r"\*\*(\d+) alerts?\*\* \((\d+) high priority\), on the (\d+) series")
    att = chercher(r"- (\d+) releases? expected but not yet collected")
    return {
        "semaine": titre.group(1).strip() if titre else None,
        "nouvelles_periodes": nouv[0] if nouv else None,
        "series_nouvelles": nouv[1] if nouv else None,
        "valeurs_revisees": rev[0] if rev else None,
        "series_revisees": rev[1] if rev else None,
        "alertes": al[0] if al else None,
        "alertes_prioritaires": al[1] if al else None,
        "series_controlees": al[2] if al else None,
        "publications_attendues": att[0] if att else None,
    }


def sections_rapport(texte):
    """Découpe le rapport en {titre de section: contenu Markdown}."""
    morceaux = re.split(r"^## (.+)$", texte, flags=re.M)
    return {morceaux[i].strip(): morceaux[i + 1].strip() for i in range(1, len(morceaux) - 1, 2)}


@st.cache_data(show_spinner=False)
def lire_alertes(date):
    """Alertes de la semaine, dans l'ordre du CSV, avec la gravité. None si le fichier manque."""
    chemin = RAPPORTS / f"alertes_{date}.csv"
    if not chemin.exists():
        return None
    al = pd.read_csv(chemin, sep=";", dtype={"period": str})
    # Certaines alertes n'ont pas de période (ex. « silent in the nowcasts », depuis le 16.11.2026) : texte vide, pas NaN
    for c in ("id", "series", "period", "check", "detail"):
        if c in al.columns:
            al[c] = al[c].fillna("").astype(str)
    al["gravite"] = al["check"].map(GRAVITE).fillna(1).astype(int)
    al["severity"] = al["gravite"].map(NOM_GRAVITE)
    return al


# ---------- séries ----------
@st.cache_data(show_spinner=False)
def lire_catalogue():
    """Les 65 séries du catalogue, indexées par id."""
    return pd.read_csv(COLLECTE / "catalogue_series.csv", sep=";", dtype=str, keep_default_na=False).set_index("id")


@st.cache_data(show_spinner=False)
def lire_audit():
    """Dernier fichier d'audit (indexé par id) et sa date. (None, None) s'il n'y en a pas."""
    fichiers = sorted(COLLECTE.glob("audit_series_*.csv"))
    if not fichiers:
        return None, None
    date = fichiers[-1].stem.replace("audit_series_", "")
    a = pd.read_csv(fichiers[-1], sep=";").set_index("id")
    a["statut"] = a["statut"].where(a["statut"].isin(NOM_STATUT_AUDIT), "active")  # three statuses shown
    return a, date


@st.cache_data(show_spinner=False)
def lire_base_versions():
    """Base de versions complète (une ligne = une valeur d'une série pour une période)."""
    base = pd.read_csv(COLLECTE / "base_versions.csv", sep=";", dtype=str, keep_default_na=False)
    base["valeur"] = pd.to_numeric(base["valeur"], errors="coerce")
    return base


@st.cache_data(show_spinner=False)
def versions_serie(sid):
    """Toutes les lignes de la base de versions pour une série, avec la date de la période."""
    base = lire_base_versions()
    s = base[base["id"] == sid].copy()
    s["date_periode"] = s["periode"].map(periode_vers_date)
    return s.sort_values(["date_periode", "debut_validite"]).reset_index(drop=True)


def etat_serie(s, jour):
    """Valeurs en vigueur à la date `jour` (incluse) : même règle que etat() dans rapport_controle.py."""
    e = s[(s["debut_validite"] <= jour) & ((s["fin_validite"] == "") | (s["fin_validite"] > jour))]
    return e.sort_values("date_periode")


def arrivees_et_revisions(s):
    """Lignes arrivées après le début de la collecte, avec la valeur qu'elles ont remplacée."""
    evenements = s[s["type"] != "initiale"]
    avant = (s[s["fin_validite"] != ""][["periode", "fin_validite", "valeur"]]
             .rename(columns={"fin_validite": "debut_validite", "valeur": "valeur_avant"}))
    t = evenements.merge(avant, on=["periode", "debut_validite"], how="left")
    t["ecart"] = t["valeur"] - t["valeur_avant"]
    return t.sort_values(["debut_validite", "date_periode"], ascending=[False, False]).reset_index(drop=True)


# ---------- page Data : changements d'une série, version par version ----------
def evenements_serie(s):
    """Tout ce qui est arrivé à une série après sa première version : une ligne par période et par version.

    Colonnes : debut_validite, periode, date_periode, nature (nouvelle / révisée / marque changée / disparue),
    valeur_avant, valeur, ecart, ecart_pct (révision en % de la valeur précédente), fiabilite_date.
    Une période « disparue » est une valeur qui cesse d'être en vigueur sans être remplacée.
    """
    t = arrivees_et_revisions(s).rename(columns={"type": "nature"})
    t["ecart_pct"] = (t["ecart"] / t["valeur_avant"].abs() * 100).where(t["valeur_avant"].abs() > 0)
    remplacees = set(zip(s["periode"], s["debut_validite"]))
    fins = s[s["fin_validite"] != ""]
    disparues = fins[[(p, f) not in remplacees for p, f in zip(fins["periode"], fins["fin_validite"])]]
    if not disparues.empty:
        ajout = pd.DataFrame({
            "debut_validite": disparues["fin_validite"].values, "periode": disparues["periode"].values,
            "date_periode": disparues["date_periode"].values, "nature": "disparue",
            "valeur_avant": disparues["valeur"].values, "marque": "", "provisoire": "", "fiabilite_date": "",
        })
        t = pd.concat([t, ajout], ignore_index=True)
    colonnes = ["debut_validite", "periode", "date_periode", "nature", "valeur_avant", "valeur", "ecart", "ecart_pct",
                "marque", "provisoire", "fiabilite_date"]
    return t.reindex(columns=colonnes).sort_values(["debut_validite", "date_periode"], ascending=[False, False]).reset_index(drop=True)


def changements_par_version(s):
    """Une ligne par version collectée de la série, la plus récente d'abord."""
    ev = evenements_serie(s)
    lignes = []
    for version in sorted(s["debut_validite"].unique(), reverse=True):
        e = ev[ev["debut_validite"] == version]
        revisees = e[e["nature"] == "révisée"]
        pct = revisees["ecart_pct"].dropna()
        fiabilites = [f for f in s.loc[s["debut_validite"] == version, "fiabilite_date"].unique() if f]
        lignes.append({
            "version": version,
            "initiales": int(((s["debut_validite"] == version) & (s["type"] == "initiale")).sum()),
            "nouvelles": int((e["nature"] == "nouvelle").sum()),
            "revisees": len(revisees),
            "marques": int((e["nature"] == "marque changée").sum()),
            "disparues": int((e["nature"] == "disparue").sum()),
            "plus_ancienne_revisee": revisees.sort_values("date_periode")["periode"].iloc[0] if len(revisees) else "",
            "plus_grande_revision_pct": pct.loc[pct.abs().idxmax()] if len(pct) else float("nan"),
            "fiabilite": " ; ".join(fiabilites),
        })
    return pd.DataFrame(lignes)


def comparer_versions(s, avant, apres):
    """Périodes qui diffèrent entre l'état de la base à deux dates de version."""
    a = etat_serie(s, avant)[["periode", "date_periode", "valeur", "marque"]]
    b = etat_serie(s, apres)[["periode", "date_periode", "valeur", "marque"]]
    m = a.merge(b, on=["periode", "date_periode"], how="outer", suffixes=("_avant", "_apres"), indicator=True)

    def nature(r):
        if r["_merge"] == "right_only":
            return "new"
        if r["_merge"] == "left_only":
            return "removed"
        memes_valeurs = (r["valeur_avant"] == r["valeur_apres"]) or (pd.isna(r["valeur_avant"]) and pd.isna(r["valeur_apres"]))
        if not memes_valeurs:
            return "revised"
        return "flag changed" if r["marque_avant"] != r["marque_apres"] else ""

    m["nature"] = m.apply(nature, axis=1) if len(m) else ""
    m = m[m["nature"] != ""].copy()
    m["ecart"] = m["valeur_apres"] - m["valeur_avant"]
    m["ecart_pct"] = (m["ecart"] / m["valeur_avant"].abs() * 100).where(m["valeur_avant"].abs() > 0)
    return m.sort_values("date_periode", ascending=False).reset_index(drop=True)


@st.cache_data(show_spinner=False)
def texte_base_serie(sid):
    """Les lignes de base_versions.csv d'une série, telles qu'elles sont écrites dans le fichier (avec l'en-tête)."""
    with open(COLLECTE / "base_versions.csv", encoding="utf-8", newline="") as f:
        entete = f.readline()
        return entete + "".join(ligne for ligne in f if ligne.startswith(sid + ";"))


def texte_etat_serie(sid, jour):
    """Les mêmes lignes, limitées aux valeurs en vigueur à la date `jour` (AAAA-MM-JJ)."""
    lignes = texte_base_serie(sid).splitlines(keepends=True)
    colonnes = lignes[0].rstrip("\r\n").split(";")
    i_debut, i_fin = colonnes.index("debut_validite"), colonnes.index("fin_validite")
    gardees = [x for x in lignes[1:]
               if (c := x.rstrip("\r\n").split(";"))[i_debut] <= jour and (c[i_fin] == "" or c[i_fin] > jour)]
    return lignes[0] + "".join(gardees)


@st.cache_data(show_spinner=False)
def vue_ensemble_series(aujourd_hui):
    """Une ligne par série : dernière période, dernière version, nombre de versions, nouveautés et révisions."""
    base = lire_base_versions()
    cat = lire_catalogue()
    limite = (pd.Timestamp(aujourd_hui) - pd.Timedelta(days=7)).strftime("%Y-%m-%d")
    en_vigueur = base[base["fin_validite"] == ""]
    recent = base[base["debut_validite"] > limite]
    t = pd.DataFrame({
        "derniere_periode": en_vigueur.assign(d=en_vigueur["periode"].map(periode_vers_date)).sort_values("d").groupby("id")["periode"].last(),
        "derniere_version": base.groupby("id")["debut_validite"].max(),
        "versions": base.groupby("id")["debut_validite"].nunique(),
        "nouvelles": base[base["type"] == "nouvelle"].groupby("id").size(),
        "revisees": base[base["type"] == "révisée"].groupby("id").size(),
        "nouvelles_7j": recent[recent["type"] == "nouvelle"].groupby("id").size(),
        "revisees_7j": recent[recent["type"] == "révisée"].groupby("id").size(),
    })
    for colonne in ("nouvelles", "revisees", "nouvelles_7j", "revisees_7j"):
        t[colonne] = t[colonne].fillna(0).astype(int)
    t["nom"] = cat["series"].reindex(t.index).fillna(pd.Series(t.index, index=t.index))
    t["inactive"] = (cat["nowcasts"].reindex(t.index) == "aucun").fillna(False)
    return t.reset_index().sort_values(["derniere_version", "nom"], ascending=[False, True]).reset_index(drop=True)


# ---------- page Data : fichiers publiés et liste officielle ----------
@st.cache_data(show_spinner=False)
def fichiers_publies():
    """Les fichiers de raw/ : une ligne par version, nowcast et cible, avec le chemin du fichier."""
    lignes = []
    np_path = NOWCASTS / "non_publies.csv"  # kept in the archive but not published by UNCTAD: not shown
    non_publies = set(pd.read_csv(np_path, sep=";", dtype=str).fichier_archive) if np_path.exists() else set()
    for chemin in sorted((NOWCASTS / "raw").glob("20??-??-??/*.csv")):
        if chemin.relative_to(NOWCASTS).as_posix() in non_publies:
            continue
        version = chemin.parent.name
        reste = chemin.stem[len(version) + 1:] if chemin.stem.startswith(version + "_") else chemin.stem
        nowcast, _, cible = reste.rpartition("_")
        if nowcast and cible:
            lignes.append({"version": version, "nowcast": nowcast, "cible": cible, "chemin": str(chemin)})
    return pd.DataFrame(lignes, columns=["version", "nowcast", "cible", "chemin"])


@st.cache_data(show_spinner=False)
def lire_fichier_publie(chemin):
    """Le fichier publié en entier : semaines en lignes (index), nowcast, actual et une colonne par série."""
    brut = pd.read_csv(chemin, sep=";", decimal=",", comment="#")
    brut.insert(0, "week", pd.to_datetime(brut["DateTime"].str[:10]))
    return brut.drop(columns="DateTime").set_index("week").sort_index()


def comparer_publications(ancien, nouveau):
    """Ce qui change entre deux publications du même nowcast et de la même cible."""
    communes = ancien.index.intersection(nouveau.index)
    colonnes = [c for c in ancien.columns if c in nouveau.columns]
    a, b = ancien.loc[communes, colonnes], nouveau.loc[communes, colonnes]
    differents = ~((a == b) | (a.isna() & b.isna()))
    derniere = communes.max() if len(communes) else None
    return {
        "semaines_ajoutees": list(nouveau.index.difference(ancien.index)),
        "semaines_retirees": list(ancien.index.difference(nouveau.index)),
        "series_apparues": [c for c in nouveau.columns if c not in ancien.columns],
        "series_disparues": [c for c in ancien.columns if c not in nouveau.columns],
        "semaines_communes": len(communes),
        "colonnes_communes": len(colonnes),
        "cellules_differentes": int(differents.values.sum()),
        "passe_inchange": not differents.values.any(),
        "derniere_semaine_commune": derniere,
        "nowcast_ancien": ancien.at[derniere, "Nowcast"] if derniere is not None else None,
        "nowcast_nouveau": nouveau.at[derniere, "Nowcast"] if derniere is not None else None,
    }


@st.cache_data(show_spinner=False)
def lire_controles():
    """derived/controles.csv, indexé par le chemin du fichier (« raw/<date>/<fichier>.csv »). None s'il manque."""
    chemin = NOWCASTS / "derived" / "controles.csv"
    if not chemin.exists():
        return None
    return pd.read_csv(chemin, dtype=str, keep_default_na=False).set_index("fichier")


@st.cache_data(show_spinner=False)
def listes_officielles():
    """Les fichiers metadata/<date>_input_series.csv : {date: tableau}, du plus ancien au plus récent."""
    listes = {}
    for chemin in sorted((NOWCASTS / "metadata").glob("20??-??-??_input_series.csv")):
        listes[chemin.name[:10]] = pd.read_csv(chemin, sep=";", dtype=str, keep_default_na=False)
    return listes


def comparer_listes(ancienne, nouvelle):
    """Séries et coches qui changent entre deux listes officielles."""
    cle = ["grouping", "series"]
    descriptives = cle + ["frequency", "source"]
    nowcasts_a = [c for c in ancienne.columns if c not in descriptives]
    nowcasts_b = [c for c in nouvelle.columns if c not in descriptives]
    m = ancienne.merge(nouvelle, on=cle, how="outer", suffixes=("_avant", "_apres"), indicator=True)
    coches = []
    for colonne in [c for c in nowcasts_a if c in nowcasts_b]:
        diff = m[(m["_merge"] == "both") & (m[colonne + "_avant"] != m[colonne + "_apres"])]
        for r in diff.itertuples():
            coches.append({"grouping": r.grouping, "series": r.series, "colonne": colonne,
                           "avant": getattr(r, colonne + "_avant"), "apres": getattr(r, colonne + "_apres")})
    return {
        "series_ajoutees": m.loc[m["_merge"] == "right_only", cle],
        "series_retirees": m.loc[m["_merge"] == "left_only", cle],
        "colonnes_ajoutees": [c for c in nowcasts_b if c not in nowcasts_a],
        "colonnes_retirees": [c for c in nowcasts_a if c not in nowcasts_b],
        "comptes": {c: ((ancienne[c] == "1").sum() if c in ancienne else None, (nouvelle[c] == "1").sum() if c in nouvelle else None)
                    for c in dict.fromkeys(nowcasts_a + nowcasts_b)},
        "coches": pd.DataFrame(coches, columns=["grouping", "series", "colonne", "avant", "apres"]),
    }


# ---------- nowcasts publiés ----------
@st.cache_data(show_spinner=False)
def lire_contributions():
    """contributions_long.csv : une ligne par version, nowcast, cible, semaine et série."""
    return pd.read_csv(NOWCASTS / "derived" / "contributions_long.csv", dtype={"target": str})


@st.cache_data(show_spinner=False)
def contributions_serie(cle):
    """Contributions d'une série (« Grouping - Series ») dans la dernière version de chaque cible."""
    c = lire_contributions()
    derniere = c.groupby(["nowcast", "target"])["vintage"].transform("max")
    c = c[(c["vintage"] == derniere) & (c["series"] == cle)].copy()
    c["week"] = pd.to_datetime(c["week"])
    return c.sort_values(["nowcast", "target", "week"]).reset_index(drop=True)


@st.cache_data(show_spinner=False)
def etat_des_donnees():
    """Quelques repères lus dans les fichiers, pour le pied de la barre latérale."""
    base = lire_base_versions()
    rapports = semaines_disponibles()
    try:
        derniere_publication = lire_contributions()["vintage"].max()
    except FileNotFoundError:
        derniere_publication = None
    return {
        "lignes": len(base),
        "series": base["id"].nunique(),
        "derniere_version": base["debut_validite"].max() if len(base) else None,
        "dernier_rapport": rapports[0] if rapports else None,
        "derniere_publication": derniere_publication,
    }


def traduire_audit(texte):
    for a, b in TRADUCTIONS_AUDIT:
        texte = texte.replace(a, b)
    return texte


# ---------- calendrier des publications ----------
def traduire_calendrier(texte):
    for a, b in TRADUCTIONS_CALENDRIER:
        texte = texte.replace(a, b)
    return texte


@st.cache_data(show_spinner=False)
def lire_calendrier(aujourd_hui):
    """calendrier_publications.csv, avec un statut par publication. Renvoie (tableau, date du fichier).

    Le statut vient des colonnes du fichier (note_collecte, date_source) ; rien n'est recalculé.
    `aujourd_hui` (AAAA-MM-JJ) sert seulement à repérer une date annoncée déjà passée.
    """
    chemin = TABLEAU / "calendrier_publications.csv"
    if not chemin.exists():
        return None, None
    c = pd.read_csv(chemin, dtype=str, keep_default_na=False)

    def statut(r):
        if r["note_collecte"] == "À venir":
            return "a_venir" if r["date_source"] >= aujourd_hui else "date_passee"
        if r["note_collecte"] == "Pas encore dans la collecte":
            return "en_retard"
        if r["note_collecte"].startswith("Déjà présente"):
            return "avant_collecte"
        return "collectee"

    c["statut"] = c.apply(statut, axis=1)
    c["borne_haute"] = c["note_collecte"].str.startswith("Borne haute")
    for colonne in ("date_source", "arrivee_collecte", "integration_cnuced"):
        c[colonne + "_d"] = pd.to_datetime(c[colonne].replace("", pd.NA))
    for colonne in ("delai_collecte_j", "delai_cnuced_j"):
        c[colonne] = pd.to_numeric(c[colonne], errors="coerce")
    for colonne in ("serie", "source_origine", "voie_collecte", "note_collecte"):
        c[colonne + "_en"] = c[colonne].map(traduire_calendrier)
    ids = dict(zip(lire_catalogue()["series"], lire_catalogue().index))
    c["id"] = c["serie"].map(ids)
    date_fichier = pd.Timestamp(chemin.stat().st_mtime, unit="s", tz="UTC").tz_convert("Europe/Zurich")
    return c, date_fichier


# ---------- journal de la collecte ----------
@st.cache_data(show_spinner=False)
def lire_journal():
    """archive/journal.csv : une ligne par série et par passage. Renvoie (journal, notes).

    Le journal donne la date mais pas l'heure. Le numéro de passage est donc déduit de l'ordre des lignes :
    un nouveau passage commence quand une série réapparaît le même jour (reprise des séries en échec,
    relance manuelle). Les lignes « _note » (remarques écrites dans le journal) sont renvoyées à part.
    """
    chemin = COLLECTE / "archive" / "journal.csv"
    if not chemin.exists():
        return None, None
    j = pd.read_csv(chemin, sep=";", dtype=str, keep_default_na=False)
    notes = j[j["serie"].str.startswith("_")].copy()
    j = j[~j["serie"].str.startswith("_")].copy()
    passages = []
    for _, groupe in j.groupby("date", sort=False):
        vues, numero = set(), 1
        for serie in groupe["serie"]:
            if serie in vues:
                numero, vues = numero + 1, set()
            vues.add(serie)
            passages.append(numero)
    j["passage"] = passages
    j["ordre"] = range(len(j))
    cat = lire_catalogue()
    j["nom"] = j["serie"].map(cat["series"]).fillna(j["serie"])
    return j, notes


def versions_nowcasts():
    """Dates de publication archivées, la plus récente d'abord."""
    return sorted(lire_contributions()["vintage"].unique(), reverse=True)


def cibles_version(version):
    """Couples (nowcast, cible) publiés dans une version, dans l'ordre d'affichage."""
    c = lire_contributions()
    couples = c.loc[c["vintage"] == version, ["nowcast", "target"]].drop_duplicates()
    rang = {n: i for i, n in enumerate(ORDRE_NOWCAST)}
    return sorted(map(tuple, couples.values), key=lambda nt: (rang.get(nt[0], 99), nt[1]))


def couleurs_cibles():
    """Couleur fixe par cible, dans l'ordre de première publication (stable quand l'archive grandit)."""
    c = lire_contributions()
    ordre = c.groupby("target")["vintage"].min().reset_index().sort_values(["vintage", "target"])["target"]
    return {cible: COULEURS[i % len(COULEURS)] for i, cible in enumerate(ordre)}


@st.cache_data(show_spinner=False)
def lire_nowcast_brut(version, nowcast, cible):
    """Fichier publié d'origine : une ligne par semaine (week, nowcast, actual). None si le fichier manque.

    Il contient toutes les semaines, y compris celles où le nowcast n'a pas bougé
    (ces semaines-là n'ont pas de ligne dans contributions_long.csv).
    """
    chemin = NOWCASTS / "raw" / version / f"{version}_{nowcast}_{cible}.csv"
    if not chemin.exists():
        return None
    brut = pd.read_csv(chemin, sep=";", decimal=",", comment="#")
    return pd.DataFrame({
        "week": pd.to_datetime(brut["DateTime"].str[:10]),
        "nowcast": brut["Nowcast"],
        "actual": brut["Actual "] if "Actual " in brut.columns else float("nan"),
    }).sort_values("week").reset_index(drop=True)


@st.cache_data(show_spinner=False)
def contributions_version(version, nowcast, cible):
    """Contributions d'une version, d'un nowcast et d'une cible (séries et « Impact of revisions »)."""
    c = lire_contributions()
    c = c[(c["vintage"] == version) & (c["nowcast"] == nowcast) & (c["target"] == cible)].copy()
    c["week"] = pd.to_datetime(c["week"])
    return c.reset_index(drop=True)


def id_par_cle():
    """« Grouping - Series » -> id du catalogue, pour faire le lien avec la page Series."""
    cat = lire_catalogue()
    return {f"{g} - {s}": i for i, g, s in zip(cat.index, cat["grouping"], cat["series"])}


# ---------- fraîcheur du cache ----------
_SIGNATURE = [None]


def verifier_fraicheur():
    """Vide le cache si un des fichiers lus a changé depuis la dernière lecture.

    Le cache de Streamlit est partagé par toutes les sessions et ne voit pas qu'un fichier a été
    réécrit en dehors de l'application (collecte, script lancé dans le Terminal, Claude Code).
    On compare donc les dates de modification des fichiers lus à chaque affichage.
    """
    fichiers = [COLLECTE / "base_versions.csv", COLLECTE / "catalogue_series.csv", COLLECTE / "archive" / "journal.csv",
                COLLECTE / "data_dictionary.csv",
                NOWCASTS / "derived" / "contributions_long.csv", NOWCASTS / "derived" / "controles.csv",
                TABLEAU / "calendrier_publications.csv"]
    fichiers += sorted(RAPPORTS.glob("*")) + sorted(COLLECTE.glob("audit_series_*.csv")) + sorted((NOWCASTS / "metadata").glob("*.csv"))
    signature = tuple((str(x), x.stat().st_mtime_ns) for x in fichiers if x.exists())
    if signature != _SIGNATURE[0]:  # aussi au premier appel : le module a pu être rechargé avec un cache ancien
        st.cache_data.clear()
        _SIGNATURE[0] = signature


# ---------- lancement des scripts existants ----------
def base_a_reconstruire():
    """Vrai si la collecte a écrit quelque chose de plus récent que base_versions.csv.

    On compare la date de modification de la base à celle du journal et à celle du dossier daté
    le plus récent de archive/. Une base absente est à construire.
    """
    base = COLLECTE / "base_versions.csv"
    archive = COLLECTE / "archive"
    if not base.exists():
        return archive.exists()
    reperes = [archive / "journal.csv"] + sorted(x for x in archive.glob("20??-??-??") if x.is_dir())[-1:]
    return any(x.exists() and x.stat().st_mtime > base.stat().st_mtime for x in reperes)


def lancer_script(nom, *arguments):
    """Lance un des trois scripts autorisés, dans son dossier de travail, puis vide le cache.

    Renvoie (code de retour, sortie du script).
    """
    if SITE:
        return 1, "Not available on the public page: the data are refreshed each week on the collection computer."
    if nom not in SCRIPTS_AUTORISES:
        raise ValueError(f"Script non autorisé : {nom}")
    dossier, chemin = SCRIPTS_AUTORISES[nom]
    try:
        r = subprocess.run([sys.executable, chemin, *arguments], cwd=dossier,
                           capture_output=True, text=True, timeout=600)
        code, sortie = r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        code, sortie = 1, "Stopped after 10 minutes without finishing."
    st.cache_data.clear()
    return code, sortie


# ---------- origine des séries (page Series et liste « All series ») ----------
# method du catalogue -> (nom du fournisseur où la série est collectée, site du fournisseur)
FOURNISSEURS = {
    "oecd": ("OECD (Data Explorer, SDMX API)", "https://data-explorer.oecd.org"),
    "cpb": ("CPB Netherlands Bureau for Economic Policy Analysis, World Trade Monitor", "https://www.cpb.nl/en/worldtrademonitor/latest"),
    "fred": ("FRED, Federal Reserve Bank of St. Louis", "https://fred.stlouisfed.org"),
    "eurostat": ("Eurostat", "https://ec.europa.eu/eurostat"),
    "ecb": ("European Central Bank, ECB Data Portal", "https://data.ecb.europa.eu"),
    "wto": ("World Trade Organization, WTO Stats", "https://stats.wto.org"),
    "singstat": ("Singapore Department of Statistics (SingStat Table Builder)", "https://tablebuilder.singstat.gov.sg"),
    "ibge": ("IBGE, Brazilian Institute of Geography and Statistics (SIDRA)", "https://sidra.ibge.gov.br"),
    "ons": ("Office for National Statistics, United Kingdom", "https://www.ons.gov.uk"),
    "statcan": ("Statistics Canada", "https://www150.statcan.gc.ca"),
    "hk_port": ("Hong Kong Marine Department, Port of Hong Kong statistics", "https://www.hkmpdb.gov.hk"),
    "hk_airport": ("Hong Kong Civil Aviation Department", "https://www.cad.gov.hk"),
    "mots": ("Ministry of Tourism and Sports, Thailand", "https://www.mots.go.th"),
}


@st.cache_data(show_spinner=False)
def lire_dictionnaire():
    """data_dictionary.csv (construit par construire_dictionnaire.py), indexé par id ; vide s'il manque."""
    chemin = COLLECTE / "data_dictionary.csv"
    if not chemin.exists():
        return pd.DataFrame()
    return pd.read_csv(chemin, sep=";", dtype=str, keep_default_na=False).set_index("id")


def fournisseur(sid):
    """Nom du fournisseur où la série est réellement collectée."""
    methode = lire_catalogue().at[sid, "method"]
    return FOURNISSEURS.get(methode, (methode, ""))[0]


def origine_serie(sid):
    """D'où vient la série : source nommée par la CNUCED, où on la collecte, jeu de données, code et liens.

    Tout est lu dans catalogue_series.csv et data_dictionary.csv ; seul le lien vers le fichier OECD
    est reconstruit, avec la même adresse que collecter.py (sans la date de début).
    """
    cat = lire_catalogue()
    r = cat.loc[sid]
    dico = lire_dictionnaire()
    dd = dico.loc[sid] if sid in dico.index else None
    methode = r["method"]
    nom, site = FOURNISSEURS.get(methode, (methode, ""))
    fichier = r["url"] if r["url"].startswith("http") else ""
    if methode == "oecd" and r["dataflow"] and r["code"]:
        fichier = f"https://sdmx.oecd.org/public/rest/data/{r['dataflow']}/{r['code']}"
    jeu = r["dataflow"]
    if not jeu and methode == "eurostat" and "/data/" in fichier:
        jeu = fichier.split("/data/")[1].split("/")[0]
    code_unctad = dd["unctad_code_2024"] if dd is not None else ""
    return {
        "source_cnuced": r["source"],
        "code_cnuced": code_unctad,
        "fournisseur": nom,
        "jeu": jeu,
        "code": r["code"],
        "correspondance": dd["match_with_unctad"] if dd is not None else "",
        "reserves": dd["caveats"] if dd is not None else "",
        "site": site,
        "fichier": fichier,
    }


# ---------- actualisation de tous les fichiers dérivés ----------
def _date_modif(chemin):
    return chemin.stat().st_mtime if chemin.exists() else 0.0


def derniere_version_nowcasts():
    """Dernière version des nowcasts archivés (AAAA-MM-JJ), d'après les dossiers raw/<date>/."""
    dossiers = sorted(x.name for x in (NOWCASTS / "raw").glob("20??-??-??") if x.is_dir())
    return dossiers[-1] if dossiers else None


def a_actualiser():
    """Liste des raisons d'actualiser (vide si tout est à jour). Rien n'est lancé ici."""
    raisons = []
    manifest = NOWCASTS / "manifest.csv"
    archives = set(pd.read_csv(manifest, dtype=str)["fichier_archive"]) if manifest.exists() else set()
    bruts = {str(x.relative_to(NOWCASTS)) for x in (NOWCASTS / "raw").glob("20??-??-??/*.csv")}
    if bruts - archives:
        raisons.append(f"{len(bruts - archives)} new nowcast file(s) not yet in the archive")
    if base_a_reconstruire():
        raisons.append("new data in the collection")
    contributions = NOWCASTS / "derived" / "contributions_long.csv"
    version = derniere_version_nowcasts()
    if version and not (RAPPORTS / f"rapport_controle_{version}.md").exists():
        raisons.append(f"no weekly report for {fmt_date(version)}")
    calendrier = TABLEAU / "calendrier_publications.csv"
    if _date_modif(calendrier) < max(_date_modif(COLLECTE / "archive" / "journal.csv"), _date_modif(contributions),
                                     _date_modif(TABLEAU / "calendrier_officiel.csv")):
        raisons.append("calendar older than the collection")
    audits = sorted(COLLECTE.glob("audit_series_20??-??-??.csv"))
    if version and (not audits or audits[-1].stem.replace("audit_series_", "") < version):
        raisons.append("series audit older than the latest nowcast release")
    if audits and _date_modif(COLLECTE / "data_dictionary.csv") < _date_modif(audits[-1]):
        raisons.append("data dictionary older than the series audit")
    return raisons


def tout_actualiser():
    """Relance dans l'ordre les scripts qui reconstruisent les fichiers dérivés.

    Archive des nowcasts, base de versions, rapport de la dernière semaine, calendrier, audit, dictionnaire.
    Renvoie une liste de (étape, code de retour, sortie). S'arrête à la première étape en échec.
    """
    etapes = [("Nowcast archive", "mettre_a_jour.py", []),
              ("Version base", "construire_base_versions.py", [])]
    resultats = []
    for nom, script, arguments in etapes:
        code, sortie = lancer_script(script, *arguments)
        resultats.append((nom, code, sortie))
        if code != 0:
            return resultats
    version = derniere_version_nowcasts()
    suite = []
    if version:
        suite.append(("Weekly report " + fmt_date(version), "rapport_controle.py", ["--date", version]))
    suite += [("Calendar", "tableau_de_bord.py", []), ("Series audit", "actualiser_audit.py", []),
              ("Data dictionary", "construire_dictionnaire.py", [])]
    for nom, script, arguments in suite:
        code, sortie = lancer_script(script, *arguments)
        resultats.append((nom, code, sortie))
        if code != 0:
            break
    return resultats
