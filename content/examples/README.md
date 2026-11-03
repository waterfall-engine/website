# Examples

One file for each thing a user sets out to do, in the order of the REMIC API User's Guide. Each runs on its own and prints what the guide shows:

    REMIC_HOME=/path/to/home python3 examples/03_cashflows.py

From this repository: `REMIC_DEALS_DB=../harness/dealdb/deals.db REMIC_HOME=../gemini/data`.

| Example | Guide | What it shows |
| --- | --- | --- |
| `01_lookup.py` | 3, 4, 5.1 | A CUSIP to its deal, groups and classes; attributes and methods; summaries and pages; the state month |
| `02_collateral.py` | 5.2, 6 | The pools behind a group and the loans behind them (size, LTV, DTI, FICO, purpose, occupancy, geography, delinquency, in figures and in words); subgroups; a re-REMIC's look-through; the collateral components a speed is set on; measured, cohort and own-pool speeds |
| `03_cashflows.py` | 7, 8 | One class's cashflows: the call, the printout, the columns, the rows and CSV; what the settlement date does; a floater; an accrual class; a group's collateral cashflows |
| `04_prepay_models.py` | 7 | A prepayment model as a function of each pool; the disclosures in a model; a multifamily group; the speed forms; `Speeds` by hand; the checks; an exchange class across groups; a re-REMIC's keys |
| `05_indices.py` | 9, 5.3 | A class's coupon rule; every `index=` form and how the result reports it; today's levels; LIBOR fallbacks; ARM pools resetting on an index path; a re-REMIC's held coupons; a Ginnie formula |
| `06_price_yield.py` | 10 | Price from yield, yield from price, discount margin; a yield table across speeds; effective duration |
| `07_scenarios.py` | 7 | Many scenarios on one class: per-group speeds, a model; a list of scenarios; Monte Carlo paths one at a time; many paths in one call (`cashflows(..., paths=remic.Paths(...))`): the user's own paths, a model reading them, ARM pools resetting on a named path, a model written for one path at a time (`remic.per_path`), each path checked against a one-path call |
| `08_structure.py` | 11, 12, 13 | A re-REMIC tree, holders and leaves; validation against the decrement tables; the waterfall as text and as data; a class's role |
| `09_oas.py` | 7, 10, 15 | A Monte Carlo OAS on 300 paths: your rate paths and prepayment model, every path's cashflows in one call, discounting along each path, the option-adjusted spread, the option cost against the average path, effective duration and convexity from shifted paths, and the engine's time per path |
| `cli_tour.sh` | 14, App. A | The same from the command line, and `statedb status` |
| `deal_page.py` | 14 | A small app: the deal page or class page for a CUSIP or deal id, `--json` for the summary |

Figures in the comments are as of state month 202609. Your own figures move with each monthly update; every output prints its state month.

`check.py` runs every example and compares its output with `expected/` (`--update` rewrites those files). The guide's printed figures are refreshed from the expected files, so a difference reported by `check.py` is a difference the guide needs.
