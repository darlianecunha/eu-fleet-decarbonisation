import pathlib
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from fleetdecarb.decompose import decompose_pair, dynamic_within, COMPONENTS  # noqa: E402
from fleetdecarb.policy import cii_reference, cii_rating  # noqa: E402


def _fake(seed, n=300, drop=0.1, year=0):
    rng = np.random.default_rng(seed)
    d = pd.DataFrame({
        "imo": [f"{9000000 + i}" for i in range(n)],
        "group": rng.choice(["A|Q1", "A|Q2", "B|Q1"], n),
        "work_dwtnm": rng.lognormal(20, 1, n),
        "fuel_t": 0.0,
    })
    d["fuel_t"] = d["work_dwtnm"] * rng.lognormal(np.log(2.7e-6), 0.3, n)
    d["co2_t"] = d["fuel_t"] * rng.uniform(2.75, 3.2, n)
    keep = rng.random(n) > drop
    return d[keep].reset_index(drop=True)


def test_decomposition_is_exact():
    d0, d1 = _fake(1), _fake(2)
    d1["group"] = d1["imo"].map(dict(zip(d0["imo"], d0["group"]))).fillna(d1["group"])
    r = decompose_pair(d0, d1)
    parts = sum(r[k] for k in COMPONENTS)
    assert abs(parts - r["total"]) < 1e-9
    assert abs(r["unmatched"]) < 1e-6 * abs(r["I0"])


def test_within_split_is_exact():
    d0, d1 = _fake(3, drop=0.2), _fake(4, drop=0.2)
    r = dynamic_within(d0, d1)
    lhs = r["I1"] - r["I0"]
    rhs = r["within"] + r["realloc"] + r["entry"] + r["exit"]
    assert abs(lhs - rhs) < 1e-9
    assert abs(r["within"] - r["within_fuel_eff"] - r["within_carbon"]) < 1e-9


def test_cii_reference_bulk():
    # MEPC.353(78): bulk carrier, a = 4745, c = 0.622, capacity = dwt below 279 000
    assert abs(cii_reference("Bulk carrier", 50_000) - 4745 * 50_000 ** -0.622) < 1e-9
    assert cii_reference("Bulk carrier", 300_000) == cii_reference("Bulk carrier", 279_000)


def test_cii_rating_bands():
    ref = cii_reference("Oil tanker", 100_000)
    req = ref * (1 - 0.05)
    assert cii_rating("Oil tanker", 100_000, req * 0.80) == "A"
    assert cii_rating("Oil tanker", 100_000, req * 1.00) == "C"
    assert cii_rating("Oil tanker", 100_000, req * 1.40) == "E"
