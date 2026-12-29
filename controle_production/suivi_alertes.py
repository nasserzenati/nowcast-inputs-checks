"""Follow-up of alerts from one week to the next, and the human review log (03.12.2026, revised after the code review).

Why: the checks compare each week with the previous one, so an error that is not corrected stops being flagged after
its first week. Each kind of
alert therefore has its own way of being closed (RESOLUTION):
  state     the check fires again every week while the problem is there (late data, damaged file...): open while it
            fires, resolved when it stops firing;
  halfway   a wrong value (unusual value, scale error): resolved when the flagged value has moved at least halfway back
            towards the value it was compared with (small routine revisions do not close it, and since 22.12.2026
            neither does a value that moves further away);
  differs   a repeated value: resolved when the value is no longer the repeated one;
  restored  values removed from the history, latest month gone back: resolved when the value is back;
  manual    rescaled history, rows lost, transformed data rescaled, group back to an older version: no reliable automatic
            test; open until a reviewer closes it or it expires;
  info      for information only (large revision, actual released): reported the week it happens, never carried over.
A week where the whole history of a series is rescaled, its open value alerts are never closed by themselves: the old
and the new levels cannot be compared any more, so they wait for the review log or for their expiry (22.12.2026).
A known issue (review log) stays known while nothing changes; if its severity gets higher than when it was judged, it
comes back as new and asks for a new verdict (22.12.2026).
Open value alerts expire after `semaines_max` weeks (status "expired", listed once). If a check could not run this
week, open alerts it did not confirm are kept open ("not verified this run") instead of being closed.
On the outputs, one-week events (large change, one series...) are not carried over unless a reviewer marks them as an
error; missing nowcasts and periods are checked against several earlier runs, so they keep firing while missing.

Key of an alert: check, target, month, part (part = file or step for whole-database alerts, input series on outputs);
without the month for "newer data at the source" and "older data in the public collection", whose month moves with
production while the gap stays. An alert closed after review that still fires stays in the state, marked closed, so
the verdict keeps applying (listed once as closed); it leaves the state when the check stops firing.

Review log journal_revue.csv (separator ;), written by a person, one row per decision:
  date;side;check;target;month;verdict;comment
  side = inputs, outputs or sources (followed by the source for another source than production, e.g. inputs public);
  target = series code (inputs, sources) or "Nowcast period" as in the report (outputs);
  date = YYYY-MM-DD; month = YYYY-MM of the flagged value, or empty for any month; verdict = error, real change, known
  issue or false alarm. A log saved by Excel (with a BOM) is read; a row with another format makes the log unreadable
  for that run, with a line in the report saying which row (verdicts are then not applied, the checks still run).
A verdict applies to the episode open on its date (alerts first seen on or before that date), not to later episodes.
error: open until resolved by the data. known issue: shown apart while present. real change, false alarm: closed.
State: etat/suivi_<side>/<run date>.csv, one file per run, written only when the checks run on the latest data (or with
--suivi). A run starts from the latest earlier state, so running the same week twice gives the same result.
"""
import csv
import os
import re

import pandas as pd

RESOLUTION = {
    "inputs": {"possible scale error": "halfway", "unusual new value": "halfway", "impossible value": "halfway", "repeated value": "differs",
               "unusual zero": "differs", "long repeat": "differs",
               "latest month went back": "restored", "values removed from the history": "restored",
               "target missing": "restored",
               "history rescaled": "manual", "rows lost": "manual", "transformed data rescaled": "manual",
               "seasonal adjustment not applied": "manual",
               "group back to an older version": "manual", "large revision": "info", "annual revision": "info",
               "sign of change reversed": "info", "values added to the history": "info",
               "very large revision": "halfway"},
    "sources": {},  # comparison with the public collection: every check fires again while the gap is there
    "outputs": {"large change": "event", "one series": "event", "revisions": "event", "news do not add up": "event",
                "actual released": "info"}}
COLS = ["side", "check", "target", "month", "part", "base", "value", "ref", "first_seen", "last_seen", "severity",
        "detail", "mode", "closed", "closed_severity", "reopened", "reopened_skip"]
# checks whose month moves while the gap stays (production's next month): the month is not part of the key, and a
# verdict applies whatever its month (07.12.2026, review: they closed and reopened as production advanced)
SANS_MOIS = {"newer data at the source", "older data in the public collection"}
FERMANTS = {"real change", "false alarm"}
# checks saying that most of a series' history changed level this week: its older value alerts cannot be compared
RECHELONNE = {"history rescaled", "annual revision"}


COLONNES_JOURNAL = ["date", "side", "check", "target", "month", "verdict", "comment"]
VERDICTS = {"error", "real change", "known issue", "false alarm"}


def lire_journal(chemin):
    """The review log is edited by hand: every row is checked; a malformed row makes the log unreadable for this run,
    with a clear message (a silent shift of columns would apply verdicts to the wrong alerts); the checks still run."""
    if not os.path.exists(chemin):
        return pd.DataFrame(columns=COLONNES_JOURNAL)
    with open(chemin, newline="", encoding="utf-8-sig") as f:  # utf-8-sig: a log saved by Excel starts with a BOM
        lignes = list(csv.reader(f, delimiter=";"))
    if not lignes or [c.strip() for c in lignes[0]] != COLONNES_JOURNAL:
        raise ValueError(f"review log {os.path.basename(chemin)}: first line must be {';'.join(COLONNES_JOURNAL)}")
    for n, l in enumerate(lignes[1:], start=2):
        if l and len(l) != len(COLONNES_JOURNAL):
            raise ValueError(f"review log line {n} has {len(l)} fields instead of {len(COLONNES_JOURNAL)} "
                             "(a ';' inside a comment must be inside double quotes)")
        if l and l[5].strip().lower() not in VERDICTS:
            raise ValueError(f"review log line {n}: verdict '{l[5]}' is not one of {', '.join(sorted(VERDICTS))}")
        if l and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", l[0].strip()):
            raise ValueError(f"review log line {n}: date '{l[0]}' must be written YYYY-MM-DD")
        if l and not re.fullmatch(r"(inputs|outputs|sources)( [a-z0-9_]+)?", l[1].strip()):
            raise ValueError(f"review log line {n}: side '{l[1]}' must be inputs, outputs or sources (lower case), "
                             "followed by the source for another source than production (e.g. inputs public)")
        if l and l[4].strip() and not re.fullmatch(r"\d{4}-\d{2}", l[4].strip()):
            raise ValueError(f"review log line {n}: month '{l[4]}' must be empty or written YYYY-MM")
    j = pd.DataFrame([l for l in lignes[1:] if l], columns=COLONNES_JOURNAL)
    for c in COLONNES_JOURNAL:
        j[c] = j[c].str.strip()
    j["verdict"] = j.verdict.str.lower()
    return j.sort_values("date", kind="stable")  # same-day rows keep the order they were written in


def _lignes(journal, side, check, target, mois, premier, ignorer=0):
    """Review-log rows for this alert's episode: same check and target, month empty or equal, dated on or after the day
    the episode was first seen (a verdict does not apply to a later episode). For an episode reopened by the follow-up,
    the `ignorer` rows of that day already in the log when it was reopened are the old verdict: left out (07.12.2026,
    third review: a verdict written the same day after reading the report must still count)."""
    m = journal[(journal.side == side) & (journal.check == check) & (journal.target == target)
                & ((journal.month == "") | (journal.month == mois) | (check in SANS_MOIS)) & (journal.date >= premier)]
    if ignorer:
        jour = m.index[m.date == premier][:ignorer]
        m = m.drop(jour)
    return m


def verdict(journal, side, check, target, mois, premier, ignorer=0):
    """Latest verdict for this alert's episode ("" if none)."""
    m = _lignes(journal, side, check, target, mois, premier, ignorer)
    return m.verdict.iloc[-1] if len(m) else ""


def date_verdict(journal, side, check, target, mois, premier, ignorer=0):
    """Date of the verdict returned by verdict() ("" if none)."""
    m = _lignes(journal, side, check, target, mois, premier, ignorer)
    return m.date.iloc[-1] if len(m) else ""


def _sauter(r):
    """Rows of the review log to leave out for this alert (see _lignes)."""
    if str(r.get("reopened", "")) == "" or str(r.get("reopened", "")) != str(r.get("first_seen", "")):
        return 0
    n = _nombre(r.get("reopened_skip", ""))
    return int(n) if n is not None else 0


def _nombre(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(x) else x


def resolue(mode, r, actuelle):
    """True if the data show the problem is gone, False if not, None if the data cannot tell."""
    a, v, ref = _nombre(actuelle), _nombre(r.value), _nombre(r.ref)
    if mode == "restored":
        return a is not None
    if a is None or v is None:
        return None  # series or month gone: cannot tell
    if mode == "differs":
        return abs(a - v) > 1e-9 * max(1.0, abs(v))
    if mode == "halfway" and ref is not None and abs(v - ref) > 0:
        # halfway back towards the reference, in that direction (22.12.2026: the distance alone was measured, and a
        # wrong value that got worse closed its own alert)
        return (a - v) * (ref - v) >= 0.5 * (v - ref) ** 2
    return None


def suivre(al, side, run, dossier, journal_p, valeur_actuelle=None, semaines_max=8, reporter_evenements=True,
           mettre_a_jour=True, cote_journal=None):
    """al: this run's alerts with columns check, target, severity, detail and, when known, month, part, value, ref, base.
    cote_journal: value of "side" in the review log for these alerts (default: side; other sources than production
    use "inputs <source>" so that a verdict on one source never closes the alert of another).
    Returns (view, closed): view = alerts to report with status and first_seen; closed = alerts closed this run."""
    cote_journal = cote_journal or side
    al = al.copy()
    for c in ["month", "part", "value", "ref", "base"]:
        al[c] = al[c].fillna("").astype(str) if c in al else ""
    rep = os.path.join(dossier, f"suivi_{side}")
    os.makedirs(rep, exist_ok=True)
    # one state file per run: a run starts from the latest earlier run, so running a week again changes nothing else
    avant = sorted(f[:-4] for f in os.listdir(rep) if f.endswith(".csv") and f[:-4] < run)
    run_prec = avant[-1] if avant else ""
    etat = (pd.read_csv(os.path.join(rep, avant[-1] + ".csv"), sep=";", dtype=str, keep_default_na=False) if avant
            else pd.DataFrame(columns=COLS))
    for c in COLS:
        if c not in etat:
            etat[c] = ""
    probleme_journal = None
    try:
        journal = lire_journal(journal_p)
    except (ValueError, OSError) as e:  # the follow-up goes on without the verdicts, and says why (also a folder or a
        # file that cannot be opened)
        journal, probleme_journal = pd.DataFrame(columns=COLONNES_JOURNAL), str(e)
    modes = RESOLUTION[side]
    cle = lambda r: (r["check"], r["target"], "" if r["check"] in SANS_MOIS else r["month"], r["part"])
    ouvertes = {cle(r): r for _, r in etat.iterrows()}
    # a check that could not run: alerts of that series (or of every series when the failure is not on one series)
    # are not verified this run (07.12.2026, second review: one failing series made the whole run degraded)
    pannes = set(al.loc[al.check == "check could not run", "target"].astype(str)) if "target" in al else set()
    degrade_pour = lambda cible: bool(pannes) and ("ALL" in pannes or str(cible) in pannes)
    reechelonnees = set(al.loc[al.check.isin(RECHELONNE), "target"].astype(str)) if "target" in al else set()
    vue, fermees, nouvel_etat = [], [], []
    # a verdict written with a month for an alert that has none (late data, a whole-file alert...) can never apply:
    # said in the report instead of ignored (07.12.2026, review lot 2)
    if len(journal) and len(al):
        sans = al[(al.month == "") & ~al.check.isin(SANS_MOIS) & (al.check != "review log unreadable")]
        j = journal[(journal.side == cote_journal) & (journal.month != "")]
        orph = j.merge(sans[["check", "target"]].drop_duplicates(), on=["check", "target"])
        if len(orph):
            exemples = "; ".join(f"{r.date} {r.check} {r.target} {r.month}" for r in orph.head(3).itertuples())
            al = pd.concat([al, pd.DataFrame([{"check": "review log row not applied", "target": "ALL", "severity": 1,
                                               "detail": f"{len(orph)} rows give a month for an alert without month "
                                                         f"(leave the month empty): {exemples}",
                                               "month": "", "part": "", "value": "", "ref": "", "base": ""}])],
                           ignore_index=True)
    if probleme_journal:
        al = pd.concat([al, pd.DataFrame([{"check": "review log unreadable", "target": "ALL", "severity": 3,
                                           "detail": probleme_journal + "; verdicts not applied this run",
                                           "month": "", "part": "", "value": "", "ref": "", "base": ""}])],
                       ignore_index=True)
    for _, r in al.iterrows():
        r = r.copy()
        r["mode"] = modes.get(r.check, "state")
        ancien = ouvertes.pop(cle(r), None)
        if r["mode"] == "event" and not reporter_evenements:
            ancien = None  # outputs: each run's event is a new event, even on the same nowcast
        r["first_seen"] = ancien["first_seen"] if ancien is not None else run
        r["reopened"] = ancien.get("reopened", "") if ancien is not None else ""
        r["reopened_skip"] = ancien.get("reopened_skip", "") if ancien is not None else ""
        saut = _sauter(r)
        v = verdict(journal, cote_journal, r.check, r.target, r.month, r.first_seen, saut)
        r["closed_severity"] = ""
        if v == "known issue" and r["mode"] == "state":
            # same problem, same severity as when it was judged: it stays known. Worse: a new episode, to judge again
            gr = _nombre(ancien.get("closed_severity", "")) if ancien is not None else None
            gr = gr if gr is not None else _nombre(ancien.get("severity", "")) if ancien is not None else None
            gr = gr if gr is not None else _nombre(r.severity)
            if gr is not None and _nombre(r.severity) is not None and _nombre(r.severity) > gr:
                dv = date_verdict(journal, cote_journal, r.check, r.target, r.month, r.first_seen, saut)
                r["detail"] = (f"{r.detail} | known issue of {dv}, worse since: severity {int(gr)} when judged, now "
                               f"{int(_nombre(r.severity))}; a new verdict is needed")
                deja = len(_lignes(journal, cote_journal, r.check, r.target, r.month, run))
                r["first_seen"], r["reopened"], r["reopened_skip"], v, ancien = run, run, str(deja), "", None
            else:
                r["closed_severity"] = f"{gr:g}" if gr is not None else ""
        if v in FERMANTS and r["mode"] == "state":
            # a closing verdict on a state alert (late data, newer data at the source...) stops applying when the
            # problem gets worse (higher severity than when the verdict was first applied) or after semaines_max
            # weeks: the alert comes back as a new episode (07.12.2026, second review: a verdict muted it for good)
            # severity when the verdict was first applied: the one the reviewer saw (last run's), since a verdict is
            # read the run after the report (07.12.2026, second review)
            gr = ancien.get("closed_severity", "") if ancien is not None and str(ancien.get("closed", "")) == "review" else ""
            gr = _nombre(gr) if str(gr) != "" else _nombre(ancien["severity"]) if ancien is not None \
                and _nombre(ancien.get("severity", "")) is not None else _nombre(r.severity)
            dv = date_verdict(journal, cote_journal, r.check, r.target, r.month, r.first_seen, saut)
            pire = pd.notna(_nombre(r.severity)) and pd.notna(gr) and _nombre(r.severity) > gr
            vieux = dv != "" and (pd.Timestamp(run) - pd.Timestamp(dv)).days // 7 >= semaines_max
            if pire or vieux:
                pourquoi = (f"severity {int(gr)} when closed, now {int(_nombre(r.severity))}" if pire
                            else f"verdict older than {semaines_max} weeks: check again")
                r["detail"] = (f"{r.detail} | verdict \"{v}\" of {dv} no longer applied: {pourquoi}; a new verdict is "
                               "needed to close it")
                # a new episode: the old verdict cannot apply to it, nor the rows of this day already in the log
                deja = len(_lignes(journal, cote_journal, r.check, r.target, r.month, run))
                r["first_seen"], r["reopened"], r["reopened_skip"], v, ancien = run, run, str(deja), "", None
            else:
                r["closed_severity"] = f"{gr:g}" if gr is not None else ""
        r["status"] = ("closed after review" if v in FERMANTS else "confirmed error" if v == "error"
                       else "known issue" if v == "known issue" else "ongoing" if ancien is not None else "new")
        r["closed"] = ""
        if probleme_journal and ancien is not None and str(ancien.get("closed", "")) == "review":
            # log unreadable this run: the alert is shown, and its closed state is kept for the next readable run
            # (07.12.2026, third review: the reference severity was lost)
            r["closed"], r["closed_severity"] = "review", ancien.get("closed_severity", "")
        if r.status == "closed after review":
            # kept in the state, marked closed, while the check still fires: the verdict keeps applying next week,
            # and the alert is listed as closed only once (07.12.2026, review: it came back as "new" a week later)
            if ancien is None or str(ancien.get("closed", "")) != "review":
                fermees.append(r)
            if r["mode"] not in ("info", "event"):
                r["closed"] = "review"
                r["last_seen"] = run
                nouvel_etat.append(r)
            continue
        vue.append(r)
        if r["mode"] != "info":
            nouvel_etat.append(r)
    # open alerts that the checks did not raise again this run
    for k, r in ouvertes.items():
        if str(r.get("closed", "")) == "review":
            # closed after review and not firing this run: kept silently if it fired in the previous run, so that a
            # check that pauses for a single run (a source gap when the public side gets a new month) does not bring
            # it back as "new"; a later return is a new episode (07.12.2026, review). Counted in runs, not days (a
            # missing weekly database does not end it). A run where a check could not run does not count.
            vu = str(r.get("last_seen", "")) or str(r.get("first_seen", ""))
            if degrade_pour(r.get("target", "")):
                r = r.copy()  # not verified this run: kept as if it fired
                nouvel_etat.append(r)
            elif vu and vu == run_prec:
                r = r.copy()
                r["_silencieux"] = "1"  # its last_seen stays the run it last fired
                nouvel_etat.append(r)
            continue
        r = r.copy()
        mode = r["mode"] or modes.get(r.check, "state")
        if mode in ("halfway", "differs") and str(r.target) in reechelonnees:
            mode = r["mode"] = "manual"  # kept in the state: next week's level cannot be compared either
            r["detail"] = f"{str(r.detail).split(' | still open since ')[0]} | whole history rescaled on {run}"
        v = verdict(journal, cote_journal, r.check, r.target, r.month, r.first_seen, _sauter(r))
        semaines = (pd.Timestamp(run) - pd.Timestamp(r.first_seen)).days // 7
        actuelle = valeur_actuelle(r.target, r.month, r.base) if valeur_actuelle is not None and r.month else None
        fini = resolue(mode, r, actuelle) if mode in ("halfway", "differs", "restored") else None
        if v in FERMANTS:
            r["status"] = "closed after review"
        elif mode == "info":
            continue
        elif mode == "event" and v != "error":
            continue
        elif degrade_pour(r.get("target", "")) and mode == "state":
            r["status"], r["detail"] = "ongoing", f"{str(r.detail).split(' | not verified this run')[0]} | not verified this run: a check could not run"
        elif mode == "state" or fini:
            r["status"] = "resolved"
            if fini:
                r["detail"] = f"{r.detail} | {'value back' if mode == 'restored' else 'value corrected'} since {r.first_seen}"
        elif v == "error":
            r["status"] = "confirmed error"
        elif semaines >= semaines_max:
            r["status"] = "expired"
        else:
            r["status"] = "ongoing"
            note = "data cannot tell (series or month not in this week's data)" if fini is None and mode != "manual" \
                else "to close in the review log once checked" if mode == "manual" else "not corrected"
            r["detail"] = f"{str(r.detail).split(' | still open since ')[0]} | still open since {r.first_seen}: {note}"
        (vue if r.status in ("ongoing", "confirmed error") else fermees).append(r)
        if r.status in ("ongoing", "confirmed error"):
            nouvel_etat.append(r)
    # a large revision of a value flagged earlier and corrected this run is that correction: shown with it
    corrigees = {(r.target, r.month): r.first_seen for r in fermees if r.status == "resolved" and r.month}
    garder = []
    for r in vue:
        if r.check in ("large revision", "history rescaled") and (r.target, r.month) in corrigees and r.status == "new":
            r["status"] = "resolved"
            r["detail"] = f"{r.detail} | correction of the value flagged on {corrigees[(r.target, r.month)]}"
            fermees.append(r)
            nouvel_etat = [x for x in nouvel_etat if cle(x) != cle(r)]
        else:
            garder.append(r)
    if mettre_a_jour:
        e = pd.DataFrame(nouvel_etat)
        if len(e):
            garde = e["_silencieux"].fillna("") == "1" if "_silencieux" in e else pd.Series(False, index=e.index)
            e = e.assign(side=side, last_seen=e["last_seen"].where(garde, run) if "last_seen" in e else run)
            for c in COLS:
                if c not in e:
                    e[c] = ""
            e = e[COLS]
        else:
            e = pd.DataFrame(columns=COLS)
        e.to_csv(os.path.join(rep, f"{run}.csv"), sep=";", index=False)
    # rows come from this run's alerts and from the state: their labels can repeat, so the index is renumbered
    # (duplicated labels stopped the report, fixed on 08.12.2026)
    return pd.DataFrame(garder).reset_index(drop=True), pd.DataFrame(fermees).reset_index(drop=True)


def a_traiter(al):
    """The part of the followed alerts that asks for something (22.12.2026): not judged a known issue, and either a
    confirmed error or a severity of 2 or more. A series keeps its lines of one status together: if one of them is to
    act on, its information goes with it."""
    gr = pd.to_numeric(al.severity).groupby([al.series, al.status]).transform("max")
    return (al.status != "known issue") & ((gr >= 2) | (al.status == "confirmed error"))


def compte_controles(comptes, unite=" series"):
    """Summary lines of a report: the checks that raised something, then how many raised nothing (22.12.2026)."""
    muets = sum(1 for n in comptes.values() if not n)
    return ([f"- {c.capitalize()}: {n}{unite}" for c, n in comptes.items() if n]
            + ([f"- Nothing from the {muets} other checks."] if muets and muets < len(comptes) else
               [f"- Nothing from the {muets} checks."] if muets else []))
