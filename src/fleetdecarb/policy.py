"""Policy exposure measures and event-study regressions.

CII. The IMO Carbon Intensity Indicator applies from 2023. A proxy rating is
computed from MRV data: attained AER on EU-related voyages against the 2019
reference line (MEPC.353(78)), the reduction factor of each year (MEPC.338(76))
and the rating boundaries (MEPC.354(78)). Only ship types whose CII capacity is
deadweight are rated, because gross tonnage is not available here.

ETS and FuelEU. Exposure is the share of a ship's CO2 that falls under EU rules
(100 % intra-EU and at berth, 50 % of voyages to or from the EU), measured
before the policy starts.

The event studies use two-way fixed effects (ship, and type-by-year) estimated
by alternating projections, with standard errors clustered by ship. They
describe differential change by exposure; they are not clean causal estimates
(see README, 'Identification').
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# MEPC.353(78) Table 1: (a, c, capacity cap or None) by type, with size splits
def cii_reference(ship_type: str, dwt: float) -> float:
    t = ship_type
    if t == "Bulk carrier":
        return 4745 * min(dwt, 279_000) ** -0.622
    if t == "Gas carrier":
        return 14405e7 * dwt ** -2.071 if dwt >= 65_000 else 8104 * dwt ** -0.639
    if t in ("Oil tanker", "Chemical tanker"):
        return 5247 * dwt ** -0.610
    if t == "Container ship":
        return 1984 * dwt ** -0.489
    if t == "General cargo ship":
        return 31948 * dwt ** -0.792 if dwt >= 20_000 else 588 * dwt ** -0.3885
    if t == "Refrigerated cargo carrier":
        return 4600 * dwt ** -0.557
    if t == "Combination carrier":
        return 5119 * dwt ** -0.622
    if t == "LNG carrier":
        if dwt >= 100_000:
            return 9.827 * dwt ** 0.0
        return 14479e10 * max(dwt, 65_000) ** -2.673
    return np.nan


# MEPC.354(78): exp(d1..d4) boundaries of attained / required
BOUNDS = {
    "Bulk carrier": (0.86, 0.94, 1.06, 1.18),
    "Gas carrier_large": (0.81, 0.91, 1.12, 1.44),
    "Gas carrier": (0.85, 0.95, 1.06, 1.25),
    "Oil tanker": (0.82, 0.93, 1.08, 1.28),
    "Chemical tanker": (0.82, 0.93, 1.08, 1.28),
    "Container ship": (0.83, 0.94, 1.07, 1.19),
    "General cargo ship": (0.83, 0.94, 1.06, 1.19),
    "Refrigerated cargo carrier": (0.78, 0.91, 1.07, 1.20),
    "Combination carrier": (0.87, 0.96, 1.06, 1.14),
    "LNG carrier_large": (0.89, 0.98, 1.06, 1.13),
    "LNG carrier": (0.78, 0.92, 1.10, 1.37),
}
# MEPC.338(76) reduction factor Z (%) relative to 2019; earlier years use 0 (reference)
Z = {2019: 0, 2020: 1, 2021: 2, 2022: 3, 2023: 5, 2024: 7, 2025: 9, 2026: 11}
CII_TYPES = ["Bulk carrier", "Gas carrier", "Oil tanker", "Chemical tanker", "Container ship",
             "General cargo ship", "Refrigerated cargo carrier", "Combination carrier", "LNG carrier"]


def _bounds_key(t: str, dwt: float) -> str:
    if t == "Gas carrier" and dwt >= 65_000:
        return "Gas carrier_large"
    if t == "LNG carrier" and dwt >= 100_000:
        return "LNG carrier_large"
    return t


def cii_rating(ship_type: str, dwt: float, attained: float, year: int = 2023) -> str | None:
    ref = cii_reference(ship_type, dwt)
    if not np.isfinite(ref) or not np.isfinite(attained):
        return None
    req = ref * (1 - Z.get(year, 0) / 100)
    r = attained / req
    d = BOUNDS[_bounds_key(ship_type, dwt)]
    return "ABCDE"[int(np.searchsorted(d, r, side="right"))]


def add_cii(p: pd.DataFrame) -> pd.DataFrame:
    p = p.copy()
    ok = p["type_fixed"].isin(CII_TYPES) & p["dwt"].gt(0)
    p["cii_ratio"] = np.nan
    p.loc[ok, "cii_ratio"] = [
        a / (cii_reference(t, w) * (1 - Z.get(min(max(y, 2019), 2026), 0) / 100))
        for t, w, a, y in zip(p.loc[ok, "type_fixed"], p.loc[ok, "dwt"], p.loc[ok, "aer"], p.loc[ok, "year"])
    ]
    p["cii_rating"] = None
    p.loc[ok, "cii_rating"] = [
        cii_rating(t, w, a, min(max(y, 2019), 2026))
        for t, w, a, y in zip(p.loc[ok, "type_fixed"], p.loc[ok, "dwt"], p.loc[ok, "aer"], p.loc[ok, "year"])
    ]
    return p


# ----------------------------------------------------------------------------
# Two-way fixed effects by alternating projections
# ----------------------------------------------------------------------------
def _demean(df: pd.DataFrame, cols: list[str], fes: list[str], tol=1e-10, maxit=500) -> pd.DataFrame:
    x = df[cols].astype(float).copy()
    for _ in range(maxit):
        prev = x.values.copy()
        for fe in fes:
            x = x - x.groupby(df[fe]).transform("mean")
        if np.max(np.abs(x.values - prev)) < tol:
            break
    return x


def fe_ols(df: pd.DataFrame, y: str, xs: list[str], fes: list[str], cluster: str) -> pd.DataFrame:
    d = df.dropna(subset=[y] + xs).copy()
    # singletons in any FE carry no information
    for fe in fes:
        d = d[d.groupby(fe)[y].transform("size") > 1]
    z = _demean(d, [y] + xs, fes)
    Y, X = z[y].values, z[xs].values
    XtX_inv = np.linalg.pinv(X.T @ X)
    b = XtX_inv @ X.T @ Y
    e = Y - X @ b
    # cluster-robust (CR1)
    scores = pd.DataFrame(X * e[:, None]).groupby(d[cluster].values).sum().values
    meat = scores.T @ scores
    n, k, ng = len(Y), len(xs), scores.shape[0]
    adj = ng / (ng - 1) * (n - 1) / (n - k)
    V = adj * XtX_inv @ meat @ XtX_inv
    se = np.sqrt(np.diag(V))
    return pd.DataFrame({"coef": b, "se": se, "ci_lo": b - 1.96 * se, "ci_hi": b + 1.96 * se,
                         "n_obs": n, "n_ships": ng}, index=xs)


def event_study(p: pd.DataFrame, y: str, exposure: str, base_year: int, years: list[int],
                fes=("imo", "type_year")) -> pd.DataFrame:
    d = p[p["year"].isin(years)].copy()
    d["type_year"] = d["type_group"] + "_" + d["year"].astype(str)
    xs = []
    for t in years:
        if t == base_year:
            continue
        c = f"x_{t}"
        d[c] = (d["year"] == t) * d[exposure]
        xs.append(c)
    r = fe_ols(d, y, xs, list(fes), "imo")
    r["year"] = [int(c.split("_")[1]) for c in r.index]
    base = pd.DataFrame({"coef": [0.0], "se": [0.0], "ci_lo": [0.0], "ci_hi": [0.0],
                         "n_obs": [r["n_obs"].iloc[0]], "n_ships": [r["n_ships"].iloc[0]],
                         "year": [base_year]}, index=[f"x_{base_year}"])
    return pd.concat([r, base]).sort_values("year")
