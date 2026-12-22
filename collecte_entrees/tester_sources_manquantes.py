"""Teste des sources publiques pour les séries que la collecte ne récupère pas (10.11.2026).

- 4 indices de commerce de détail EN VALEUR (l'ancienne base MEI de l'OCDE est fermée) :
    France, Italie, Espagne -> Eurostat sts_trtu_m (chiffre d'affaires net, corrigé CVS-CJO, base 2021)
    États-Unis              -> FRED RSXFS (Census, ventes du commerce de détail hors restauration, CVS)
    Canada                  -> Statistique Canada, table 20-10-0008-01 (ventes du commerce de détail, CVS)
- Arrivées de touristes, Thaïlande -> fichier Excel du ministère du Tourisme (MOTS), gratuit
- Exportations mondiales, OMC -> API officielle (seulement si la clé est fournie : WTO_KEY=... python3 ...)

Ce sont des CANDIDATS : proches des séries de la CNUCED, pas forcément identiques (base, champ, correction).
Le script ne modifie pas la collecte. Il garde les fichiers téléchargés dans archive/tests_acces/<date>/.
Usage :  python3 tester_sources_manquantes.py
"""
import datetime as dt, io, os, re, sys, zipfile
import pandas as pd
import requests

ICI = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ICI, "archive", "tests_acces", dt.date.today().isoformat())
os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (research archive of public statistics)", "Cache-Control": "no-cache"}
res = []


def get(url, tries=3, **kw):
    last = None
    for _ in range(tries):
        try:
            r = requests.get(url, headers={**H, **kw.pop("headers", {})}, timeout=(20, 240), **kw)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            last = e
    raise last


def note(nom, df, source, fichier):
    df = df.dropna().sort_values("period")
    res.append((nom, source, df.period.iloc[-1] if len(df) else "vide", len(df),
                " ; ".join(f"{p}: {v:g}" for p, v in df.tail(3).values), fichier))
    df.to_csv(os.path.join(OUT, fichier.replace(".raw", ".csv")), sep=";", index=False)


def echec(nom, source, e):
    res.append((nom, source, "ÉCHEC", 0, f"{type(e).__name__}: {str(e)[:90]}", ""))


# 1. Eurostat : France, Italie, Espagne
for geo, nom in [("FR", "France"), ("IT", "Italie"), ("ES", "Espagne")]:
    src = f"Eurostat sts_trtu_m NETTUR G47 SCA I21 {geo}"
    try:
        r = get(f"https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/sts_trtu_m/M.NETTUR.G47.SCA.I21.{geo}"
                "?startPeriod=2000-01&format=SDMX-CSV")
        open(os.path.join(OUT, f"detail_valeur_{geo}.raw"), "wb").write(r.content)
        d = pd.read_csv(io.StringIO(r.text))
        note(f"Détail en valeur, {nom}", pd.DataFrame({"period": d.TIME_PERIOD, "value": pd.to_numeric(d.OBS_VALUE, errors="coerce")}),
             src, f"detail_valeur_{geo}.raw")
    except Exception as e:
        echec(f"Détail en valeur, {nom}", src, e)

# 3. Canada : table complète 20-10-0008-01
src = "StatCan 20-10-0056-01 (Canada, commerce de détail, CVS) — remplace 20-10-0008, archivée fin 2022"
try:
    r = get("https://www150.statcan.gc.ca/n1/tbl/csv/20100056-eng.zip")
    open(os.path.join(OUT, "detail_valeur_CA.zip"), "wb").write(r.content)
    z = zipfile.ZipFile(io.BytesIO(r.content))
    name = next(n for n in z.namelist() if n.endswith(".csv") and "MetaData" not in n)
    d = pd.read_csv(z.open(name), low_memory=False)
    naics = next(c for c in d.columns if "NAICS" in c or "industry" in c.lower())
    adj = next(c for c in d.columns if "djust" in c)
    m = (d.GEO == "Canada") & d[adj].astype(str).str.contains("Seasonally adjusted") & d[naics].astype(str).str.startswith("Retail trade")
    autres = [c for c in d.columns if c not in ("REF_DATE", "GEO", "DGUID", naics, adj, "UOM", "UOM_ID", "SCALAR_FACTOR", "SCALAR_ID",
                                                  "VECTOR", "COORDINATE", "VALUE", "STATUS", "SYMBOL", "TERMINATED", "DECIMALS")]
    for c in autres:  # ex. une dimension « Sales » : on affiche les choix et on garde le total
        print(f"Canada, dimension « {c} » :", d.loc[m, c].unique()[:8])
        tot = d[c].astype(str).str.contains("Total", case=False)
        if (m & tot).any():
            m &= tot
    sub = d[m]
    print("Canada : NAICS retenu :", sub[naics].unique()[:3], "| ajustement :", sub[adj].unique()[:3], "| lignes :", len(sub))
    note("Détail en valeur, Canada", pd.DataFrame({"period": sub.REF_DATE.astype(str).str[:7], "value": pd.to_numeric(sub.VALUE, errors="coerce")}),
         src, "detail_valeur_CA.raw")
except Exception as e:
    echec("Détail en valeur, Canada", src, e)

# 4. Thaïlande : page du ministère, premier fichier Excel
src = "MOTS, catégorie 817 (2026P)"
try:
    page = get("https://www.mots.go.th/news/category/817").text
    links = re.findall(r'(?:https://www\.mots\.go\.th)?/?images/[^"\'\s>]+\.xlsx', page)
    if not links:
        raise RuntimeError("aucun lien .xlsx sur la page")
    url = links[0] if links[0].startswith("http") else "https://www.mots.go.th/" + links[0].lstrip("/")
    x = get(url).content
    open(os.path.join(OUT, "thailande_arrivees.xlsx"), "wb").write(x)
    sheets = pd.read_excel(io.BytesIO(x), sheet_name=None, header=None)
    print(f"\nThaïlande : {url}\nFeuilles : {list(sheets)}")
    for n, s in list(sheets.items())[:3]:
        print(f"--- feuille « {n} » ({s.shape[0]} lignes x {s.shape[1]} colonnes), 25 premières lignes :")
        print(s.head(25).to_string(max_colwidth=22))
    s = list(sheets.values())[0]
    hdr = next(i for i in range(15) if str(s.iat[i, 0]).strip().lower().startswith("nationality"))
    yrow = s.iloc[hdr - 1]
    tot = next(i for i in range(len(s)) if str(s.iat[i, 0]).strip().lower() == "grand total")
    mois = {m: k for k, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
    rows, year = [], None
    for j in range(1, s.shape[1]):
        y = str(yrow.iloc[j]).strip().lower()
        if y[:4].isdigit():
            year = int(y[:4])
        m = str(s.iat[hdr, j]).strip().lower()[:3]
        if str(s.iat[hdr, j]).strip().lower().startswith("nationality") or "%" in y:
            break  # à droite : le même tableau en variations en %
        if m in mois and year:
            rows.append((f"{year}-{mois[m]:02d}", pd.to_numeric(s.iat[tot, j], errors="coerce")))
    note("Arrivées de touristes, Thaïlande", pd.DataFrame(rows, columns=["period", "value"]), src, "thailande_arrivees.raw")
except Exception as e:
    echec("Arrivées de touristes, Thaïlande", src, e)

# 5. OMC : API officielle, seulement avec une clé
key = os.environ.get("WTO_KEY")
if not key and os.path.exists(os.path.join(ICI, ".cle_omc")):  # clé gardée en local, jamais dans le code
    key = open(os.path.join(ICI, ".cle_omc")).read().strip()
src = "API OMC ITS_MTV_QX, monde"
if key:
    try:
        r = get("https://api.wto.org/timeseries/v1/data?i=ITS_MTV_QX&r=000&p=000&pc=TO&ps=2023-2026&fmt=json&mode=codes&max=500",
                headers={"Ocp-Apim-Subscription-Key": key})
        open(os.path.join(OUT, "omc_exportations_monde.json"), "wb").write(r.content)
        rows = r.json().get("Dataset", [])
        d = pd.DataFrame({"period": [f"{x.get('Year')}-{x.get('PeriodCode')}" for x in rows], "value": [x.get("Value") for x in rows]})
        note("Exportations mondiales (OMC)", d, src, "omc_exportations_monde.raw")
    except Exception as e:
        echec("Exportations mondiales (OMC)", src, e)
else:
    res.append(("Exportations mondiales (OMC)", src, "pas de clé", 0, "créer la clé sur apiportal.wto.org puis relancer avec WTO_KEY=...", ""))

# 6. États-Unis (en dernier : le serveur de la FRED est parfois très lent) : FRED RSXFS
src = "FRED RSXFS (Census)"
try:
    r = get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=RSXFS", tries=1)
    open(os.path.join(OUT, "detail_valeur_US.raw"), "wb").write(r.content)
    d = pd.read_csv(io.StringIO(r.text))
    note("Détail en valeur, États-Unis", pd.DataFrame({"period": d.iloc[:, 0].str[:7], "value": pd.to_numeric(d.iloc[:, 1], errors="coerce")}),
         src, "detail_valeur_US.raw")
except Exception as e:
    echec("Détail en valeur, États-Unis", src, e)

print(f"\nTest du {dt.datetime.now():%d.%m.%Y %H:%M} — fichiers gardés dans {OUT}\n")
for nom, src, last, n, tail, f in res:
    print(f"{nom}\n   source : {src}\n   dernière période : {last} ({n} valeurs)   [{tail}]\n")
