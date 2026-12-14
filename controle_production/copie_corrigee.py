"""Corrected copy of the week's databases (06.12.2026, IN-43). The originals are never changed: the copy is written
beside the reports (rapports/corrected/), with a log of every cell changed, and the model keeps reading the originals.
Someone who wants to use the copy chooses to.

What the copy changes, and only that (from the measurements of IN-42, banc_public/README.md), in series in levels:
  left empty    an impossible value (zero or negative in a series that has always been positive, IN-15) that the
                source does not confirm: the model fills the month as any missing value; the replica showed that a
                trend estimate does no better for the nowcast. The adjusted value of that month, computed from the
                impossible raw value, is left empty too (unless it is unchanged since last week: only the raw value
                was revised). Wins over "value fixed" for the same month: a negative or
                sentinel value (-999) is never "undone" into another impossible value.
  value fixed   a scale error (x10, x100, x1000...) undone, when the proposal is "undo the scale" (same sign as the
                previous value) and the source does not have the same value: the only method exact on the public bench
                and on the replica of the nowcast. Applied to the base of the alert, and to the other base (raw /
                adjusted) when the same month shows the same ratio there.
Nothing else is changed: unusual values are often genuine (2020), revisions and rescaled histories are decisions for a
person (03.11.2026: a correction would have undone CPB's genuine base-year change), and the source's value was not
tested as a replacement.
Safeguards (independent review of 06.12.2026):
  - nothing is changed, in either file, unless the alert's own cell still holds the flagged value;
  - a scale error going on in the following months (the check sees only the first one: the second looks normal next to
    it) is fixed in those months too, as long as each one keeps the same positive ratio to the corrected value;
  - only the targeted field of the first row of that date is rewritten (quotes, other cells, line ends unchanged); the
    corrected value keeps the number of significant digits of the original;
  - the copies and log of an earlier run for the same date are removed first, so a rerun never leaves an old copy.
Limits: the adjusted copy is approximate (production computes the adjusted series from the raw one: a bad raw value
also moved the seasonal factors of nearby months); the transformed file (_tf) is not corrected. To run the model on
the copy, run the pipeline's seasonal adjustment and transformation on the corrected raw copy.
"""
import csv, glob, io, os

import numpy as np
import pandas as pd

import propositions as pr

ACTIONS = ["left empty", "value fixed"]  # order of precedence for one month


def lire_texte(chemin):
    """Read a database as text (replaced by the blind-test runners, which read their case files in place of the
    originals)."""
    with open(chemin, newline="") as g:
        return g.read()


def niveau_de(v, cat):
    return v in cat.index and str(cat.at[v, "transformation"]).startswith("growthr")


def actions(al, cat=None):
    """{(series, month): (action, value or NaN, check)} from the alerts with their proposals (ajouter_propositions)."""
    out = {}
    if not len(al) or "proposal_method" not in al:
        return out
    for _, r in al.iterrows():
        if not isinstance(r.month, str) or len(r.month) < 7:
            continue
        if cat is not None and not niveau_de(r.series, cat):
            continue
        cle = (r.series, r.month[:7])
        # an impossible value is left empty even when its proposal is carried by another alert of the same month
        # (series without an adjusted version: scale error and impossible value on the same base); not when the
        # value has changed since it was flagged (ecrire checks the cell again anyway)
        if r.check == "impossible value" and r.proposal_method != "keep" and \
                not str(r.get("proposal_note", "")).startswith("value changed since"):
            a = ("left empty", np.nan, r.check)
        elif r.check == "possible scale error" and " revised from " in str(r.get("detail", "")):
            continue  # a revised past value at the wrong scale: labelled and proposed, a person decides (07.12.2026,
            # second review of lot 2: a genuine fall revised in could be "fixed" x10)
        elif r.proposal_method == "scale" and r.proposal_confidence == "recommended" and float(r.proposal) > 0:
            a = ("value fixed", float(r.proposal), r.check)
        else:
            continue
        if cle not in out or ACTIONS.index(a[0]) < ACTIONS.index(out[cle][0]):
            out[cle] = a
    return out


def champs(ligne):
    """Spans (start, end) of the fields of one CSV line (commas inside quotes ignored)."""
    res, debut, dans = [], 0, False
    for i, c in enumerate(ligne):
        if c == '"':
            dans = not dans
        elif c == "," and not dans:
            res.append((debut, i))
            debut = i + 1
    res.append((debut, len(ligne)))
    return res


def texte_valeur(brut):
    b = brut.strip()
    return b[1:-1].replace('""', '"') if len(b) >= 2 and b[0] == b[-1] == '"' else b


def comme(original, v):
    """v written with the significant digits of the original text (181348 -> 181.348), never in scientific notation."""
    t = texte_valeur(original).lstrip("+-").lower().split("e")[0].replace(".", "").lstrip("0")
    chiffres = max(len(t), 1)
    return np.format_float_positional(v, precision=chiffres, unique=False, fractional=False, trim="-")


def modifier(texte, changements, na):
    """changements: {(column, month Timestamp): value or NaN}. Only the first row of each date is changed, only the
    targeted field. Returns (new text, [(column, month, old, new)])."""
    lignes = texte.splitlines(keepends=True)
    entete = next(csv.reader([lignes[0].lstrip("﻿")]))
    col = {}
    for i, c in enumerate(entete):
        col.setdefault(c, i)  # duplicated column names: the first one, as pandas reads it
    voulus = {}
    for (c, m), v in changements.items():
        if c in col:
            voulus.setdefault(m, []).append((col[c], c, v))
    faits, vus = [], set()
    for k in range(1, len(lignes)):
        brut = lignes[k]
        fin = brut[len(brut.rstrip("\r\n")):]
        corps = brut[:len(brut) - len(fin)]
        if not corps:
            continue
        sp = champs(corps)
        d = pd.to_datetime(texte_valeur(corps[sp[0][0]:sp[0][1]]), errors="coerce")
        if pd.isna(d) or d not in voulus or d in vus:
            continue
        vus.add(d)
        for i, c, v in sorted(voulus[d], key=lambda x: -x[0]):  # right to left: earlier spans stay valid
            if i >= len(sp):
                continue
            a, b = sp[i]
            ancien = corps[a:b]
            neuf = na if pd.isna(v) else comme(ancien, v)
            if ancien.strip().startswith('"') and not pd.isna(v):
                neuf = f'"{neuf}"'
            corps = corps[:a] + neuf + corps[b:]
            faits.append((c, d, texte_valeur(ancien), texte_valeur(neuf)))
        lignes[k] = corps + fin
    return "".join(lignes), faits


def retirer_anciens(dossier, jour, suffixe):
    """Remove the copies and log of an earlier run for the same date (moved to _old/ if removing is not allowed)."""
    anciens = glob.glob(os.path.join(dossier, f"{jour}_database*_corrected{suffixe}.csv")) + \
        glob.glob(os.path.join(dossier, f"{jour}_corrections{suffixe}.csv"))
    for f in anciens:
        try:
            os.remove(f)
        except OSError:
            os.makedirs(os.path.join(dossier, "_old"), exist_ok=True)
            os.replace(f, os.path.join(dossier, "_old", os.path.basename(f)))
    return anciens


def ecrire(al, fichiers, dossier, jour, suffixe, cat, precedents=None):
    """fichiers: {"raw": path, "sa": path}. Writes the corrected copies and the log when at least one cell changes.
    Returns the log (DataFrame) and the alerts with a column corrected_copy."""
    al = al.copy()
    al["corrected_copy"] = ""
    cols = ["date", "series", "month", "file", "action", "check", "original", "corrected"]
    retirer_anciens(dossier, jour, suffixe)
    acts = actions(al, cat)
    if not acts:
        return pd.DataFrame(columns=cols), al
    textes = {b: lire_texte(f) for b, f in fichiers.items() if f and os.path.exists(f)}
    bases = {}
    for b, t in textes.items():
        d = pd.read_csv(io.StringIO(t.lstrip("﻿")))
        d["date"] = pd.to_datetime(d["date"], errors="coerce")
        bases[b] = d.dropna(subset=["date"]).drop_duplicates("date").set_index("date").apply(pd.to_numeric, errors="coerce")
    veille = {}  # last week's databases: an adjusted cell left as it was last week is not emptied for a raw error
    for b, f in (precedents or {}).items():
        if f and os.path.exists(f):
            try:
                d = pd.read_csv(io.StringIO(lire_texte(f).lstrip("\ufeff")))
                d["date"] = pd.to_datetime(d["date"], errors="coerce")
                veille[b] = d.dropna(subset=["date"]).drop_duplicates("date").set_index("date").apply(pd.to_numeric, errors="coerce")
            except Exception:  # noqa: BLE001 - an unreadable file of last week is treated as missing
                pass
    changements = {b: {} for b in textes}
    origine = {}  # (file base, series, month) -> (action, check)
    for (v, mois), (action, valeur, check) in acts.items():
        m = pd.Timestamp(mois + "-01")
        lignes_al = al[(al.series == v) & (al.month.astype(str).str[:7] == mois) & (al.check == check)]
        alerte = lignes_al.iloc[0]
        base_alerte = "sa" if alerte.proposal_base == "adjusted" else "raw"
        try:
            signale = float(alerte.value)
        except (TypeError, ValueError):
            continue
        d0 = bases.get(base_alerte)
        # the alert's own cell must still hold the flagged value, or nothing is changed in either file
        if d0 is None or v not in d0 or m not in d0.index or pd.isna(d0.at[m, v]) or \
                not np.isclose(d0.at[m, v], signale, rtol=1e-9, atol=0):
            continue
        fait, hors_tolerance = False, False
        # the alert's own file first: the other file is changed only if the alert's file is (07.12.2026, second review:
        # a genuine fall left in the adjusted file was still rewritten in the raw file)
        for b in sorted(bases, key=lambda x: x != base_alerte):
            d = bases[b]
            if action == "value fixed" and b != base_alerte and not fait:
                break
            if v not in d or m not in d.index or pd.isna(d.at[m, v]):
                continue
            if action == "left empty":
                p_ = veille.get(b)
                if b != base_alerte and p_ is not None and v in p_ and m in p_.index and pd.notna(p_.at[m, v]) \
                        and np.isclose(p_.at[m, v], d.at[m, v], rtol=1e-12, atol=0):
                    continue  # this file still holds last week's value: only the raw value was revised
                changements[b][(v, m)] = np.nan
                origine[(b, v, m)] = (action, check)
                fait = True
                continue
            if b == base_alerte:
                nouv = valeur
            else:  # the other base: only if the same month shows the same ratio there
                c = pr.candidates(d[v].dropna(), m, True)
                if not ("scale" in c and d.at[m, v] != 0 and
                        np.isclose(c["scale"] / d.at[m, v], valeur / signale, rtol=1e-6)):
                    continue
                nouv = c["scale"]
            s_ = d[v].dropna()
            p_ = s_[s_.index < m]
            if not len(p_) or p_.iloc[-1] <= 0 or not pr.echelle_sure(s_, m, d.at[m, v] / p_.iloc[-1]):
                hors_tolerance = hors_tolerance or b == base_alerte
                continue  # labelled a scale error, but not within the series' own tolerance: left to a person
            ref = pr.reference_echelle(d[v].dropna(), m)
            if ref is None or ref <= 0 or nouv <= 0 or \
                    abs(np.log10(nouv / ref)) >= abs(np.log10(abs(d.at[m, v]) / ref)):
                continue  # never a "correction" that moves the value further from its reference
            facteur = nouv / d.at[m, v]
            changements[b][(v, m)] = nouv
            origine[(b, v, m)] = (action, check)
            fait = True
            s, prec = d[v].dropna(), nouv
            for m2 in s.index[s.index > m]:  # the same error in the following months
                x = s[m2]
                if prec <= 0 or x == 0 or x / prec <= 0 or (v, m2) in changements[b]:
                    break
                r = x / prec
                tol = pr.tolerance_propre(s, m2)
                if not (pd.notna(tol) and abs(np.log10(r) + np.log10(facteur)) < tol and abs(np.log10(r)) > 0.5):
                    break
                changements[b][(v, m2)] = x * facteur
                origine[(b, v, m2)] = (action, f"{check} (continued)")
                prec = x * facteur
        if not fait and hors_tolerance:
            al.loc[lignes_al.index, "corrected_copy"] = ("not applied: the ratio is not within the series' usual moves "
                                                         "of a power of 10 (a genuine move?), check by hand")
        if fait:
            autres = al[(al.series == v) & (al.month.astype(str).str[:7] == mois) & (al.corrected_copy == "")]
            al.loc[autres.index, "corrected_copy"] = f"{action} (by the {check} alert)"
            al.loc[lignes_al.index, "corrected_copy"] = action
    lignes = []
    noms = {"raw": "database", "sa": "database_sa"}
    for b, t in textes.items():
        if not changements[b]:
            continue
        na = "NA" if ",NA" in t or "NA," in t else ""
        nouveau, faits = modifier(t, changements[b], na)
        if not faits:
            continue
        os.makedirs(dossier, exist_ok=True)
        nom = f"{jour}_{noms[b]}_corrected{suffixe}.csv"
        with open(os.path.join(dossier, nom), "w", newline="") as g:
            g.write(nouveau)
        for c, d, ancien, neuf in faits:
            action, check = origine[(b, c, d)]
            lignes.append({"date": jour, "series": c, "month": f"{d:%Y-%m}", "file": nom, "action": action,
                           "check": check, "original": ancien, "corrected": neuf})
    journal = pd.DataFrame(lignes, columns=cols)
    if len(journal):
        journal.to_csv(os.path.join(dossier, f"{jour}_corrections{suffixe}.csv"), sep=";", index=False)
    else:  # nothing written: only the "not applied" notes stay
        al.loc[~al.corrected_copy.astype(str).str.startswith("not applied"), "corrected_copy"] = ""
    return journal, al
