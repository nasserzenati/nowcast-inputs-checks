"""Figure of the detection curves (03.12.2026): courbes_entrees.csv and courbes_sorties.csv -> courbes_detection.png."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

e = pd.read_csv("courbes_entrees.csv", sep=";")
s = pd.read_csv("courbes_sorties.csv", sep=";")
fig, (g, d) = plt.subplots(1, 2, figsize=(12, 4.6))
COUL = ["#009EDB", "#E07B39", "#5B8C5A"]
for (fam, nom), c in zip([("spike", "Shock in a new value"), ("revision", "Revision of a past value")], COUL):
    t = e[e.family == fam].groupby("size").caught.mean() * 100
    g.plot(t.index, t.values, marker="o", color=c, lw=2, label=nom)
g.axvline(5, color="#009EDB", ls=":", lw=1)
g.text(5.15, 45, "threshold of the\nunusual-value rule\n(z = 5)", fontsize=8, color="#009EDB")
g.axvline(3, color="#E07B39", ls=":", lw=1)
g.text(3.08, 70, "threshold of the\nrevision rule (3)", fontsize=8, color="#E07B39")
g.set_xscale("log"); g.set_xticks([1, 2, 3, 5, 7, 10, 20]); g.set_xticklabels([1, 2, 3, 5, 7, 10, 20])
g.set_xlabel("Size of the error (typical monthly changes, robust)"); g.set_ylabel("% of injected errors caught")
g.set_title("Inputs: 60-week sample since 2021", loc="left", fontsize=11)
g.set_ylim(-3, 103); g.grid(axis="y", alpha=0.3); g.legend(frameon=False, loc="upper left")
for (typ, nom), c in zip([("jump_one", "Move made by one input"), ("jump_spread", "Move spread over 5 inputs"),
                          ("revisions", "Move made by revisions")], COUL):
    t = s[s.type == typ].groupby("size").caught.mean() * 100
    d.plot(t.index, t.values, marker="o", color=c, lw=2, label=nom)
d.set_xlabel("Size of the move of the nowcast (points of %)"); d.set_ylabel("% caught")
d.set_title("Outputs: 120 past runs since 2021", loc="left", fontsize=11)
d.set_ylim(-3, 103); d.grid(axis="y", alpha=0.3); d.legend(frameon=False, loc="lower right")
for ax in (g, d):
    ax.spines[["top", "right"]].set_visible(False)
fig.text(0.01, 0.01, "False alarms on clean data since 2021 (upper bound): unusual new value 2.3% of new values; "
         "large revision 0.3% of series-weeks; large change of a nowcast 1.5% and one-input move 1.1% of nowcast-runs.",
         fontsize=8, color="#555")
fig.tight_layout(rect=(0, 0.05, 1, 1))
fig.savefig("courbes_detection.png", dpi=150)
