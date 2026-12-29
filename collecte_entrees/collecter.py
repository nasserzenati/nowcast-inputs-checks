"""Archive chaque semaine les séries d'entrée publiques des nowcasts CNUCED.

Usage (depuis le dossier collecte_entrees) :
    python collecter.py                  # toutes les séries
    python collecter.py --only oecd fred # seulement certaines méthodes
    python collecter.py --cpb-url URL    # si le lien CPB n'est pas trouvé automatiquement
    python collecter.py --accepter ID    # accepte une série raccourcie, après vérification à la source

Pour chaque série du catalogue (catalogue_series.csv), le script :
1. télécharge la réponse brute de la source et la garde telle quelle (archive/AAAA-MM-JJ/brut/) ;
2. en tire une table simple période ; valeur (archive/AAAA-MM-JJ/series/<id>.csv) ;
3. compare avec la dernière collecte : nouvelles périodes, valeurs révisées, périodes disparues
   (archive/AAAA-MM-JJ/comparaison.csv) ;
4. note le résultat de chaque série dans archive/journal.csv.
Une collecte déjà faite le même jour n'est jamais écrasée.
Série raccourcie (22.12.2026) : si la série reçue s'arrête plus tôt que la version enregistrée, ou arrive vide, elle
n'est pas utilisée. La version précédente reste en vigueur, la réponse est gardée à part (archive/AAAA-MM-JJ/suspectes/)
et le journal porte le statut « suspecte ». La série est redemandée à chaque passage, et l'alerte de panne la signale.
Données publiques uniquement. Dépendances : pip install requests pandas openpyxl
"""
import argparse, csv, datetime as dt, hashlib, io, json, os, re, sys, time
import pandas as pd
import requests

ROOT = os.path.dirname(os.path.abspath(__file__))
ARCH = os.path.join(ROOT, "archive")
UA = {"User-Agent": "Mozilla/5.0 (research archive of public statistics)"}
# Correctif 10.11.2026 : l'API OCDE renvoyait parfois une réponse périmée pour une URL identique (cache).
# On demande toujours une réponse fraîche.
UA = {**UA, "Cache-Control": "no-cache", "Pragma": "no-cache"}
SDMX_CSV = {"Accept": "application/vnd.sdmx.data+csv; charset=utf-8", **UA}


def get(url, headers=UA, tries=3, pause=5):
    for i in range(tries):
        try:
            r = requests.get(url, headers=headers, timeout=90)
            if r.status_code == 429:  # trop de requêtes : on attend
                time.sleep(30 * (i + 1)); continue
            r.raise_for_status()
            return r
        except requests.RequestException:
            if i == tries - 1:
                raise
            time.sleep(pause * (i + 1))


# ---------- une fonction par source : renvoie [(série_id, octets bruts, extension, DataFrame période/valeur)] ----------

def fetch_oecd(rows):
    """Une requête par groupe de séries qui ne diffèrent que par le pays (limite OCDE ~60 requêtes/heure)."""
    groups = {}
    for r in rows:
        country, rest = r["code"].split(".", 1)
        groups.setdefault((r["dataflow"], rest), []).append((country, r))
    out = []
    for (flow, rest), items in groups.items():
        key = "+".join(c for c, _ in items) + "." + rest
        # Correctif 10.11.2026 : une URL identique chaque jour recevait une réponse périmée (cache côté OCDE),
        # même avec « no-cache ». On fait donc varier la date de début (en 1999) à chaque passage,
        # puis on ne garde que les périodes à partir de 2000-01, comme avant.
        now = dt.datetime.now()
        bust = dt.date(1999, 1, 1) + dt.timedelta(days=(now.timetuple().tm_yday * 7 + now.hour) % 360)
        url = f"https://sdmx.oecd.org/public/rest/data/{flow}/{key}?startPeriod={bust.isoformat()}"
        try:
            resp = get(url, headers=SDMX_CSV, tries=4, pause=30)  # l'API OCDE coupe parfois : on insiste plus longtemps
        except requests.RequestException:
            if not out:  # 1er groupe en échec après ~3 min : l'API est indisponible, inutile d'insister sur les autres
                raise
            continue
        df = pd.read_csv(io.StringIO(resp.text))
        df = df[df["TIME_PERIOD"].astype(str) >= "2000-01"]
        for country, r in items:
            d = df[df["REF_AREA"] == country][["TIME_PERIOD", "OBS_VALUE"]]
            out.append((r["id"], resp.content, "csv", d.rename(columns={"TIME_PERIOD": "period", "OBS_VALUE": "value"})))
        time.sleep(2)
    return out


class ErreurSource(Exception):
    """Erreur dont le message ne contient jamais de clé d'API (contrairement à celui de requests, qui recopie l'adresse)."""


def cle_fred():
    """Clé gratuite de l'API FRED : variable FRED_API_KEY, sinon fichier .cle_fred (jamais dans le code ni affichée)."""
    k = os.environ.get("FRED_API_KEY", "").strip()
    p = os.path.join(ROOT, ".cle_fred")
    if not k and os.path.exists(p):
        k = open(p, encoding="utf-8").read().strip()
    return k if len(k) == 32 else ""


def fetch_fred(r):
    """Correctif 21.12.2026 : depuis le 19.12, fred.stlouisfed.org/graph/fredgraph.csv répond 403 « Access Denied » aux
    scripts (pare-feu du site, quel que soit l'en-tête). On passe par l'API officielle de FRED (même série, même code,
    valeurs en vigueur du jour), avec la clé déjà utilisée pour ALFRED. Sans clé : ancienne adresse CSV."""
    k = cle_fred()
    if not k:
        return fetch_fred_csv(r)
    params = {"series_id": r["code"], "api_key": k, "file_type": "json", "observation_start": "1900-01-01"}
    msg = ""
    for essai in range(3):
        try:
            resp = requests.get("https://api.stlouisfed.org/fred/series/observations", params=params, timeout=90)
            if resp.status_code == 200:
                break
            msg = f"API FRED HTTP {resp.status_code}"
            try:
                msg += " : " + resp.json().get("error_message", "")[:120]
            except ValueError:
                pass
        except requests.RequestException as e:
            msg = f"API FRED {type(e).__name__}"  # pas str(e) : il contiendrait l'adresse, donc la clé
        time.sleep(5 * (essai + 1))
    else:
        raise ErreurSource(f"{msg} (série {r['code']})")
    obs = resp.json()["observations"]
    df = pd.DataFrame({"period": [o["date"][:7] for o in obs],
                       "value": pd.to_numeric([o["value"] for o in obs], errors="coerce")})  # FRED écrit "." pour une valeur manquante
    return [(r["id"], resp.content, "json", df)]


def fetch_fred_csv(r):
    resp = get(r["url"])
    df = pd.read_csv(io.StringIO(resp.text))
    df.columns = ["period", "value"]
    df["period"] = df["period"].astype(str).str[:7]  # 2026-08-01 -> 2026-08, comme les autres sources
    df["value"] = pd.to_numeric(df["value"], errors="coerce")  # FRED écrit "." pour une valeur manquante
    return [(r["id"], resp.content, "csv", df)]


def fetch_ibge(r):
    resp = get(r["url"])
    data = resp.json()
    head = data[0]
    pkey = next(k for k, v in head.items() if v.startswith("Mês (Código)"))
    rows = [(x[pkey], pd.to_numeric(x["V"], errors="coerce")) for x in data[1:]]
    df = pd.DataFrame(rows, columns=["period", "value"])
    df["period"] = df["period"].str[:4] + "-" + df["period"].str[4:6]
    return [(r["id"], resp.content, "json", df)]


def fetch_ons(r):
    resp = get(r["url"])
    rows = [line for line in csv.reader(io.StringIO(resp.text)) if len(line) == 2 and re.fullmatch(r"\d{4} [A-Z]{3}", line[0])]
    df = pd.DataFrame(rows, columns=["period", "value"])
    df["period"] = pd.to_datetime(df["period"], format="%Y %b").dt.strftime("%Y-%m")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    return [(r["id"], resp.content, "csv", df)]


def fetch_sdmx_csv(r):  # BCE et Eurostat
    urls = [r["url"]]
    if r["method"] == "ecb":
        # I10 = zone euro à 21 (composition fixe, avec la Bulgarie depuis le 01.01.2026, recalculée sur le passé) : c'est
        # pour ça que I9 (zone à 20) s'arrête en 12.2025. Puis U2 (composition variable). Plus de repli sur I9 depuis le
        # 22.12.2026 : une série arrêtée remplaçait la bonne en silence, mieux vaut un échec visible.
        urls = list(dict.fromkeys([r["url"].replace("M.Y.I9.", "M.Y.I10."), r["url"].replace("M.Y.I9.", "M.Y.U2.")]))
    for k, u in enumerate(urls):
        try:
            resp = get(u)
            break
        except requests.RequestException:
            if k == len(urls) - 1:
                raise
    df = pd.read_csv(io.StringIO(resp.text))
    return [(r["id"], resp.content, "csv", df[["TIME_PERIOD", "OBS_VALUE"]].rename(columns={"TIME_PERIOD": "period", "OBS_VALUE": "value"}))]


def fetch_singstat(r):
    """L'ancienne table de la CNUCED (M450091, « Merchandise Exports By Region/Market, Monthly ») répond 404 depuis 2026.
    Table qui la remplace : M451521 « Merchandise Exports By Region And Market, Monthly » (trouvée le 24.10.2026
    avec chercher_singstat.py). Ligne retenue : la 1re (total de tous les marchés)."""
    table = "M451521"
    resp = get(f"https://tablebuilder.singstat.gov.sg/api/table/tabledata/{table}?limit=5000", headers={**UA, "Accept": "application/json"})
    d = resp.json()["Data"]
    rows = d["row"]
    best = next((x for x in rows if x.get("seriesNo") == "1"), rows[0])
    df = pd.DataFrame([(c["key"], pd.to_numeric(c["value"], errors="coerce")) for c in best["columns"]], columns=["period", "value"])
    df["period"] = pd.to_datetime(df["period"], format="%Y %b").dt.strftime("%Y-%m")
    df["flag"] = f"{table}: {best.get('rowText', '')}"[:120]
    return [(r["id"], resp.content, "json", df)]


def fetch_dbnomics(r):  # OMC via DBnomics
    resp = get(r["url"])
    doc = resp.json()["series"]["docs"][0]
    return [(r["id"], resp.content, "json", pd.DataFrame({"period": doc["period"], "value": doc["value"]}))]


def fetch_wto(r):
    """OMC, API officielle (clé gratuite gardée dans .cle_omc, jamais dans le code). Sans clé : copie DBnomics, en retard."""
    kp = os.path.join(ROOT, ".cle_omc")
    if not os.path.exists(kp):
        return fetch_dbnomics({**r, "url": "https://api.db.nomics.world/v22/series/WTO/ITS_MTV_QX/000.TO.000.Q?observations=1"})
    resp = get(r["url"], headers={**UA, "Ocp-Apim-Subscription-Key": open(kp).read().strip()})
    rows = resp.json().get("Dataset", [])
    df = pd.DataFrame({"period": [f"{x.get('Year')}-{x.get('PeriodCode')}" for x in rows], "value": [x.get("Value") for x in rows]})
    return [(r["id"], resp.content, "json", df)]


def fetch_statcan(r):
    """Statistique Canada, table complète (zip). Ligne : Canada, Retail trade [44-45], désaisonnalisé, Total retail sales.
    Source alternative : l'indice en valeur de l'OCDE (MEI) n'existe plus."""
    import zipfile
    resp = get(r["url"])
    z = zipfile.ZipFile(io.BytesIO(resp.content))
    d = pd.read_csv(z.open(next(n for n in z.namelist() if n.endswith(".csv") and "MetaData" not in n)), low_memory=False)
    naics = next(c for c in d.columns if "NAICS" in c)
    adj = next(c for c in d.columns if "djust" in c)
    m = (d.GEO == "Canada") & d[adj].astype(str).str.contains("Seasonally adjusted") & d[naics].astype(str).str.startswith("Retail trade")
    if "Sales" in d.columns:
        m &= d["Sales"].astype(str).eq("Total retail sales")
    sub = d[m]
    df = pd.DataFrame({"period": sub.REF_DATE.astype(str).str[:7], "value": pd.to_numeric(sub.VALUE, errors="coerce")})
    return [(r["id"], resp.content, "zip", df)]


def fetch_mots(r):
    """Ministère du Tourisme de Thaïlande : 1er fichier Excel de la page (la catégorie change chaque année : 817 = 2026P).
    Ligne « Grand Total », bloc des effectifs (le bloc de droite contient des variations en %)."""
    page = get(r["url"]).text
    links = re.findall(r"(?:https://www\.mots\.go\.th)?/?images/[^\"'\s>]+\.xlsx", page)
    if not links:
        raise RuntimeError("aucun fichier .xlsx sur la page du ministère")
    url = links[0] if links[0].startswith("http") else "https://www.mots.go.th/" + links[0].lstrip("/")
    x = get(url).content
    s = pd.read_excel(io.BytesIO(x), sheet_name=0, header=None)
    hdr = next(i for i in range(15) if str(s.iat[i, 0]).strip().lower().startswith("nationality"))
    yrow, tot = s.iloc[hdr - 1], next(i for i in range(len(s)) if str(s.iat[i, 0]).strip().lower() == "grand total")
    mois = {m: k for k, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
    rows, year, prov = [], None, ""
    for j in range(1, s.shape[1]):
        y = str(yrow.iloc[j]).strip().lower()
        if y[:4].isdigit():
            year, prov = int(y[:4]), ("p" if "p" in y[4:] else "")  # « 2026p » = provisoire
        if str(s.iat[hdr, j]).strip().lower().startswith("nationality") or "%" in y:
            break
        mo = str(s.iat[hdr, j]).strip().lower()[:3]
        if mo in mois and year:
            rows.append((f"{year}-{mois[mo]:02d}", pd.to_numeric(s.iat[tot, j], errors="coerce"), prov))
    return [(r["id"], x, "xlsx", pd.DataFrame(rows, columns=["period", "value", "flag"]))]


def fetch_hk_port(r):
    resp = get(r["url"])
    df = pd.read_csv(io.BytesIO(resp.content))
    year, month = df.columns[0], df.columns[1]
    total = next(c for c in df.columns if str(c).strip().lower().startswith("total"))
    df = df[df[month].astype(str).str.strip().str.lower() != "all"].copy()
    df["period"] = pd.to_datetime(df[year].astype(str).str.strip() + " " + df[month].astype(str).str.strip(), format="mixed").dt.strftime("%Y-%m")
    return [(r["id"], resp.content, "csv", df[["period", total]].rename(columns={total: "value"}))]


def fetch_hk_airport(r):
    """Feuille 'Eng' : lignes annuelles puis lignes mensuelles (année en col. 0, mois en col. 1, marque en col. 2 :
    # = provisoire, § = révisé). Fret total en tonnes = colonne 'Total' du bloc 'Freight'."""
    resp = get(r["url"])
    raw = pd.read_excel(io.BytesIO(resp.content), sheet_name=0, header=None)
    txt = raw.astype(str)
    hdr = next(i for i in range(30) if txt.iat[i, 0].strip().lower() == "year")
    fcol = next(j for j in range(raw.shape[1]) if "freight" in txt.iat[hdr - 1, j].lower())
    tcol = next(j for j in range(fcol, raw.shape[1]) if txt.iat[hdr, j].strip().lower() == "total")
    months = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
    rows, year = [], None
    for i in range(hdr + 1, len(raw)):
        y, m = txt.iat[i, 0].strip(), txt.iat[i, 1].strip().lower()[:3]
        if re.fullmatch(r"\d{4}(\.0)?", y):
            year = int(float(y))
        if m in months and year:
            flag = txt.iat[i, 2].strip()
            rows.append((f"{year}-{months[m]:02d}", pd.to_numeric(raw.iat[i, tcol], errors="coerce"), "" if flag == "nan" else flag))
    return [(r["id"], resp.content, "xlsx", pd.DataFrame(rows, columns=["period", "value", "flag"]))]


def find_cpb_xlsx():
    pat = re.compile(r'href="([^"]*world-trade-monitor[^"]*\.xlsx)"', re.I)
    for page in ["https://www.cpb.nl/en/worldtrademonitor/latest", "https://www.cpb.nl/en/worldtrademonitor", "https://www.cpb.nl/wereldhandelsmonitor"]:
        try:
            html = get(page).text
        except requests.RequestException:
            continue
        links = pat.findall(html)
        if not links:  # sinon, ouvrir les pages de publication liées
            for rel in re.findall(r'href="(/[^"]*(?:world-trade-monitor|wereldhandelsmonitor)-[a-z]+-\d{4}[^"]*)"', html, re.I)[:3]:
                links += pat.findall(get("https://www.cpb.nl" + rel).text)
        if links:
            u = links[0]
            return u if u.startswith("http") else "https://www.cpb.nl" + u
    raise RuntimeError("Lien du fichier CPB introuvable : relancer avec --cpb-url")


def fetch_cpb(rows, url):
    resp = get(url)
    out = []
    for name, sheet in pd.read_excel(io.BytesIO(resp.content), sheet_name=None, header=None).items():
        txt = sheet.astype(str)
        hdr = next((i for i in range(min(15, len(sheet))) if txt.iloc[i].str.fullmatch(r"\d{4}m\d{2}").sum() > 12), None)
        if hdr is None:
            continue
        for r in rows:
            hit = txt.apply(lambda c: c.str.strip() == r["code"]).any(axis=1)
            if hit.any():
                i = hit.idxmax()
                cols = [j for j, v in enumerate(txt.iloc[hdr]) if re.fullmatch(r"\d{4}m\d{2}", v)]
                df = pd.DataFrame({"period": [txt.iat[hdr, j].replace("m", "-") for j in cols],
                                   "value": pd.to_numeric(sheet.iloc[i, cols].values, errors="coerce")})
                out.append((r["id"], resp.content, "xlsx", df))
        if out:
            break
    return out


# ---------- archivage et comparaison ----------

def last_series(sid, today):
    """Dernière version enregistrée de la série avant aujourd'hui (une version n'est enregistrée que si elle a changé)."""
    dirs = sorted((d for d in os.listdir(ARCH) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) and d < today), reverse=True) if os.path.isdir(ARCH) else []
    for d in dirs:
        p = os.path.join(ARCH, d, "series", f"{sid}.csv")
        if os.path.exists(p):
            return p
    return None


def compare(sid, new, p):
    if not p:
        return []
    old = pd.read_csv(p, sep=";", dtype={"period": str, "flag": str})
    m = old.merge(new, on="period", how="outer", suffixes=("_old", "_new"), indicator=True)
    rows = []
    for _, x in m.iterrows():
        if x["_merge"] == "right_only":
            rows.append((sid, x["period"], "nouvelle", "", x["value_new"]))
        elif x["_merge"] == "left_only":
            rows.append((sid, x["period"], "disparue", x["value_old"], ""))
        elif pd.notna(x["value_old"]) and pd.notna(x["value_new"]) and abs(x["value_new"] - x["value_old"]) > 1e-9 * max(1, abs(x["value_old"])):
            rows.append((sid, x["period"], "révisée", x["value_old"], x["value_new"]))
        elif "flag_old" in m and str(x.get("flag_old", "")).replace("nan", "") != str(x.get("flag_new", "")).replace("nan", ""):
            rows.append((sid, x["period"], "marque changée", x["flag_old"], x["flag_new"]))  # ex. # provisoire -> § révisé
    return rows


def raccourcie(new, p):
    """Texte si la série reçue s'arrête avant la version enregistrée p (ou n'a plus aucune valeur), sinon ""."""
    if not p:
        return ""
    old = pd.read_csv(p, sep=";", dtype={"period": str, "flag": str}).dropna(subset=["value"])
    if not len(old):
        return ""
    avant = old["period"].max()
    if not len(new):
        return f"aucune valeur reçue, la version enregistrée va jusqu'à {avant} ; version précédente gardée"
    fin = new["period"].max()
    if fin >= avant:
        return ""
    return (f"s'arrête à {fin}, la version enregistrée va jusqu'à {avant} ({int((old['period'] > fin).sum())} période(s) "
            "en moins) ; version précédente gardée")


def wait_network(max_min=10):
    """Au réveil du Mac, le réseau peut mettre quelques minutes à revenir : on attend avant de collecter."""
    for i in range(max_min * 2):
        try:
            requests.head("https://api.stlouisfed.org", headers=UA, timeout=15)  # 22.12.2026: the FRED home page no longer answers this client name
            return True
        except requests.RequestException:
            time.sleep(30)
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="méthodes à collecter (oecd fred cpb ibge ons ecb eurostat singstat wto hk_port hk_airport)")
    ap.add_argument("--cpb-url")
    ap.add_argument("--completer", action="store_true", help="ajoute à la collecte du jour les séries qui y manquent (avec --only)")
    ap.add_argument("--refaire", action="store_true", help="avec --completer : refait aussi les séries --only déjà collectées ce jour (pour corriger une lecture)")
    ap.add_argument("--accepter", nargs="*", default=[], metavar="ID", help="séries raccourcies à accepter telles quelles (après vérification à la source)")
    a = ap.parse_args()

    cat = list(csv.DictReader(open(os.path.join(ROOT, "catalogue_series.csv"), encoding="utf-8"), delimiter=";"))
    if a.only:
        cat = [r for r in cat if r["method"] in a.only]
    start = dt.datetime.now()
    today = start.date().isoformat()
    day = os.path.join(ARCH, today)
    jpath = os.path.join(ARCH, "journal.csv")
    lignes = [l.split(";") for l in open(jpath, encoding="utf-8")] if os.path.exists(jpath) else []
    reussies = {l[1] for l in lignes if l[0] == today and len(l) > 3 and l[3] in ("ok", "inchangée", "modifiée")}
    deja = any(l[0] == today for l in lignes)
    if deja and not a.completer:  # 2e passage du jour : on ne refait que les séries en échec
        cat = [r for r in cat if r["method"] != "manuel" and r["id"] not in reussies]
        if not cat:
            sys.exit(f"{start:%Y-%m-%d %H:%M} — collecte du {today} déjà complète. Rien à refaire.")
    if not wait_network():
        sys.exit(f"{start:%Y-%m-%d %H:%M} — pas de réseau après 10 minutes, collecte reportée au prochain passage.")
    if a.completer and not a.refaire:  # ne retouche pas une série déjà collectée ce jour-là
        cat = [r for r in cat if not os.path.exists(os.path.join(day, "series", f"{r['id']}.csv"))]

    simple = {"fred": fetch_fred, "ibge": fetch_ibge, "ons": fetch_ons, "ecb": fetch_sdmx_csv, "eurostat": fetch_sdmx_csv,
              "singstat": fetch_singstat, "wto": fetch_wto, "statcan": fetch_statcan, "mots": fetch_mots, "hk_port": fetch_hk_port, "hk_airport": fetch_hk_airport}
    jobs = []
    oecd = [r for r in cat if r["method"] == "oecd"]
    if oecd:
        jobs.append(("oecd", oecd, lambda rows=oecd: fetch_oecd(rows)))
    cpb = [r for r in cat if r["method"] == "cpb"]
    if cpb:
        jobs.append(("cpb", cpb, lambda rows=cpb: fetch_cpb(rows, a.cpb_url or find_cpb_xlsx())))
    for r in cat:
        if r["method"] in simple:
            jobs.append((r["method"], [r], lambda r=r: simple[r["method"]](r)))

    log, diffs, done = [], [], set()
    for method, rows, job in jobs:
        try:
            results = job()
        except Exception as e:  # une source en panne ne bloque pas les autres
            for r in rows:
                log.append((today, r["id"], method, "échec", f"{type(e).__name__}: {str(e)[:150]}", "", "", ""))
            continue
        for sid, raw, ext, df in results:
            done.add(sid)
            df = df.dropna(subset=["value"]).astype({"period": str})
            df["value"] = pd.to_numeric(df["value"], errors="coerce")
            prevp = last_series(sid, today)
            motif = "" if sid in a.accepter else raccourcie(df, prevp)
            if motif:
                sus = os.path.join(day, "suspectes")
                os.makedirs(sus, exist_ok=True)
                with open(os.path.join(sus, f"{sid}.{ext}"), "wb") as f:
                    f.write(raw)
                df.to_csv(os.path.join(sus, f"{sid}__serie.csv"), sep=";", index=False)
                log.append((today, sid, method, "suspecte", motif, df["period"].max() if len(df) else "",
                            hashlib.sha256(raw).hexdigest()[:16], ""))
                continue
            d = compare(sid, df, prevp)
            if prevp and not d and not a.refaire:  # rien n'a changé : on ne recopie pas la série
                log.append((today, sid, method, "inchangée", "", df["period"].max() if len(df) else "", hashlib.sha256(raw).hexdigest()[:16], ""))
                continue
            os.makedirs(os.path.join(day, "brut"), exist_ok=True); os.makedirs(os.path.join(day, "series"), exist_ok=True)
            with open(os.path.join(day, "brut", f"{sid}.{ext}"), "wb") as f:
                f.write(raw)
            df.to_csv(os.path.join(day, "series", f"{sid}.csv"), sep=";", index=False)
            diffs += d
            n = {k: sum(1 for x in d if x[2] == k) for k in ("nouvelle", "révisée", "disparue", "marque changée")}
            log.append((today, sid, method, ("modifiée" if prevp else "ok") if len(df) else "vide", "", df["period"].max() if len(df) else "",
                        hashlib.sha256(raw).hexdigest()[:16], f"{n['nouvelle']} nouv. / {n['révisée']} rév. / {n['disparue']} disp. / {n['marque changée']} marques"))
        for r in rows:
            if r["id"] not in done:
                log.append((today, r["id"], method, "échec", "aucune donnée reçue (source indisponible ou code absent)", "", "", ""))
    for r in cat:
        if r["method"] == "manuel" and not deja:
            log.append((today, r["id"], "manuel", "à faire à la main", r["notes"][:150], "", "", ""))

    cpath = os.path.join(day, "comparaison.csv")
    if diffs:
        pd.DataFrame(diffs, columns=["serie", "periode", "changement", "ancienne_valeur", "nouvelle_valeur"]).to_csv(
            cpath, sep=";", index=False, mode="a" if os.path.exists(cpath) else "w", header=not os.path.exists(cpath))
    os.makedirs(ARCH, exist_ok=True)
    new_file = not os.path.exists(jpath)
    with open(jpath, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        if new_file:
            w.writerow(["date", "serie", "methode", "statut", "detail", "derniere_periode", "sha256_16", "changements"])
        w.writerows(log)

    st = pd.Series([x[3] for x in log]).value_counts()
    print(f"Collecte du {today} (début {start:%H:%M}, fin {dt.datetime.now():%Y-%m-%d %H:%M})" + (" — reprise des séries en échec" if deja and not a.completer else "") + " — chaque série est comparée à sa dernière version enregistrée")
    print(st.to_string())
    for x in log:
        if x[3] == "modifiée":
            print(f"  {'modifiée':>18} : {x[1]} ({x[7]})")
    for x in log:
        if x[3] not in ("ok", "inchangée", "modifiée"):
            print(f"  {x[3]:>18} : {x[1]} {x[4]}")
    print(f"{len(diffs)} changement(s) détecté(s)" + (f" -> {cpath}" if diffs else ""))


if __name__ == "__main__":
    # Verrou : une seule collecte à la fois (ex. passage automatique + lancement à la main au même moment).
    os.makedirs(ARCH, exist_ok=True)
    lock = os.path.join(ARCH, ".collecte_en_cours")
    if os.path.exists(lock) and time.time() - os.path.getmtime(lock) < 3600:
        sys.exit(f"{dt.datetime.now():%Y-%m-%d %H:%M} — une collecte est déjà en cours, rien n'est lancé.")
    open(lock, "w").write(str(os.getpid()))
    try:
        main()
    finally:
        try:
            os.remove(lock)
        except OSError:
            pass
        # 21.12.2026 : alerte visible (notification macOS, ALERTE_COLLECTE.md) dès qu'une série est en panne.
        try:
            import alerte_pannes
            alerte_pannes.alerter()
        except Exception as e:  # l'alerte ne doit jamais casser la collecte
            print(f"!!! alerte_pannes a échoué : {type(e).__name__}: {e}")
