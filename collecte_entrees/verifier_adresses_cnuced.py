"""Teste, depuis ce Mac, les adresses publiques que le code public de la CNUCED (dépôt nowcast_data_update,
juillet 2024) utilise pour les 14 séries sans contribution, et les adresses qui marchent aujourd'hui."""
import requests
H = {"User-Agent": "Mozilla/5.0"}
tests = [
    ("CPB (6 séries) - adresse du dépôt CNUCED", "https://www.cpb.nl/en/world-trade-monitor-august-2026/cpb-data-wtm.xlsx"),
    ("CPB - adresse actuelle", "https://www.cpb.nl/system/files/cpbmedia/CPB-world-trade-monitor-august-2026.xlsx"),
    ("Singapour - adresse du dépôt CNUCED (M450091)", "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M450091?seriesNoORrowNo=1"),
    ("Singapour - table actuelle (M451521)", "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M451521?limit=1"),
    ("Détail en valeur (5 séries) - ancienne API OCDE", "https://stats.oecd.org/restsdmx/sdmx.ashx/GetData/MEI/CAN+FRA+DEU+ITA+JPN+GBR+USA+ESP.SLRTTO02.IXOBSA.M/all?startTime=2026-01"),
    ("Services zone euro EZ19 - ancienne API BCE", "https://sdw-wsrest.ecb.europa.eu/service/data/BP6/M.Y.I8.W1.S1.S1.T.C.S._Z._Z._Z.EUR._T._X.N?format=csvdata&lastNObservations=3"),
    ("Services zone euro EZ19 - nouvelle API BCE, même série", "https://data-api.ecb.europa.eu/service/data/BP6/M.Y.I8.W1.S1.S1.T.C.S._Z._Z._Z.EUR._T._X.N?format=csvdata&lastNObservations=3"),
]
for nom, url in tests:
    try:
        r = requests.get(url, headers=H, timeout=60, allow_redirects=True)
        info = f"HTTP {r.status_code}, {len(r.content)} octets, type {r.headers.get('Content-Type', '?')[:40]}"
        if "csvdata" in url and r.ok:
            lignes = [l for l in r.text.splitlines() if l.strip()][-3:]
            info += " | dernières lignes : " + " / ".join(",".join(l.split(",")[-15:-12]) for l in lignes)
    except Exception as e:
        info = f"ERREUR {type(e).__name__}: {str(e)[:80]}"
    print(f"- {nom}\n    {info}")
