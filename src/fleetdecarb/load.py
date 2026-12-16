"""Read the EU MRV 'Publication of information' workbooks (EMSA THETIS-MRV).

EMSA renames and reorders columns between publication years, so each field is
looked up through a list of candidate labels. Every report (full or partial)
becomes one row; ships with several reports in a year are aggregated later.
"""
from __future__ import annotations

import json
import pathlib

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[2]

# field -> candidate labels, first match wins
FIELDS: dict[str, list[str]] = {
    "imo": ["IMO Number"],
    "ship_type": ["Ship type"],
    "period": ["Reporting Period"],
    "tech_eff": ["Technical efficiency"],
    "fuel_t": ["Total fuel consumption [m tonnes]"],
    "co2_t": ["Total CO₂ emissions [m tonnes]"],
    "co2_intra": ["CO₂ emissions from all voyages between ports under a MS jurisdiction [m tonnes]"],
    "co2_out": ["CO₂ emissions from all voyages which departed from ports under a MS jurisdiction [m tonnes]"],
    "co2_in": ["CO₂ emissions from all voyages to ports under a MS jurisdiction [m tonnes]"],
    "co2_berth": ["CO₂ emissions which occurred within ports under a MS jurisdiction at berth [m tonnes]"],
    "ch4_t": ["Total CH₄ emissions [m tonnes]"],
    "n2o_t": ["Total N₂O emissions [m tonnes]"],
    "time_sea_h": [
        "Annual Total time spent at sea [hours]",
        "Annual Time spent at sea [hours]",
        "Time spent at sea [hours]",
        "Total time spent at sea [hours]",
    ],
    "co2_per_nm": [
        "Annual average CO₂ emissions per distance [kg CO₂ / n mile]",
        "CO₂ emissions per distance [kg CO₂ / n mile]",
    ],
    "fuel_per_nm": [
        "Annual average Fuel consumption per distance [kg / n mile]",
        "Fuel consumption per distance [kg / n mile]",
    ],
}
OPTIONAL = {"ch4_t", "n2o_t", "tech_eff", "fuel_per_nm"}
NUMERIC = [
    "fuel_t", "co2_t", "co2_intra", "co2_out", "co2_in", "co2_berth",
    "ch4_t", "n2o_t", "time_sea_h", "co2_per_nm", "fuel_per_nm",
]


def load_paths(path: str | pathlib.Path | None = None) -> dict:
    p = pathlib.Path(path) if path else ROOT / "config" / "paths.json"
    if not p.exists():
        raise FileNotFoundError(f"{p} not found: copy config/paths.example.json to config/paths.json")
    return json.loads(p.read_text())


def _pick(columns: pd.Index, candidates: list[str]) -> str | None:
    for c in candidates:
        if c in columns:
            return c
    return None


def read_publication(path: str | pathlib.Path, year: int) -> pd.DataFrame:
    """One row per emission report, tidy column names."""
    xl = pd.ExcelFile(path)
    frames = []
    for sheet in xl.sheet_names:
        raw = pd.read_excel(xl, sheet_name=sheet, header=2, dtype=str)
        out = pd.DataFrame(index=raw.index)
        for field, cands in FIELDS.items():
            col = _pick(raw.columns, cands)
            if col is None:
                if field in OPTIONAL:
                    out[field] = np.nan
                    continue
                raise KeyError(f"{path} [{sheet}]: no column for {field}")
            out[field] = raw[col]
        out["report_kind"] = "partial" if "partial" in sheet.lower() else "full"
        frames.append(out)
    df = pd.concat(frames, ignore_index=True)
    df["imo"] = df["imo"].astype(str).str.strip()
    df = df[df["imo"].str.fullmatch(r"\d{7}")].copy()
    for c in NUMERIC:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["year"] = year
    return df


def read_all(paths: dict, cache: pathlib.Path | None = None) -> pd.DataFrame:
    """Stack every publication year; cache the result as a pickle."""
    cache = cache or ROOT / "data" / "processed" / "mrv_reports.pkl"
    if cache.exists():
        return pd.read_pickle(cache)
    frames = [read_publication(p, int(y)) for y, p in sorted(paths["mrv"].items())]
    df = pd.concat(frames, ignore_index=True)
    cache.parent.mkdir(parents=True, exist_ok=True)
    df.to_pickle(cache)
    return df


def read_dwt(path: str | pathlib.Path) -> pd.Series:
    """IMO -> deadweight (t). Accepts the consolidated workbook or a CSV with IMO, DWT."""
    path = pathlib.Path(path)
    if path.suffix == ".csv":
        d = pd.read_csv(path, dtype={"IMO": str})
    else:
        d = pd.read_excel(path, sheet_name=0, dtype={"IMO": str})
    d["IMO"] = d["IMO"].astype(str).str.strip()
    d["DWT"] = pd.to_numeric(d["DWT"], errors="coerce")
    d = d[d["IMO"].str.fullmatch(r"\d{7}") & (d["DWT"] > 0)]
    return d.drop_duplicates("IMO").set_index("IMO")["DWT"]


def read_build_year(path: str | pathlib.Path | None) -> pd.Series:
    if not path or not pathlib.Path(path).exists():
        return pd.Series(dtype=float)
    d = pd.read_csv(path, dtype={"imo": str})
    d["ano_construcao"] = pd.to_numeric(d["ano_construcao"], errors="coerce")
    d = d.dropna(subset=["ano_construcao"])
    return d.drop_duplicates("imo").set_index("imo")["ano_construcao"]
