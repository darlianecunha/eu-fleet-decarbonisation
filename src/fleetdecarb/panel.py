"""Build a ship-year panel from the stacked MRV reports.

One row per IMO number and reporting year. Ships with several reports in a
year (change of company, partial reports) are summed. Intensity is measured
per unit of capacity-distance (dwt x n mile), which is the denominator of the
IMO Annual Efficiency Ratio (AER) behind the CII.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

GWP_CH4, GWP_N2O = 25, 298          # GWP100 as used by FuelEU Maritime

# Harmonised labels: EMSA added "(Offshore)" and "(Cruise ...)" sub-labels in later years
TYPE_MAP = {
    "Passenger ship (Cruise Passenger ship)": "Passenger ship",
    "Container/ro-ro cargo ship": "Ro-ro ship",
    "Combination carrier": "Bulk carrier",
}
# Groups used in tables and the structural decomposition
TYPE_GROUP = {
    "Bulk carrier": "Bulk carrier",
    "Oil tanker": "Oil tanker",
    "Chemical tanker": "Chemical tanker",
    "Container ship": "Container ship",
    "General cargo ship": "General cargo",
    "Gas carrier": "Gas and LNG carrier",
    "LNG carrier": "Gas and LNG carrier",
    "Vehicle carrier": "Vehicle carrier",
    "Ro-ro ship": "Ro-ro and ro-pax",
    "Ro-pax ship": "Ro-ro and ro-pax",
    "Passenger ship": "Passenger and cruise",
    "Refrigerated cargo carrier": "Refrigerated cargo",
    "Other ship types": "Other",
    "Other ship types (Offshore)": "Offshore",
}
N_SIZE_BINS = 5


def aggregate_reports(rep: pd.DataFrame) -> pd.DataFrame:
    """Sum reports to one row per IMO-year and derive distance."""
    r = rep.copy()
    dist = r["co2_t"] * 1000 / r["co2_per_nm"]
    alt = r["fuel_t"] * 1000 / r["fuel_per_nm"]
    r["distance_nm"] = dist.where(np.isfinite(dist) & (dist > 0), alt)
    r["distance_nm"] = r["distance_nm"].where(np.isfinite(r["distance_nm"]) & (r["distance_nm"] > 0))
    r["ship_type"] = r["ship_type"].replace(TYPE_MAP)
    r["n_reports"] = 1
    r["missing_distance"] = r["distance_nm"].isna() & (r["co2_t"] > 0)

    # type of the largest report in the year
    main = (r.sort_values("co2_t", ascending=False)
             .drop_duplicates(["imo", "year"])[["imo", "year", "ship_type", "tech_eff"]])
    sums = ["fuel_t", "co2_t", "co2_intra", "co2_out", "co2_in", "co2_berth",
            "ch4_t", "n2o_t", "time_sea_h", "distance_nm", "n_reports", "missing_distance"]
    agg = r.groupby(["imo", "year"], as_index=False)[sums].sum(min_count=1)
    agg = agg.merge(main, on=["imo", "year"], how="left")
    return agg


def impute_dwt(p: pd.DataFrame) -> pd.Series:
    """Ship-level DWT predicted from CO2 per n mile and speed, within type group.

    Fitted on ships with an observed DWT. Used only in sensitivity runs, since
    an imputed capacity pulls a ship's intensity towards the type average.
    """
    d = p[(p["co2_t"] > 0) & (p["distance_nm"] > 500) & (p["time_sea_h"] > 0)].copy()
    d["l_cpn"] = np.log(d["co2_t"] * 1000 / d["distance_nm"])
    d["l_spd"] = np.log((d["distance_nm"] / d["time_sea_h"]).clip(2, 30))
    ship = d.groupby("imo").agg(l_cpn=("l_cpn", "median"), l_spd=("l_spd", "median"),
                                tg=("type_group", "first"), dwt=("dwt", "first"))
    out = {}
    for tg, g in ship.groupby("tg"):
        fit = g.dropna(subset=["dwt"])
        if len(fit) < 30:
            continue
        X = np.column_stack([np.ones(len(fit)), fit["l_cpn"], fit["l_spd"]])
        beta, *_ = np.linalg.lstsq(X, np.log(fit["dwt"]), rcond=None)
        todo = g[g["dwt"].isna()]
        Xp = np.column_stack([np.ones(len(todo)), todo["l_cpn"], todo["l_spd"]])
        out.update(dict(zip(todo.index, np.exp(Xp @ beta))))
    return pd.Series(out, dtype=float)


def add_ship_attributes(p: pd.DataFrame, dwt: pd.Series, build_year: pd.Series,
                        dwt_supp: pd.Series | None = None) -> pd.DataFrame:
    p = p.copy()
    # one type per ship: the most frequent label over all years (ties: latest)
    modal = (p.sort_values("year").groupby("imo")["ship_type"]
              .agg(lambda s: s.value_counts().index[0]))
    p["type_fixed"] = p["imo"].map(modal)
    p["type_group"] = p["type_fixed"].map(TYPE_GROUP).fillna("Other")
    p["dwt"] = p["imo"].map(dwt)
    p["dwt_source"] = np.where(p["dwt"].notna(), "base", None)
    if dwt_supp is not None and len(dwt_supp):
        fill = p["dwt"].isna() & p["imo"].isin(dwt_supp.index)
        p.loc[fill, "dwt"] = p.loc[fill, "imo"].map(dwt_supp)
        p.loc[fill, "dwt_source"] = "supplement"
    imp = impute_dwt(p)
    fill = p["dwt"].isna() & p["imo"].isin(imp.index)
    p.loc[fill, "dwt"] = p.loc[fill, "imo"].map(imp)
    p.loc[fill, "dwt_source"] = "imputed"
    p["dwt_observed"] = p["dwt_source"].isin(["base", "supplement"])
    p["build_year"] = p["imo"].map(build_year)
    p["age"] = p["year"] - p["build_year"]

    # size bins: DWT quintiles within each type group, computed over ships (not ship-years)
    ships = p[p["dwt_observed"]].drop_duplicates("imo")[["imo", "type_group", "dwt"]]
    ships["size_bin"] = (ships.groupby("type_group")["dwt"]
                         .transform(lambda s: pd.qcut(s.rank(method="first"), N_SIZE_BINS,
                                                      labels=False) + 1))
    # bin edges from observed ships; imputed ships are placed on the same edges
    edges = ships.groupby(["type_group", "size_bin"])["dwt"].max()
    def _bin(row):
        if pd.isna(row["dwt"]) or row["type_group"] not in edges.index.get_level_values(0):
            return np.nan
        e = edges.loc[row["type_group"]]
        return int(e.index[np.searchsorted(e.values, row["dwt"]).clip(0, len(e) - 1)])
    sb = ships.set_index("imo")["size_bin"]
    p["size_bin"] = p["imo"].map(sb)
    miss = p["size_bin"].isna() & p["dwt"].notna()
    lookup = p.loc[miss].drop_duplicates("imo").set_index("imo").apply(_bin, axis=1)
    p.loc[miss, "size_bin"] = p.loc[miss, "imo"].map(lookup)
    p["group"] = p["type_group"] + " | Q" + p["size_bin"].astype("Int64").astype(str)
    return p


def add_metrics(p: pd.DataFrame) -> pd.DataFrame:
    p = p.copy()
    p["work_dwtnm"] = p["dwt"] * p["distance_nm"]                       # capacity-distance
    p["aer"] = p["co2_t"] * 1e6 / p["work_dwtnm"]                       # g CO2 / dwt-nm
    p["fuel_int"] = p["fuel_t"] * 1e6 / p["work_dwtnm"]                 # g fuel / dwt-nm
    p["cf"] = p["co2_t"] / p["fuel_t"]                                  # t CO2 / t fuel
    p["co2_per_nm"] = p["co2_t"] * 1000 / p["distance_nm"]              # kg CO2 / nm
    p["speed_kn"] = p["distance_nm"] / p["time_sea_h"]
    p["co2eq_t"] = p["co2_t"] + GWP_CH4 * p["ch4_t"].fillna(0) + GWP_N2O * p["n2o_t"].fillna(0)
    p.loc[p["year"] < 2024, "co2eq_t"] = np.nan                         # CH4 and N2O only from 2024
    p["ch4_per_fuel"] = p["ch4_t"] / p["fuel_t"]
    # EU-regulated share of CO2: 100 % intra-EU and at berth, 50 % of voyages to or from the EU
    covered = (p["co2_intra"].fillna(0) + p["co2_berth"].fillna(0)
               + 0.5 * (p["co2_in"].fillna(0) + p["co2_out"].fillna(0)))
    p["eu_share"] = (covered / p["co2_t"]).clip(0, 1)
    p["is_lng_fuelled"] = (p["cf"] < 2.95) & ((p["year"] < 2024) | (p["ch4_per_fuel"] > 1e-3))
    return p


def flag_valid(p: pd.DataFrame) -> pd.DataFrame:
    """Rows usable for intensity work. Thresholds are deliberately loose."""
    p = p.copy()
    ok = (
        p["dwt"].gt(0) & p["distance_nm"].gt(0) & p["co2_t"].gt(0) & p["fuel_t"].gt(0)
        & p["time_sea_h"].gt(0)
        & p["speed_kn"].between(2, 30)
        & p["cf"].between(1.0, 3.3)
        & p["distance_nm"].ge(500)
        & ~p["missing_distance"].astype(bool)
    )
    # drop extreme intensities within type group (0.5 % in each tail, pooled years)
    la = np.log(p["aer"].where(ok))
    lo = la.groupby(p["type_group"]).transform(lambda s: s.quantile(0.005))
    hi = la.groupby(p["type_group"]).transform(lambda s: s.quantile(0.995))
    p["valid"] = ok & la.between(lo, hi)
    return p


def flag_scope(p: pd.DataFrame) -> pd.DataFrame:
    """Mark ships that entered only because the MRV scope widened.

    Offshore ships joined in 2024 and small general cargo and offshore ships
    (400 to 5 000 GT) in 2025. The core scope keeps the ship categories and the
    size range that the regulation covered in every year from 2018.
    """
    p = p.copy()
    gc_min = p.loc[(p["year"] <= 2023) & (p["type_group"] == "General cargo"), "dwt"].quantile(0.01)
    small_gc = (p["type_group"] == "General cargo") & (p["dwt"] < gc_min)
    p["core_scope"] = ~p["type_group"].isin(["Offshore"]) & ~(small_gc & (p["year"] >= 2025))
    return p


def build_panel(rep: pd.DataFrame, dwt: pd.Series, build_year: pd.Series,
                dwt_supp: pd.Series | None = None) -> pd.DataFrame:
    p = aggregate_reports(rep)
    p = add_ship_attributes(p, dwt, build_year, dwt_supp)
    p = add_metrics(p)
    p = flag_valid(p)
    p = flag_scope(p)
    return p
