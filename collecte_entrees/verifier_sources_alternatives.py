"""Compare, pour quelques séries, la dernière période disponible à l'OCDE
(source de la collecte) et chez une source alternative publique.

But : vérifier si la CNUCED peut recevoir ces données plus tôt que l'API OCDE.
Usage :  python3 verifier_sources_alternatives.py
Ne modifie rien : affiche seulement un tableau.
"""
import csv, io, os, time
import requests

ICI = os.path.dirname(os.path.abspath(__file__))
H = {"User-Agent": "collecte-tm-hesso/1.0"}


def oecd(series_id):
    cat = {r["id"]: r for r in csv.DictReader(open(os.path.join(ICI, "catalogue_series.csv"), encoding="utf-8"), delimiter=";")}
    r = cat[series_id]
    url = f"https://sdmx.oecd.org/public/rest/data/{r['dataflow']}/{r['code']}?startPeriod=2025-01"
    t = requests.get(url, headers={**H, "Accept": "application/vnd.sdmx.data+csv"}, timeout=60)
    t.raise_for_status()
    rows = list(csv.DictReader(io.StringIO(t.text)))
    obs = sorted((x["TIME_PERIOD"], x["OBS_VALUE"]) for x in rows if x.get("OBS_VALUE"))
    return obs


def eurostat_retail_de():
    url = ("https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/sts_trtu_m/"
           "M.VOL_SLS.G47.SCA.I21.DE?startPeriod=2025-01&format=SDMX-CSV")
    t = requests.get(url, headers=H, timeout=60)
    t.raise_for_status()
    rows = list(csv.DictReader(io.StringIO(t.text)))
    return sorted((x["TIME_PERIOD"], x["OBS_VALUE"]) for x in rows if x.get("OBS_VALUE"))


def fred(series):
    t = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}", headers=H, timeout=60)
    t.raise_for_status()
    rows = list(csv.reader(io.StringIO(t.text)))[1:]
    return sorted((d[:7], v) for d, v in rows if v not in ("", "."))


TESTS = [
    ("Détail en volume, Allemagne", "retail_trade_index_volume_germany", ("Eurostat sts_trtu_m", eurostat_retail_de)),
    ("Exportations de biens, États-Unis", "merchandise_exports_united_states", ("FRED BOPGEXP (Census)", lambda: fred("BOPGEXP"))),
]


def resume(f):
    try:
        obs = f()
        if not obs:
            return "aucune donnée", ""
        return obs[-1][0], ", ".join(f"{p}: {v}" for p, v in obs[-3:])
    except Exception as e:
        return "ERREUR", f"{type(e).__name__}: {str(e)[:80]}"


print(f"Vérification du {time.strftime('%d.%m.%Y %H:%M')}\n")
for nom, sid, (alt_nom, alt_f) in TESTS:
    p1, d1 = resume(lambda: oecd(sid))
    time.sleep(2)
    p2, d2 = resume(alt_f)
    print(nom)
    print(f"  OCDE (collecte actuelle) : dernière période {p1}   [{d1}]")
    print(f"  {alt_nom:24s} : dernière période {p2}   [{d2}]")
    if p1 not in ("ERREUR", "aucune donnée") and p2 not in ("ERREUR", "aucune donnée"):
        print("  -> la source alternative est en avance" if p2 > p1 else "  -> même période ou OCDE en avance")
    print()
