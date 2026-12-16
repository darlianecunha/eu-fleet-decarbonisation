# Did the fleet calling at EU ports really decarbonise? 2018 to 2025

A reproducible decomposition of the carbon intensity of the ships that report to the EU MRV system, built from eight years of public EMSA data (about 108 000 ship-years and 26 000 ships).

**Question.** Between 2018 and 2025 the CO₂ emitted per unit of transport capacity fell. Did individual ships become cleaner, or did the fleet simply change: bigger ships, other ship types, newer ships replacing older ones? And did the IMO Carbon Intensity Indicator (2023), the EU Emissions Trading System for shipping (2024) and FuelEU Maritime (2025) leave a visible mark?

> **Status: working paper code (v0.1, December 2026).** Results are estimates from public data with known gaps. Read [Limitations](#limitations) before quoting a number.

## Key findings

| | Finding |
|---|---|
| **Headline** | Fleet intensity fell **14.4 %**, from 8.45 to 7.23 g CO₂ per dwt-n mile (capacity-based AER, ships with an observed deadweight, 81 % to 99 % of published CO₂ each year). |
| **Composition or real change?** | **Both, in similar measure.** About **42 %** of the fall comes from ships becoming more fuel-efficient on their own (within-ship), about **36 %** from the type and size mix (mainly a shift towards larger ships inside each type), about **15 %** from fleet turnover (entrants minus exiters) and **6 %** from activity moving towards the cleaner ships among those that stayed. |
| **Fuel switching** | The carbon content of the fuel burnt barely moved: it explains **under 2 %** of the fall. The share of fuel that looks like LNG rose from 3.6 % to 9.0 %, but MRV data cannot see most biofuel. |
| **Speed** | Average distance per hour at sea *rose* from 11.0 to 11.7 knots, so the fall is not a slow-steaming story. Within ships, the year effects show a decline of about **6 %** by 2025, little changed (5.5 %) after controlling for that ratio. |
| **CII (2023)** | No clear differential response. Ships rated D or E (proxy) in 2019 to 2020 improved faster *before* 2023, which is mean reversion; after 2023 the gap narrows by only about 1 % (borderline significant). |
| **EU ETS (2024)** | Ships with a higher EU-regulated share of emissions improved by 2 % to 3 % more per unit of exposure in 2024 to 2025, but pre-trends are not flat and the 2024 Red Sea diversions hit the less exposed, long-haul ships. Suggestive, not conclusive. |
| **FuelEU (2025)** | No change in the carbon factor of fuel by exposure in 2025. This is consistent with compliance in the first year coming from biofuel and pooling, which the MRV publication does not reveal (see [FuelEU pooling](#fueleu-pooling-the-first-compliance-year)). |

![Fleet index](outputs/figures/fig1_fleet_index.png)
![Decomposition](outputs/figures/fig2_decomposition.png)

## Decomposition, 2018 to 2025

Change in fleet intensity (g CO₂ per dwt-n mile), chained year-on-year. Main specification: core regulatory scope, ships with an observed deadweight, groups are ship type × size quintile.

| Component | Main | Long difference 2018 vs 2025 | With imputed DWT |
|---|---:|---:|---:|
| Type and size mix | −0.44 | −0.47 | −0.13 |
| Within-ship fuel efficiency | −0.51 | −0.58 | −0.47 |
| Within-ship fuel carbon factor | −0.02 | +0.00 | −0.02 |
| Reallocation among stayers | −0.07 | −0.05 | −0.05 |
| Entrants | −0.42 | −0.28 | −0.46 |
| Exiters | +0.24 | +0.16 | +0.32 |
| **Total** | **−1.22 (−14.4 %)** | **−1.22** | **−0.81 (−10.2 %)** |

All components add up exactly to the total (checked in `tests/`). With groups defined by ship type only, the mix effect falls to −0.12, so most of the "structure" effect is ships getting larger within their type, not a change in the type mix. With intensity measured per n mile instead of per dwt-n mile (no capacity data needed), fleet intensity falls 7.1 % and most of it is within-ship; the gap between the two measures is precisely the capacity growth.

Exiters carry a positive sign because, on average, ships that left the EU trades in a given year were *less* carbon-intensive than those that stayed. This probably reflects redeployment of ships to other regions rather than scrapping, which the data cannot separate.

![By type](outputs/figures/fig3_by_type.png)

Gas and LNG carriers show the largest fall (−37 %), driven by new, large LNG carriers with dual-fuel engines entering the fleet. Bulk carriers and tankers change least in relative terms.

## Policy event studies

![Event studies](outputs/figures/fig4_event_studies.png)

Each panel plots coefficients of an exposure measure interacted with year dummies, with ship fixed effects and type-by-year fixed effects (so the Red Sea shock to container shipping is absorbed by type), and standard errors clustered by ship.

- **CII.** Exposure: proxy rating D or E averaged over 2019 and 2020 (attained AER on EU-related voyages against the MEPC.353(78) reference line, reduction factors of MEPC.338(76), boundaries of MEPC.354(78)). The large positive pre-period coefficients are mean reversion, the classic trap of selecting ships on a noisy past outcome.
- **EU ETS.** Exposure: the share of a ship's CO₂ covered by EU rules in 2021 and 2022 (intra-EU and at berth 100 %, voyages to or from the EU 50 %). Outcomes: ln AER, ln CO₂ per tonne of fuel, ln distance per hour at sea.
- **FuelEU.** Same exposure; outcome ln CO₂ per tonne of fuel, base year 2024.

### Identification

These designs compare ships with more and less exposure. They are informative about *differential* responses only and cannot recover the effect common to all ships. Exposure is not random: ships with a high EU share are smaller, trade short-sea and are more often ro-pax and general cargo. The type-by-year effects absorb shocks by type but not within-type differences in routes.

## FuelEU pooling: the first compliance year

A companion project, *fueleu-pooling-market*, estimates each ship's 2025 FuelEU balance from the same MRV publication. In summary (main specification): 12 246 ships in scope, energy-weighted intensity of the fossil fuels visible in MRV **90.6 g CO₂e/MJ** against a limit of **89.34**, gross ship-level deficit **2.24 Mt CO₂e** and surplus **0.72 Mt**. After companies net internally, the surplus visible in MRV (fossil LNG and LPG) covers only about **24 %** of the remaining deficit; the rest must have come from biofuel that the publication does not show.

Read together with this decomposition, the message is consistent: between 2018 and 2025 the fleet got cleaner per unit of capacity mostly through bigger and more efficient ships, not through cleaner fuel. FuelEU is the first instrument that rewards fuel switching directly, and in 2025 that switch happened largely outside the MRV data, through biofuel blending and pooling.

## Method in brief

1. **Data.** EU MRV *Publication of information* (EMSA THETIS-MRV) for reporting years 2018 to 2025, full and partial emission reports. Reports are summed to one row per ship and year.
2. **Distance and activity.** Distance = total CO₂ ÷ reported CO₂ per n mile. Activity = deadweight × distance. Intensity = CO₂ ÷ activity (the AER).
3. **Deadweight.** From a compiled IMO-to-DWT table, completed with DWT from port-call records. Ships without an observed DWT (13 % of CO₂ in 2025, up to 19 % in 2018) are excluded from the main run; a sensitivity imputes their DWT from CO₂ per n mile and speed within type.
4. **Scope.** Offshore ships (in MRV from 2024) and small general cargo ships (from 2025) are excluded, so that the scope is the same in every year.
5. **Cleaning.** Distance of at least 500 n mile, distance per hour at sea between 2 and 30 knots, CO₂ per tonne of fuel between 1.0 and 3.3, and the 0.5 % tails of intensity within each type trimmed.
6. **Decomposition.** Three exact layers: additive LMDI-I for type × size mix; within each group, a survivor, entry and exit split in the spirit of Melitz and Polanec (2015), with the survivor term split by midpoint weights into within-ship change and reallocation; and the within-ship term split into fuel per dwt-n mile and CO₂ per tonne of fuel. Year-on-year results are chained.
7. **Speed channel.** Two-way fixed-effects regression of ln AER on year dummies, with and without ln(distance ÷ time at sea).
8. **Event studies.** See above. Estimated by alternating projections with clustered standard errors (`src/fleetdecarb/policy.py`).

## Limitations

- **MRV sees EU-related voyages only.** Intensities are for voyages to, from and between EU ports, not global annual operation, so the CII ratings here are a proxy.
- **Capacity is deadweight for every type.** Passenger, ro-pax and vehicle carriers are measured by gross tonnage in the CII; here they are on a DWT basis, which matters for their levels but less for their changes.
- **Coverage is better for ships active in 2024**, because the main DWT table was built from the 2024 publication. Ships that left before 2024 are under-represented, which probably understates the exit term.
- **"Speed" is distance divided by time at sea**, which includes drifting and waiting at sea. It is an operational utilisation index, not sailing speed.
- **Biofuel is largely invisible.** Zero-rated biofuel lowers reported CO₂ per tonne of fuel only partly and only from 2024; most fuel switching is therefore not measured.
- **2024 is unusual.** Red Sea diversions lengthened Asia–Europe voyages and raised speeds, which shows up as a large mix effect in 2023 to 2024.
- **Ship age** is available for about half of ship-years and is reported descriptively only.

## Reproduce

```bash
pip install -r requirements.txt
cp config/paths.example.json config/paths.json   # then point it at your files
python scripts/build_panel.py
python scripts/run_analysis.py
python scripts/make_figures.py
python -m pytest -q tests
```

The EMSA workbooks are free to download from [THETIS-MRV](https://mrv.emsa.europa.eu/#public/emission-report). The IMO-to-DWT table is not distributed with this repository; any table with the columns `IMO` and `DWT` works.

## Data policy

This repository contains code and aggregated results only. No ship-level panel, IMO number, ship name or company is published. Every table in `outputs/public/` is aggregated by year, ship type or size class, and cells with fewer than ten ships are suppressed.

## References

- European Union. Regulation (EU) 2015/757 (MRV), as amended by Regulation (EU) 2023/957; Regulation (EU) 2023/1805 (FuelEU Maritime); Directive 2003/87/EC as amended by Directive (EU) 2023/959 (EU ETS).
- IMO. Resolutions MEPC.338(76), MEPC.353(78) and MEPC.354(78) on the CII reduction factors, reference lines and rating.
- Ang, B. W. (2015). LMDI decomposition approach: a guide for implementation. *Energy Policy*, 86, 233–238.
- Melitz, M. J., and Polanec, S. (2015). Dynamic Olley-Pakes productivity decomposition with entry and exit. *RAND Journal of Economics*, 46(2), 362–375.

## Licence

Code: MIT. Aggregated results: CC BY 4.0. EU MRV data © European Maritime Safety Agency.
