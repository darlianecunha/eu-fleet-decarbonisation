"""Step 2: fleet series, decompositions, speed channel and policy event studies.

Every file written to outputs/public/ is aggregated (year, type, size class);
no IMO number, ship name or company appears in it.
"""
import json
import pathlib
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from fleetdecarb import decompose, load, policy  # noqa: E402

OUT = ROOT / "outputs" / "public"
OUT.mkdir(parents=True, exist_ok=True)
YEARS = list(range(2018, 2026))
MIN_CELL = 10                                   # suppress cells with fewer ships


def fleet_stats(d: pd.DataFrame) -> pd.Series:
    w, f, c = d["work_dwtnm"].sum(), d["fuel_t"].sum(), d["co2_t"].sum()
    eq = d["co2eq_t"].sum(min_count=1)
    return pd.Series({
        "ships": d["imo"].nunique(),
        "co2_mt": c / 1e6,
        "aer_g_per_dwtnm": c * 1e6 / w,
        "fuel_g_per_dwtnm": f * 1e6 / w,
        "carbon_factor_tco2_per_tfuel": c / f,
        "speed_kn": d["distance_nm"].sum() / d["time_sea_h"].sum(),
        "co2_per_nm_kg": c * 1000 / d["distance_nm"].sum(),
        "lng_fuel_share": d.loc[d["is_lng_fuelled"], "fuel_t"].sum() / f,
        "low_cf_ship_share": (d["cf"] < 3.05).mean(),
        "eu_regulated_share": (d["eu_share"] * d["co2_t"]).sum() / c,
        "co2eq_to_co2": eq / c if pd.notna(eq) else np.nan,
        "mean_age_years": d.drop_duplicates("imo")["age"].mean(),
        "age_coverage": d["age"].notna().mean(),
    })


def main():
    p = pd.read_pickle(ROOT / "data" / "processed" / "panel.pkl")
    base = p[p["valid"] & p["core_scope"] & p["dwt_observed"]].copy()
    incl_imp = p[p["valid"] & p["core_scope"]].copy()

    # ---------------- coverage ------------------------------------------------
    cov = p.groupby("year").apply(lambda d: pd.Series({
        "ships_published": d["imo"].nunique(),
        "co2_published_mt": d["co2_t"].sum() / 1e6,
        "ships_main_sample": base.loc[base["year"] == d.name, "imo"].nunique(),
        "co2_share_main_sample": base.loc[base["year"] == d.name, "co2_t"].sum() / d["co2_t"].sum(),
        "co2_share_with_imputed_dwt": incl_imp.loc[incl_imp["year"] == d.name, "co2_t"].sum() / d["co2_t"].sum(),
        "ships_outside_core_scope": d.loc[~d["core_scope"], "imo"].nunique(),
    }))
    cov.to_csv(OUT / "coverage.csv")

    # ---------------- fleet series ---------------------------------------------
    fs = base.groupby("year").apply(fleet_stats)
    fs.to_csv(OUT / "fleet_series.csv")
    bt = base.groupby(["type_group", "year"]).apply(fleet_stats).reset_index()
    bt = bt[bt["ships"] >= MIN_CELL]
    bt.to_csv(OUT / "fleet_series_by_type.csv", index=False)

    # ---------------- decompositions -------------------------------------------
    runs = {
        "main": (base, "group"),
        "with_imputed_dwt": (incl_imp, "group"),
        "type_only_groups": (base, "type_group"),
    }
    # DWT-free lens: intensity per n mile, groups = type only
    nm = p[p["valid"] & p["core_scope"]].copy()
    nm["work_dwtnm"] = nm["distance_nm"] * 1e3            # scaled so intensity is in kg CO2 / nm
    runs["per_nm_type_only"] = (nm, "type_group")

    allres = []
    for name, (d, by) in runs.items():
        r = decompose.chained(d, YEARS, by)
        r["run"] = name
        allres.append(r.reset_index())
        # long difference for comparison
        ld = decompose.decompose_pair(d[d["year"] == YEARS[0]], d[d["year"] == YEARS[-1]], by)
        ld.update(period=f"{YEARS[0]}-{YEARS[-1]} (long difference)", run=name)
        allres.append(pd.DataFrame([ld]))
    dec = pd.concat(allres, ignore_index=True)
    cols = ["run", "period", "I0", "I1", "total"] + decompose.COMPONENTS
    dec = dec[cols]
    dec.to_csv(OUT / "decomposition.csv", index=False)

    # decomposition by type (within each type, groups = size quintiles)
    rows = []
    for tg, d in base.groupby("type_group"):
        if d.groupby("year")["imo"].nunique().min() < 30:
            continue
        r = decompose.chained(d, YEARS, "group").iloc[-1]
        r["type_group"] = tg
        rows.append(r)
    pd.DataFrame(rows).set_index("type_group")[["I0", "I1", "total"] + decompose.COMPONENTS] \
        .to_csv(OUT / "decomposition_by_type.csv")

    # ---------------- speed channel --------------------------------------------
    s = base.copy()
    s["l_fi"] = np.log(s["fuel_int"])
    s["l_aer"] = np.log(s["aer"])
    s["l_spd"] = np.log(s["speed_kn"])
    s["year_s"] = s["year"].astype(str)
    yd = pd.get_dummies(s["year"], prefix="y", dtype=float).drop(columns="y_2018")
    s = pd.concat([s, yd], axis=1)
    ycols = list(yd.columns)
    no_spd = policy.fe_ols(s, "l_aer", ycols, ["imo"], "imo")
    with_spd = policy.fe_ols(s, "l_aer", ycols + ["l_spd"], ["imo"], "imo")
    speed = pd.DataFrame({
        "year": [int(c[2:]) for c in ycols],
        "within_ship_change_pct": 100 * (np.exp(no_spd.loc[ycols, "coef"].values) - 1),
        "speed_adjusted_change_pct": 100 * (np.exp(with_spd.loc[ycols, "coef"].values) - 1),
    })
    speed.loc[len(speed)] = [2018, 0.0, 0.0]
    speed = speed.sort_values("year")
    speed["speed_elasticity"] = with_spd.loc["l_spd", "coef"]
    speed["speed_elasticity_se"] = with_spd.loc["l_spd", "se"]
    speed.to_csv(OUT / "speed_channel.csv", index=False)

    # ---------------- policy event studies -------------------------------------
    es = []
    q = base.copy()
    q["l_aer"], q["l_cf"], q["l_spd"] = np.log(q["aer"]), np.log(q["cf"]), np.log(q["speed_kn"])

    # CII: ships rated D or E (proxy) on their 2019-2020 average, base year 2022
    pre = (q[q["year"].isin([2019, 2020]) & q["cii_ratio"].notna()]
           .groupby("imo").agg(r=("cii_ratio", "mean"), t=("type_fixed", "first"), w=("dwt", "first")))
    pre["rating"] = [policy.cii_rating(t, w, policy.cii_reference(t, w) * r * (1 - 0.01), 2020)
                     if np.isfinite(r) else None for t, w, r in zip(pre["t"], pre["w"], pre["r"])]
    q["cii_low"] = q["imo"].map(pre["rating"].isin(["D", "E"]).astype(float))
    for y in ["l_aer", "l_spd"]:
        r = policy.event_study(q[q["cii_low"].notna()], y, "cii_low", 2022, list(range(2019, 2026)))
        r["policy"], r["outcome"], r["exposure"] = "CII (2023)", y, "proxy rating D/E in 2019-2020"
        es.append(r)

    # ETS: EU-regulated CO2 share, mean of 2021-2022, base year 2023
    expo = q[q["year"].isin([2021, 2022])].groupby("imo")["eu_share"].mean()
    q["ets_expo"] = q["imo"].map(expo)
    for y in ["l_aer", "l_cf", "l_spd"]:
        r = policy.event_study(q[q["ets_expo"].notna()], y, "ets_expo", 2023, list(range(2019, 2026)))
        r["policy"], r["outcome"], r["exposure"] = "EU ETS (2024)", y, "EU-regulated CO2 share 2021-2022"
        es.append(r)

    # FuelEU: same exposure, carbon factor of fuel, base year 2024
    r = policy.event_study(q[q["ets_expo"].notna()], "l_cf", "ets_expo", 2024, list(range(2019, 2026)))
    r["policy"], r["outcome"], r["exposure"] = "FuelEU (2025)", "l_cf", "EU-regulated CO2 share 2021-2022"
    es.append(r)
    pd.concat(es).to_csv(OUT / "event_studies.csv", index=False)

    # CII rating mix (proxy) by year
    rm = (base[base["cii_rating"].notna()].groupby("year")["cii_rating"]
          .value_counts(normalize=True).unstack().fillna(0))
    rm.to_csv(OUT / "cii_proxy_rating_mix.csv")

    # ---------------- FuelEU pooling (sibling project) -------------------------
    paths = load.load_paths()
    pj = paths.get("pooling_summary")
    if pj and pathlib.Path(pj).exists():
        (OUT / "fueleu_pooling_summary.json").write_text(pathlib.Path(pj).read_text())

    summary = {
        "aer_2018": float(fs.loc[2018, "aer_g_per_dwtnm"]),
        "aer_2025": float(fs.loc[2025, "aer_g_per_dwtnm"]),
        "aer_change_pct": float(100 * (fs.loc[2025, "aer_g_per_dwtnm"] / fs.loc[2018, "aer_g_per_dwtnm"] - 1)),
        "main_chained": dec[(dec["run"] == "main") & dec["period"].str.contains("chained")]
        .iloc[0][["total"] + decompose.COMPONENTS].astype(float).to_dict(),
        "speed_elasticity": float(with_spd.loc["l_spd", "coef"]),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
