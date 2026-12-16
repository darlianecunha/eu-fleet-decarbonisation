"""Step 1: read the MRV publications 2018-2025 and build the ship-year panel.

Output (local only, not versioned): data/processed/panel.pkl
"""
import pathlib
import sys
import warnings

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
warnings.filterwarnings("ignore", category=UserWarning)

from fleetdecarb import load, panel, policy  # noqa: E402


def main():
    paths = load.load_paths()
    rep = load.read_all(paths)
    dwt = load.read_dwt(paths["dwt"])
    supp = load.read_dwt(paths["dwt_supplement"]) if paths.get("dwt_supplement") else None
    by = load.read_build_year(paths.get("build_year"))
    p = panel.build_panel(rep, dwt, by, supp)
    p = policy.add_cii(p)
    out = ROOT / "data" / "processed" / "panel.pkl"
    p.to_pickle(out)
    print(f"panel: {len(p):,} ship-years, {p['imo'].nunique():,} ships -> {out}")
    print(p.groupby("year")["dwt_source"].value_counts().unstack().fillna(0).astype(int))


if __name__ == "__main__":
    main()
