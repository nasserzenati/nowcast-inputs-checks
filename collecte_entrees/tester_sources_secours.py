"""Teste des sources DE SECOURS pour les séries qui pèsent le plus dans les nowcasts (02.12.2026).

But : ne plus dépendre d'une seule source par série. L'OCDE porte 65 % du poids des nowcasts et a déjà cassé
5 séries (fermeture d'une partie de MEI). Pour chaque candidat, le script vérifie :
  1. que l'API publique répond (sans clé, sauf FRED : clé gratuite lue dans .cle_fred, jamais écrite ni affichée) ;
  2. la première et la dernière période disponibles, et le retard en mois par rapport à aujourd'hui ;
  3. la corrélation avec la série actuellement collectée (dernière version de base_versions.csv), sur les taux de
     croissance mensuels (ou les écarts, pour les enquêtes), depuis 2010.

Ce sont des CANDIDATS : un échec ou une corrélation faible est une information, pas une erreur du script.
Le script ne modifie ni la collecte ni le catalogue. Il garde les réponses brutes dans archive/tests_acces/<date>/secours/
et écrit le résultat dans archive/tests_acces/<date>/sources_secours.csv.
Usage :  /opt/anaconda3/bin/python3 tester_sources_secours.py              (tout)
         /opt/anaconda3/bin/python3 tester_sources_secours.py --retester  (seulement les pistes « à retester »)
"""
import datetime as dt, io, os, re, sys, time, zipfile
import pandas as pd
import requests

ICI = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ICI, "archive", "tests_acces", dt.date.today().isoformat(), "secours")
os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (research archive of public statistics)", "Cache-Control": "no-cache"}
ESTAT = "https://ec.europa.eu/eurostat/api/dissemination"


def get(url, nom, tries=2, lent=False):
    """Délais courts : un serveur qui ne répond pas fait échouer le candidat, sans bloquer tout le test."""
    last = None
    for _ in range(tries):
        try:
            r = requests.get(url, headers=H, timeout=(15, 180 if lent else 45))
            if r.status_code == 429:  # trop de requêtes (ONS) : on attend avant de réessayer
                time.sleep(20)
                r = requests.get(url, headers=H, timeout=(15, 180 if lent else 45))
            r.raise_for_status()
            with open(os.path.join(OUT, nom), "wb") as f:
                f.write(r.content)
            return r
        except requests.RequestException as e:
            last = e
    raise last


def serie(periodes, valeurs):
    s = pd.Series(pd.to_numeric(pd.Series(list(valeurs)), errors="coerce").values, index=pd.Index(list(periodes), dtype=str))
    s.index = s.index.str[:7]
    return s.dropna().sort_index()


# ---------- lecteurs par source ----------

def fred(code):
    """API officielle de FRED si la clé gratuite est dans .cle_fred (plus rapide), sinon la page CSV (lente l'après-midi).
    La clé n'est jamais écrite dans les fichiers gardés ni affichée."""
    kp = os.path.join(ICI, ".cle_fred")
    if os.path.exists(kp):
        try:
            r = requests.get("https://api.stlouisfed.org/fred/series/observations",
                             params={"series_id": code, "api_key": open(kp).read().strip(), "file_type": "json"},
                             headers=H, timeout=(15, 90))
            r.raise_for_status()
            obs = r.json()["observations"]
            return serie([o["date"] for o in obs], [o["value"] for o in obs])
        except (requests.RequestException, KeyError, ValueError) as e:
            print(f"    API FRED : {type(e).__name__}, essai par la page CSV")
    r = get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={code}", f"fred_{code}.csv", lent=True)
    d = pd.read_csv(io.StringIO(r.text))
    return serie(d.iloc[:, 0].astype(str), d.iloc[:, 1])


def dbnomics(chemin):
    r = get(f"https://api.db.nomics.world/v22/series/{chemin}?observations=1", "dbn_" + re.sub(r"\W", "_", chemin) + ".json")
    doc = r.json()["series"]["docs"][0]
    return serie(doc["period"], doc["value"])


def ons(uri):
    time.sleep(5)  # l'ONS limite le nombre de requêtes
    r = get(f"https://www.ons.gov.uk/generator?format=csv&uri={uri}", "ons_" + "_".join(uri.split("/")[-2:]) + ".csv")
    titre = next((l for l in r.text.splitlines() if l.startswith('"Title"')), "")
    print("    ONS :", titre[:110])
    rows = [l for l in r.text.splitlines() if re.match(r'^"?\d{4} [A-Z]{3}"?,', l)]
    per = [pd.to_datetime(l.split(",")[0].strip('"'), format="%Y %b").strftime("%Y-%m") for l in rows]
    return serie(per, [l.split(",")[1].strip('"') for l in rows])


def estat_sdmx(flux, cle):
    r = get(f"{ESTAT}/sdmx/2.1/data/{flux}/{cle}?startPeriod=2000-01&format=SDMX-CSV", f"estat_{flux}_{cle}.csv")
    d = pd.read_csv(io.StringIO(r.text))
    return serie(d.TIME_PERIOD.astype(str), d.OBS_VALUE)


def estat_choisir(flux, filtres, nom, mots):
    """Requête minuscule (dernière période) pour lister les codes disponibles, puis choix des codes dont le libellé
    contient les mots demandés ({dimension: [mots]}). Évite l'erreur 413 d'une requête trop large."""
    q = "&".join(f"{k}={v}" for k, v in filtres.items())
    j = get(f"{ESTAT}/statistics/1.0/data/{flux}?format=JSON&lang=EN&lastTimePeriod=1&{q}", nom).json()
    choix = {}
    if not j["dimension"].get("geo", {}).get("category", {}).get("label") and "geo" in filtres:
        raise ValueError(f"pas de données pour geo={filtres['geo']} dans {flux}")
    print("    dimensions :", ", ".join(f"{d} ({n})" for d, n in zip(j["id"], j["size"])))
    for dim, cles in mots.items():
        if dim not in j["dimension"]:
            print(f"    pas de dimension {dim}")
            continue
        lab = j["dimension"][dim]["category"]["label"]
        print(f"    {dim} disponibles :", "; ".join(f"{k} = {v}" for k, v in lab.items()))
        ok = [c for c in cles if c in lab] or [k for k, v in lab.items() if all(m in v.lower() for m in cles)]
        if not ok:
            raise ValueError(f"aucun code {dim} avec {cles}")
        choix[dim] = ok[0]
    return choix


def estat_json(flux, filtres, nom):
    """API JSON-stat d'Eurostat : renvoie {libellés des dimensions variables: série}."""
    q = "&".join(f"{k}={v}" for k, v in filtres.items())
    r = get(f"{ESTAT}/statistics/1.0/data/{flux}?format=JSON&lang=EN&sinceTimePeriod=2000-01&{q}", nom)
    j = r.json()
    ids, tailles = j["id"], j["size"]
    cats = {d: sorted(j["dimension"][d]["category"]["index"].items(), key=lambda x: x[1]) for d in ids}
    lib = {d: j["dimension"][d]["category"]["label"] for d in ids}
    out = {}
    for k, v in j["value"].items():
        k = int(k)
        pos = {}
        for d, n in zip(reversed(ids), reversed(tailles)):
            pos[d] = k % n
            k //= n
        cle = tuple((d, cats[d][pos[d]][0]) for d in ids if d != "time" and tailles[ids.index(d)] > 1)
        out.setdefault(cle, {})[cats["time"][pos["time"]][0]] = v
    return {c: serie(s.keys(), s.values()) for c, s in out.items()}, lib


def rwi_isl():
    """Indice RWI/ISL du débit des conteneurs (mensuel, CVS). Le nom du fichier Excel change à chaque publication :
    on le cherche sur la page de RWI. Renvoie {nom de colonne: série} pour chaque colonne numérique."""
    pages = ["https://www.rwi-essen.de/containerindex", "https://www.rwi-essen.de/en/containerindex",
             "https://www.rwi-essen.de/en/research-advice/departments/macroeconomics-and-public-finance/hightlight-topic/rwi-isl-container-throughput-index"]
    lien = None
    for page in pages:
        try:
            html = get(page, "rwi_page.html").text
        except requests.RequestException:
            continue
        liens = re.findall(r'href="([^"]*containerumschlag[^"]*\.xlsx)"', html, re.I)
        if liens:
            lien = liens[0] if liens[0].startswith("http") else "https://www.rwi-essen.de" + liens[0]
            break
    if not lien:
        raise ValueError("lien du fichier RWI/ISL introuvable")
    print("    fichier RWI/ISL :", lien)
    r = get(lien, "rwi_isl.xlsx")
    out = {}
    for nom, f in pd.read_excel(io.BytesIO(r.content), sheet_name=None, header=None).items():
        dates = pd.to_datetime(f.iloc[:, 0], errors="coerce", format="mixed")
        if dates.notna().sum() < 24:
            continue
        entete = next((i for i in range(min(10, len(f))) if f.iloc[i].astype(str).str.contains("seasonally").any()), 0)
        for j in range(1, f.shape[1]):
            v = pd.to_numeric(f.iloc[:, j], errors="coerce")
            if v[dates.notna()].notna().sum() >= 24 and "seasonally" in str(f.iat[entete, j]):  # séries CVS seulement
                out[f"colonne {j} | {str(f.iat[entete, j])[:60]}"] = serie(dates[dates.notna() & v.notna()].dt.strftime("%Y-%m"),
                                                                     v[dates.notna() & v.notna()])
    return out


IMF = "https://api.imf.org/external/sdmx/2.1"


def imf_imts(pays):
    """FMI, statistiques du commerce de biens par partenaire (IMTS, ex-DOTS, arrêtée en 2025-05 sur DBnomics).
    Découverte : on lit la structure du jeu de données pour connaître l'ordre des dimensions, puis on demande toutes
    les séries du pays (les autres dimensions vides = toutes) et on garde les exportations FOB en dollars vers le monde."""
    import xml.etree.ElementTree as ET
    r = get(f"{IMF}/dataflow/IMF.STA/IMTS/latest?references=datastructure", "imf_imts_structure.xml")
    root = ET.fromstring(r.content)
    dims = []
    for d in root.iter():  # dimensions déclarées (avec un id), dans l'ordre, sans doublon
        if d.tag.endswith("}Dimension") and d.get("id") and d.get("id") not in dims:
            dims.append(d.get("id"))
    print("    FMI IMTS, dimensions :", dims)
    cle = ".".join(pays if ("COUNTRY" in d and "COUNTERPART" not in d) else ("M" if "FREQ" in d else "") for d in dims)
    r = requests.get(f"{IMF}/data/IMF.STA,IMTS/{cle}?startPeriod=2000",
                     headers={**H, "Accept": "application/vnd.sdmx.data+csv;version=1.0.0"}, timeout=(15, 120))
    r.raise_for_status()
    with open(os.path.join(OUT, f"imf_imts_{pays}.csv"), "wb") as f:
        f.write(r.content)
    d = pd.read_csv(io.StringIO(r.text))
    autres = [c for c in d.columns if c not in ("TIME_PERIOD", "OBS_VALUE") and d[c].nunique() > 1]
    for c in autres[:4]:
        print(f"    {c} :", d[c].astype(str).unique()[:12].tolist())
    ind = next(c for c in d.columns if "INDICATOR" in c)
    cp = next(c for c in d.columns if "COUNTERPART" in c)
    m = d[ind].astype(str).str.contains("XG_FOB_USD|EXPORT", case=False) & d[cp].astype(str).str.fullmatch("G001|W00|W1|WLD|WORLD")
    sub = d[m]
    if sub.empty:
        raise ValueError("série exportations FOB USD vers le monde introuvable (voir les codes affichés)")
    k = sub.groupby([ind, cp]).size().idxmax()
    sub = sub[(sub[ind] == k[0]) & (sub[cp] == k[1])]
    print(f"    retenu : {ind}={k[0]}, {cp}={k[1]}")
    return serie(sub.TIME_PERIOD.astype(str).str.replace("-M", "-"), sub.OBS_VALUE)


def statcan_exports():
    """Table 12-10-0011-01 (commerce de marchandises, base balance des paiements, mensuel)."""
    r = get("https://www150.statcan.gc.ca/n1/tbl/csv/12100011-eng.zip", "statcan_12100011.zip", lent=True)
    z = zipfile.ZipFile(io.BytesIO(r.content))
    d = pd.read_csv(z.open(next(n for n in z.namelist() if n.endswith(".csv") and "MetaData" not in n)), low_memory=False)
    m = d.GEO.eq("Canada")
    for col in d.columns:
        u = d[col].astype(str)
        if col.lower().startswith("trade"):
            m &= u.str.fullmatch("Export", case=False) | u.str.fullmatch("Exports", case=False)
        if "basis" in col.lower():
            m &= u.str.contains("balance of payments", case=False)
        if "adjust" in col.lower():
            m &= u.str.fullmatch("Seasonally adjusted", case=False)
        if "partner" in col.lower():
            m &= u.str.contains("All countries", case=False)
    sub = d[m]
    if sub.empty or sub.REF_DATE.duplicated().any():
        print("    StatCan : filtre ambigu. Colonnes :", list(d.columns))
        for col in d.columns[1:8]:
            print("     ", col, d[col].astype(str).unique()[:8].tolist())
        raise ValueError("filtre StatCan à préciser")
    return serie(sub.REF_DATE.astype(str), sub.VALUE)


_FX = {}


def usd_par(devise):
    """Dollars pour une unité de devise, moyenne mensuelle (BCE, taux de référence). Les séries de l'OCDE sont en
    dollars : sans conversion, les variations du change brouillent la corrélation avec une série en monnaie nationale."""
    if "EUR" not in _FX:
        r = get("https://data-api.ecb.europa.eu/service/data/EXR/M.USD.EUR.SP00.A?format=csvdata", "bce_USD.csv")
        d = pd.read_csv(io.StringIO(r.text)); _FX["EUR"] = serie(d.TIME_PERIOD.astype(str), d.OBS_VALUE)
    if devise not in _FX:
        r = get(f"https://data-api.ecb.europa.eu/service/data/EXR/M.{devise}.EUR.SP00.A?format=csvdata", f"bce_{devise}.csv")
        d = pd.read_csv(io.StringIO(r.text)); _FX[devise] = _FX["EUR"] / serie(d.TIME_PERIOD.astype(str), d.OBS_VALUE)
    return _FX[devise]


# ---------- séries actuelles (dernière version collectée) ----------
base = pd.read_csv(os.path.join(ICI, "base_versions.csv"), sep=";", dtype=str, keep_default_na=False)
base = base[base.fin_validite == ""]
cat = pd.read_csv(os.path.join(ICI, "catalogue_series.csv"), sep=";", dtype=str, keep_default_na=False).set_index("id")


def actuelle(sid):
    b = base[base.id == sid]
    return serie(b.periode, b.valeur)


CHEMIN = os.path.join(os.path.dirname(OUT), "sources_secours.csv")


def comparer(sid, candidat, source, detail, enquete=False, devise=None, glissement=False):
    lig = {"serie": cat.at[sid, "series"] if sid in cat.index else sid, "id": sid, "source_secours": source, "detail": detail}
    try:
        s = candidat() if callable(candidat) else candidat
        if s.empty:
            raise ValueError("aucune donnée")
        der = pd.Period(s.index[-1], "M")
        lig.update(acces="ok", premiere=s.index[0], derniere=s.index[-1],
                   retard_mois=(pd.Period(dt.date.today(), "M") - der).n, n_obs=len(s))
        a = actuelle(sid)
        # mois calendaires complets : un trou dans une série ne décale pas les taux de croissance
        mois = lambda x: x.set_axis(pd.PeriodIndex(x.index, freq="M")).pipe(
            lambda y: y[~y.index.duplicated()].reindex(pd.period_range(y.index.min(), y.index.max(), freq="M")))
        s, a = mois(s), (mois(a) if len(a) else a)
        if devise:  # comparaison en dollars, comme la série de l'OCDE
            fx = usd_par(devise)
            s = (s * fx.set_axis(pd.PeriodIndex(fx.index, freq="M"))).dropna()
            lig["detail"] += f" ; converti de {devise} en USD pour la corrélation"
        if len(a):
            t = ((lambda x: x.diff()) if enquete else
                 (lambda x: x.pct_change(12, fill_method=None)) if glissement else (lambda x: x.pct_change(fill_method=None)))
            c = pd.concat([t(a).rename("a"), t(s).rename("c")], axis=1).dropna()
            c = c[c.index >= pd.Period("2010-01", "M")]
            lig.update(n_commun=len(c), correlation=round(c.a.corr(c.c), 3) if len(c) > 12 else None,
                       derniere_actuelle=a.index[-1])
            # 14.12.2026 (IN-26): both growth rates kept, month by month, for the weekly comparison with the backup
            # source (controle_production/comparer_secours.py); "c" also holds the backup's months the collection lacks
            dossier = os.path.join(os.path.dirname(OUT), "comparaisons")
            os.makedirs(dossier, exist_ok=True)
            tout = pd.concat([t(a).rename("a"), t(s).rename("c")], axis=1)
            tout = tout[tout.index >= pd.Period("2010-01", "M")].dropna(how="all")
            nom = re.sub(r"[^a-z0-9]+", "_", source.lower()).strip("_")
            tout.rename_axis("periode").to_csv(os.path.join(dossier, f"{sid}__{nom}.csv"), sep=";")
    except Exception as e:
        lig.update(acces="échec", erreur=f"{type(e).__name__}: {str(e)[:150]}")
    res.append(lig)
    pd.DataFrame(res).to_csv(CHEMIN, sep=";", index=False)  # écrit après chaque candidat : rien n'est perdu si on arrête
    print(f"  {lig['acces']:5s} {lig['serie'][:55]:55s} {source:28s} "
          f"{lig.get('derniere', ''):8s} corr={lig.get('correlation', '')}  {lig.get('erreur', '')}")
    return lig


res = []
RETESTER = "--retester" in sys.argv
if RETESTER:
    CHEMIN = os.path.join(os.path.dirname(OUT), "sources_secours_retest.csv")
print("1. Exportations de marchandises")
# FMI DOTS via DBnomics écarté le 02.12.2026 : arrêté en 2025-05 (base remplacée au FMI) et non CVS.
if not RETESTER:
  comparer("merchandise_exports_united_kingdom",
                    lambda: ons("/economy/nationalaccounts/balanceofpayments/timeseries/bokg/mret"),
                    "ONS", "série BOKG (exportations de biens, CVS), à confirmer", devise="GBP")
comparer("merchandise_exports_united_states", lambda: fred("BOPTEXP"), "FRED (Census)", "BOPTEXP, CVS")
# Inde et Corée : les plus gros poids sans secours (03.12.2026). FMI IMTS, non CVS : la corrélation est calculée
# sur les variations sur 12 mois, qui neutralisent la saisonnalité (voir comparer(..., glissement=True)).
for sid, pays in [("merchandise_exports_india", "IND"), ("merchandise_exports_south_korea", "KOR")]:
    comparer(sid, lambda pays=pays: imf_imts(pays), "FMI IMTS", f"{pays}, exportations FOB en USD vers le monde, non CVS",
             glissement=True)
# Royaume-Uni : BOKG (total des biens, base balance des paiements) ne corrèle qu'à 0,76 avec l'OCDE (02.12.2026).
# Hypothèse : les métaux précieux (or non monétaire), très volatils au R.-U. On teste les séries « hors métaux précieux ».
# 03.12.2026 : FUS7 n'existe pas dans MRET (404) et n'est que trimestrielle dans PNBP ; FSIJ inclut les services (0,868).
# La série des biens seuls hors métaux précieux, mensuelle, est FSIK (jeu MRET).
for cdid, jeu, lib in [("fsik", "mret", "biens hors métaux précieux, monde, BOP, CP, CVS")]:
    comparer("merchandise_exports_united_kingdom",
             lambda cdid=cdid, jeu=jeu: ons(f"/economy/nationalaccounts/balanceofpayments/timeseries/{cdid}/{jeu}"),
             "ONS", f"{cdid.upper()} ({jeu}) : {lib}", devise="GBP")
if not RETESTER:
  comparer("merchandise_exports_canada", statcan_exports, "Statistique Canada", "table 12-10-0011-01, CVS", devise="CAD")

print("2. Exportations des pays de l'UE (Eurostat, commerce par État membre, mensuel)")
# ext_st_eu27_2020sitc ne contient que l'UE comme déclarant (essai du 02.12.2026) : on prend ei_eteu27_2020_m.
for geo, sid in [("FR", "merchandise_exports_france"), ("DE", "merchandise_exports_germany"), ("NL", "merchandise_exports_netherlands")]:
    try:
        ch = estat_choisir("ei_eteu27_2020_m", {"geo": geo}, f"estat_ei_et_{geo}_codes.json",
                           {"stk_flow": ["EXP"], "partner": ["WORLD", "world"]})
        vus, lib = estat_json("ei_eteu27_2020_m", {"geo": geo, **ch}, f"estat_ei_et_{geo}.json")
        for cle, s_ in vus.items():
            txt = " ".join(f"{lib[d].get(v, '')}" for d, v in cle).lower()
            if dict(cle).get("unit") == "MIO-EUR-SA" and dict(cle).get("indic") == "ET-T":  # choix validé le 02.12.2026
                comparer(sid, s_, "Eurostat ei_eteu27_2020_m", ", ".join([f"{k}={v}" for k, v in ch.items()] +
                         [f"{d}={v}" for d, v in cle]), devise="EUR")
    except Exception as e:
        print(f"    Eurostat ei_eteu27_2020_m {geo} : échec", type(e).__name__, str(e)[:200])

print("2b. Indice RWI/ISL du débit des conteneurs (complément aux volumes CPB)")
try:
    for nom, s_ in rwi_isl().items():
        for sid in ["export_volumes_world", "export_volumes_emerging_asia"]:
            comparer(sid, s_, "RWI/ISL container index", nom)
except Exception as e:
    print("    RWI/ISL : échec", type(e).__name__, str(e)[:200])

if RETESTER:
    print(f"\nRésultat : {CHEMIN}")
    sys.exit(0)

print("3. Production et commerce de détail (Eurostat)")
comparer("retail_trade_index_volume_germany", lambda: estat_sdmx("sts_trtu_m", "M.VOL_SLS.G47.SCA.I21.DE"),
                    "Eurostat sts_trtu_m", "volume des ventes G47, CVS-CJO")
comparer("industrial_production_index_germany", lambda: estat_sdmx("sts_inpr_m", "M.PRD.C.SCA.I21.DE"),
                    "Eurostat sts_inpr_m", "production C (industrie manufacturière), CVS-CJO")
comparer("industrial_production_index_italy", lambda: estat_sdmx("sts_inpr_m", "M.PRD.C.SCA.I21.IT"),
                    "Eurostat sts_inpr_m", "production C, CVS-CJO")

print("4. Enquêtes de conjoncture de la Commission européenne (via Eurostat ei_bsin_m_r2)")
CIBLES = {  # mots-clés du libellé Eurostat -> séries OCDE qu'ils pourraient remplacer
    "export order": ["manufacturing_export_order_books_{p}"],
    "order-book": ["manufacturing_order_books_{p}"],
    "employment expectations": ["manufacturing_employment_future_tendency_{p}"],
    "industrial confidence": ["manufacturing_business_activity_confidence_indicator_{p}"],
}
PAYS = {"DE": "germany", "FR": "france", "IT": "italy", "NL": "netherlands", "PL": "poland"}
for geo, pays in PAYS.items():
    try:
        vus, lib = estat_json("ei_bsin_m_r2", {"geo": geo, "s_adj": "SA"}, f"estat_bsin_{geo}.json")
    except Exception as e:
        print(f"    {geo} : échec", type(e).__name__, str(e)[:150]); continue
    for cle, s in vus.items():
        txt = " ".join(f"{lib[d].get(v, '')}" for d, v in cle).lower()
        for mot, ids in CIBLES.items():
            if mot in txt and not (mot == "order-book" and "export" in txt):
                for gabarit in ids:
                    sid = gabarit.format(p=pays)
                    if sid in cat.index:
                        comparer(sid, s, "Commission européenne (Eurostat)", ", ".join(v for _, v in cle), enquete=True)

out = pd.DataFrame(res)
chemin = os.path.join(os.path.dirname(OUT), "sources_secours.csv")
out.to_csv(chemin, sep=";", index=False)
print(f"\nRésultat : {chemin}")
print("Lecture : accès ok + retard de 1 à 2 mois + corrélation >= 0,9 = bon secours ; 0,7-0,9 = proche mais différent ;"
      " échec = à corriger ou abandonner.")
