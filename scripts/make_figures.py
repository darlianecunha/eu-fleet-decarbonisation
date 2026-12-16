"""Step 3: figures from the public, aggregated outputs only."""
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
PUB, FIG = ROOT / "outputs" / "public", ROOT / "outputs" / "figures"
FIG.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.dpi": 150, "savefig.bbox": "tight"})

LABELS = {"structure": "Type and size mix", "within_fuel_eff": "Within-ship fuel efficiency",
          "within_carbon": "Within-ship fuel carbon factor", "realloc": "Reallocation among stayers",
          "entry": "Entrants", "exit": "Exiters"}
COLORS = {"structure": "#4C78A8", "within_fuel_eff": "#2E8B57", "within_carbon": "#9ACD32",
          "realloc": "#B279A2", "entry": "#F58518", "exit": "#E45756"}


def fig_index():
    fs = pd.read_csv(PUB / "fleet_series.csv", index_col="year")
    cols = {"aer_g_per_dwtnm": "CO₂ per dwt-n mile (AER)", "fuel_g_per_dwtnm": "Fuel per dwt-n mile",
            "carbon_factor_tco2_per_tfuel": "CO₂ per tonne of fuel", "co2_per_nm_kg": "CO₂ per n mile",
            "speed_kn": "Distance ÷ time at sea"}
    fig, ax = plt.subplots(figsize=(7, 4))
    for c, lab in cols.items():
        ax.plot(fs.index, 100 * fs[c] / fs[c].iloc[0], marker="o", ms=3, label=lab)
    for x, t in [(2023, "CII"), (2024, "EU ETS"), (2025, "FuelEU")]:
        ax.axvline(x, color="grey", lw=0.6, ls=":")
        ax.text(x, ax.get_ylim()[1], t, ha="center", va="bottom", fontsize=8, color="grey")
    ax.set_ylabel("Index, 2018 = 100")
    ax.set_title("Fleet calling at EU ports: intensity indicators", loc="left")
    ax.legend(frameon=False, fontsize=8, loc="lower left")
    fig.savefig(FIG / "fig1_fleet_index.png")


def fig_decomposition():
    d = pd.read_csv(PUB / "decomposition.csv")
    m = d[(d["run"] == "main") & ~d["period"].str.contains(r"\(")].set_index("period")
    cum = d[(d["run"] == "main") & d["period"].str.contains("chained")].iloc[0]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4), gridspec_kw={"width_ratios": [3, 2]})
    pos = m[list(LABELS)].clip(lower=0)
    neg = m[list(LABELS)].clip(upper=0)
    bp, bn = pd.Series(0.0, index=m.index), pd.Series(0.0, index=m.index)
    for k in LABELS:
        a1.bar(m.index, pos[k], bottom=bp, color=COLORS[k], label=LABELS[k])
        a1.bar(m.index, neg[k], bottom=bn, color=COLORS[k])
        bp += pos[k]
        bn += neg[k]
    a1.plot(m.index, m["total"], "k_", ms=18, mew=2, label="Total change")
    a1.axhline(0, color="black", lw=0.6)
    a1.set_ylabel("Change in g CO₂ per dwt-n mile")
    a1.set_title("Year-on-year decomposition", loc="left")
    a1.tick_params(axis="x", rotation=45)
    a1.legend(frameon=False, fontsize=7, ncol=3, loc="upper left", bbox_to_anchor=(0, -0.3))
    vals = [cum[k] for k in LABELS] + [cum["total"]]
    labs = [LABELS[k] for k in LABELS] + ["Total 2018 to 2025"]
    cols = [COLORS[k] for k in LABELS] + ["black"]
    a2.barh(labs[::-1], vals[::-1], color=cols[::-1])
    a2.axvline(0, color="black", lw=0.6)
    a2.set_xlabel("g CO₂ per dwt-n mile")
    a2.set_title(f"Cumulative, 2018 to 2025 ({100 * cum['total'] / cum['I0']:.1f} %)", loc="left")
    fig.tight_layout()
    fig.savefig(FIG / "fig2_decomposition.png")


def fig_by_type():
    t = pd.read_csv(PUB / "decomposition_by_type.csv", index_col="type_group")
    t = t.drop(index=[i for i in ["Other"] if i in t.index])
    rel = t[list(LABELS)].div(t["I0"], axis=0) * 100
    rel = rel.loc[(t["total"] / t["I0"]).sort_values().index]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    lp = pd.Series(0.0, index=rel.index)
    ln = pd.Series(0.0, index=rel.index)
    for k in LABELS:
        v = rel[k]
        ax.barh(rel.index, v.clip(lower=0), left=lp, color=COLORS[k], label=LABELS[k])
        ax.barh(rel.index, v.clip(upper=0), left=ln, color=COLORS[k])
        lp += v.clip(lower=0)
        ln += v.clip(upper=0)
    ax.plot(100 * t.loc[rel.index, "total"] / t.loc[rel.index, "I0"], rel.index, "k|", ms=12, mew=2,
            label="Total change")
    ax.axvline(0, color="black", lw=0.6)
    ax.set_xlabel("% of 2018 intensity (size mix within each type)")
    ax.set_title("Decomposition by ship type, 2018 to 2025 (chained)", loc="left")
    ax.legend(frameon=False, fontsize=7, loc="lower left")
    fig.savefig(FIG / "fig3_by_type.png")


def fig_events():
    e = pd.read_csv(PUB / "event_studies.csv")
    specs = [("CII (2023)", "l_aer", "CII: ln AER, proxy D/E vs others"),
             ("EU ETS (2024)", "l_aer", "ETS: ln AER per unit of EU share"),
             ("EU ETS (2024)", "l_spd", "ETS: ln (distance ÷ time at sea)"),
             ("FuelEU (2025)", "l_cf", "FuelEU: ln CO₂ per tonne of fuel")]
    fig, axs = plt.subplots(1, 4, figsize=(13, 3.2), sharex=True)
    for ax, (pol, out, title) in zip(axs, specs):
        r = e[(e["policy"] == pol) & (e["outcome"] == out)].sort_values("year")
        ax.fill_between(r["year"], r["ci_lo"], r["ci_hi"], alpha=0.25, color="#4C78A8")
        ax.plot(r["year"], r["coef"], marker="o", color="#4C78A8")
        ax.axhline(0, color="black", lw=0.6)
        ax.axvline(int(pol[-5:-1]) - 0.5, color="grey", ls=":")
        ax.set_title(title, fontsize=9, loc="left")
    axs[0].set_ylabel("Coefficient (95 % CI)")
    fig.tight_layout()
    fig.savefig(FIG / "fig4_event_studies.png")


def fig_fuel():
    fs = pd.read_csv(PUB / "fleet_series.csv", index_col="year")
    fig, ax = plt.subplots(figsize=(6, 3.5))
    ax.plot(fs.index, 100 * fs["lng_fuel_share"], marker="o", label="LNG share of fuel (inferred)")
    ax.plot(fs.index, 100 * fs["low_cf_ship_share"], marker="s",
            label="Ships with CO₂/fuel below 3.05 (LNG or zero-rated biofuel signal)")
    ax.set_ylabel("%")
    ax.set_title("Fuel-switching signals visible in MRV", loc="left")
    ax.legend(frameon=False, fontsize=8)
    fig.savefig(FIG / "fig5_fuel_signals.png")


if __name__ == "__main__":
    fig_index()
    fig_decomposition()
    fig_by_type()
    fig_events()
    fig_fuel()
    print("figures written to", FIG)
