"""Exact additive decompositions of the change in fleet carbon intensity.

Fleet intensity in year t is a ratio of sums, I_t = sum(CO2) / sum(W), where W
is capacity-distance (dwt x n mile). Writing it as a share-weighted mean,
I_t = sum_g S_gt I_gt over groups g (ship type x size quintile), and within a
group I_gt = sum_i s_it I_it over ships, gives three layers:

1. Structure (LMDI-I, additive): change in the type and size mix of activity.
2. Within each group, a dynamic decomposition in the spirit of Melitz and
   Polanec (2015): survivors (ships present in both years), entrants and exiters.
   The survivor term is split, with midpoint weights, into the change of each
   ship's own intensity ('within-ship') and the reallocation of activity among
   survivors.
3. The within-ship term is split, again with midpoints, into fuel efficiency
   (fuel per dwt-nm) and carbon factor (CO2 per tonne of fuel), so
   I = FI x CF.

Every layer adds up exactly to the observed change, which the tests check.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def logmean(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(np.isclose(a, b), a, (a - b) / (np.log(a) - np.log(b)))
    return out


def _group_stats(d: pd.DataFrame, by: str) -> pd.DataFrame:
    g = d.groupby(by).agg(co2=("co2_t", "sum"), w=("work_dwtnm", "sum"))
    g["I"] = g["co2"] * 1e6 / g["w"]
    g["S"] = g["w"] / g["w"].sum()
    return g


def lmdi_structure(d0: pd.DataFrame, d1: pd.DataFrame, by: str = "group") -> dict:
    """Additive LMDI-I on I = sum S_g I_g. Groups must exist in both years."""
    g0, g1 = _group_stats(d0, by), _group_stats(d1, by)
    common = g0.index.intersection(g1.index)
    g0, g1 = g0.loc[common], g1.loc[common]
    # renormalise shares on common groups (groups missing in a year are negligible
    # and reported separately as 'unmatched groups')
    for g in (g0, g1):
        g["S"] = g["w"] / g["w"].sum()
    V0, V1 = g0["S"] * g0["I"], g1["S"] * g1["I"]
    L = logmean(V1.values, V0.values)
    structure = float(np.sum(L * np.log(g1["S"].values / g0["S"].values)))
    intensity = float(np.sum(L * np.log(g1["I"].values / g0["I"].values)))
    # weight that maps each group's intensity change into the LMDI intensity effect
    dI = (g1["I"] - g0["I"]).values
    with np.errstate(divide="ignore", invalid="ignore"):
        wgt = np.where(np.abs(dI) > 1e-12, L * np.log(g1["I"].values / g0["I"].values) / dI,
                       0.5 * (g0["S"].values + g1["S"].values))
    return {"structure": structure, "intensity": intensity,
            "I0": float(V0.sum()), "I1": float(V1.sum()),
            "weights": pd.Series(wgt, index=common), "groups": common}


def dynamic_within(d0: pd.DataFrame, d1: pd.DataFrame) -> dict:
    """Survivor / entry / exit split of the change in one group's intensity."""
    a = d0.set_index("imo")[["co2_t", "fuel_t", "work_dwtnm"]]
    b = d1.set_index("imo")[["co2_t", "fuel_t", "work_dwtnm"]]
    I0 = a["co2_t"].sum() * 1e6 / a["work_dwtnm"].sum()
    I1 = b["co2_t"].sum() * 1e6 / b["work_dwtnm"].sum()
    S = a.index.intersection(b.index)
    E = b.index.difference(a.index)
    X = a.index.difference(b.index)
    res = dict(I0=I0, I1=I1, within=0.0, within_fuel_eff=0.0, within_carbon=0.0,
               realloc=0.0, entry=0.0, exit=0.0, n_surv=len(S), n_entry=len(E), n_exit=len(X))
    if len(S) == 0:                                    # complete turnover: all change is net entry
        res["entry"] = I1 - I0
        return res

    def agg(df):
        return df["co2_t"].sum() * 1e6 / df["work_dwtnm"].sum()

    IS0, IS1 = agg(a.loc[S]), agg(b.loc[S])
    sE1 = b.loc[E, "work_dwtnm"].sum() / b["work_dwtnm"].sum()
    sX0 = a.loc[X, "work_dwtnm"].sum() / a["work_dwtnm"].sum()
    res["entry"] = sE1 * (agg(b.loc[E]) - IS1) if len(E) else 0.0
    res["exit"] = sX0 * (IS0 - agg(a.loc[X])) if len(X) else 0.0

    # survivors: midpoint shift-share on normalised survivor shares
    s0 = a.loc[S, "work_dwtnm"] / a.loc[S, "work_dwtnm"].sum()
    s1 = b.loc[S, "work_dwtnm"] / b.loc[S, "work_dwtnm"].sum()
    i0 = a.loc[S, "co2_t"] * 1e6 / a.loc[S, "work_dwtnm"]
    i1 = b.loc[S, "co2_t"] * 1e6 / b.loc[S, "work_dwtnm"]
    sm, im = (s0 + s1) / 2, (i0 + i1) / 2
    res["within"] = float((sm * (i1 - i0)).sum())
    res["realloc"] = float(((s1 - s0) * im).sum())

    # within-ship: fuel efficiency x carbon factor (midpoint, exact)
    f0 = a.loc[S, "fuel_t"] * 1e6 / a.loc[S, "work_dwtnm"]
    f1 = b.loc[S, "fuel_t"] * 1e6 / b.loc[S, "work_dwtnm"]
    c0 = a.loc[S, "co2_t"] / a.loc[S, "fuel_t"]
    c1 = b.loc[S, "co2_t"] / b.loc[S, "fuel_t"]
    res["within_fuel_eff"] = float((sm * (c0 + c1) / 2 * (f1 - f0)).sum())
    res["within_carbon"] = float((sm * (f0 + f1) / 2 * (c1 - c0)).sum())
    return res


COMPONENTS = ["structure", "within_fuel_eff", "within_carbon", "realloc", "entry", "exit", "unmatched"]


def decompose_pair(d0: pd.DataFrame, d1: pd.DataFrame, by: str = "group") -> dict:
    """Full decomposition of I(d1) - I(d0). Returns components in g CO2 / dwt-nm."""
    I0 = d0["co2_t"].sum() * 1e6 / d0["work_dwtnm"].sum()
    I1 = d1["co2_t"].sum() * 1e6 / d1["work_dwtnm"].sum()
    lm = lmdi_structure(d0, d1, by)
    out = {k: 0.0 for k in COMPONENTS}
    out["structure"] = lm["structure"]
    for g in lm["groups"]:
        r = dynamic_within(d0[d0[by] == g], d1[d1[by] == g])
        w = lm["weights"].loc[g]
        for k in ["within_fuel_eff", "within_carbon", "realloc", "entry", "exit"]:
            out[k] += w * r[k]
    # groups present in one year only (rare) and rounding: close the identity
    out["unmatched"] = (I1 - I0) - sum(out[k] for k in COMPONENTS if k != "unmatched")
    out.update(I0=I0, I1=I1, total=I1 - I0)
    return out


def chained(panel: pd.DataFrame, years: list[int], by: str = "group") -> pd.DataFrame:
    """Year-on-year decompositions, plus the cumulative sum over the period."""
    rows = []
    for y0, y1 in zip(years[:-1], years[1:]):
        r = decompose_pair(panel[panel["year"] == y0], panel[panel["year"] == y1], by)
        r.update(period=f"{y0}-{y1}")
        rows.append(r)
    df = pd.DataFrame(rows).set_index("period")
    cum = df[COMPONENTS + ["total"]].sum()
    cum["I0"], cum["I1"] = df["I0"].iloc[0], df["I1"].iloc[-1]
    df.loc[f"{years[0]}-{years[-1]} (chained)"] = cum
    return df
