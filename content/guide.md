# REMIC API User's Guide

Nov 2, 2026 · Waterfall Engine

**Contents**

1. [What this package is for](#mq53r41gqhn.36559)
2. [Installation](#mq53r41gqhn.36587)
3. [Concepts](#mq53r41gqhn.36603)
4. [Quick start](#mq53r41gqhn.36615)
5. [Deals, groups and classes](#mq53r41gqhn.36630)
   - [5.1 Finding a deal and its classes](#mq53r41gqhn.136819)
   - [5.2 Collateral and pools](#mq53r41gqhn.136854)
   - [5.3 Adjustable-rate collateral](#mq53r41gqhn.136879)
6. [Current state and speeds](#mq53r41gqhn.36659)
7. [Cashflow projections](#mq53r41gqhn.36687)
8. [Payment dates and accrual](#mq53r41gqhn.36711)
9. [Floating-rate classes and indices](#mq53r41gqhn.36740)
10. [Price and yield](#mq53r41gqhn.36777)
11. [Re-REMIC trees](#mq53r41gqhn.36797)
12. [Validation summaries](#mq53r41gqhn.36816)
13. [Waterfall logic](#mq53r41gqhn.36841)
14. [Command line](#mq53r41gqhn.36861)
15. [Performance](#mq53r41gqhn.199466)
16. [Approximations and scope](#mq53r41gqhn.36878)

Appendix: [A. Monthly updates](#mq53r41gqhn.123890)

## 1. What this package is for

An agency CMO is hard to analyze from the outside. The rules that pay each class sit in a long prospectus supplement, and the current balances come from monthly factor files. The `remic` package turns both into Python objects you can query and run.

It covers the REMIC deals of Fannie Mae, Freddie Mac and Ginnie Mae, including re-REMICs. With it you can:

- **Look up any class by CUSIP** and see its deal, group, coupon terms and current balance.
- **Read how a deal pays.** Each group's payment rules come as a structure and in plain English, and re-REMIC holdings show as a tree down to the underlying classes.
- **Project cashflows** for any class under your own prepayment speeds and index paths, dated to the deal's payment schedule.
- **Run your model on the loans.** Where the agencies publish loan-level files, a pool is projected as its rep lines: its loans grouped by rate, credit, loan size, age and remaining term, so a prepayment model that reads those attributes runs on them directly, at a fraction of the cost of running every loan.
- **Run hundreds of scenarios.** Monte Carlo with your own rate paths and your own model in one call: `cashflows(..., paths=remic.Paths(...))` takes paths of any kind under any names, calls your model once per pool for all of them, and runs every path of a group together, fixed-rate and ARM pools alike, for all three agencies, compiled in C, at well under a millisecond to about three milliseconds per path for a group of hundreds of pools, each path identical to a one-path call (section 15).
- **Price a class**: yield from price or price from yield, discount margins, durations and yield tables.
- **Check the model** against each deal's published weighted average life tables, group by group.

Everything runs on your machine from local databases. A monthly update refreshes current balances and factors (Appendix A).

## 2. Installation

To be written.

## 3. Concepts

Everything starts from a CUSIP or an agency-qualified deal id. The API reads three local databases and computes the rest on your machine.

**Identifiers.** A deal id always carries its agency: `FNM:2019-053`, `GNM:2024-051`, `FRE:4452`. A bare series such as `2026-001` is never guessed, because Fannie and Ginnie both use it. A CUSIP finds its deal, class and group directly.

**The three databases.**

| Database | What it holds | Who builds it |
| --- | --- | --- |
| Deal database (`deals.db`) | Each deal as issued: groups, classes, collateral, held certificates, exchange combinations, notional references, coupon rules | Shipped by us |
| State database (`state.db`) | Current balances and factors per class; each listed pool's balance, factor, WAC, WAM, WALA and loan count, month by month; group, pool and cohort speeds | Built on your machine from the agencies' monthly factor files |
| Model layer (`model.db`) | Validation summaries and the waterfall structures | Shipped by us |

**Groups and the re-REMIC tree.** A deal is split into groups, each paid from its own collateral. A re-REMIC group holds classes of other deals instead of loans, and those deals may hold classes of others in turn. Followed down, the holdings form a tree: the group you start from is the top group, the groups whose collateral is loans are its leaf groups, and a leaf's level counts the held classes between them, one down for a class of a deal held directly, two down for one held through it, and so on.

**Current means the state month.** Balances, factors and speeds are as of the latest factor month in your state database for that deal. Projections start from that month: the balance after its distribution is the starting balance, and period 1 pays in the following month. Periods count from the state month, so a buyer settling two months later gets period 3 as the first row, as in the printouts of section 7.

**Results are plain data.** Summaries are dictionaries ready for JSON; cashflow rows carry real dates; nothing is printed unless you ask for a page.

## 4. Quick start

A typical session goes from a CUSIP to dated cashflows and a yield in a few calls.

```python
import numpy as np
import remic

k = remic.cusip("3136BWZ66")                 # the class behind a CUSIP: Fannie Mae 2025-060 BP, a 5% PAC

cf = k.cashflows(settle_date="2026-11-02", speed={"cpr": 8})

cf.dates()                     # payment dates, on the deal's agency calendar
cf.principal()                 # principal paid each date, in dollars
cf.interest()                  # interest paid
cf.cash()                      # interest + principal
cf.principal(per=100)          # any column per $100 of face at settlement

print(cf)                      # the rows as a table; cf.to_text(per=100)
cf.wal()                       # weighted average life, years from settlement
cf.price_yield(price=100.5)    # yield, durations, on the same settlement and speed

MORTGAGE_RATE = 7.0                             # today's 30-year mortgage rate, percent
AGENCY = {"FNM": 1.0, "FRE": 1.0, "GNM": 1.2}   # Fannie Mae and Freddie Mac pools alike; Ginnie Mae about 20% faster

def my_model(p):               # your prepayment model: called on every pool, returns its speed
    incentive = p["wac_now"] - MORTGAGE_RATE                              # the pool's rate less what its borrowers could refinance into
    level = np.interp(incentive, [-0.5, 0, 1, 2], [7.5, 12.5, 25, 40])    # S-curve: CPR 50 bp out of the money, at the money, 100 and 200 bp in
    age = (p["wala_now"] or 0) + np.arange(1, 361)                        # loan age in each projected month
    aging = np.interp(age, [0, 12, 60, 120], [0, 1, 1, 0.5])              # seasoning: ramps in over 12 months, full to 60, fades to half by 120
    return {"cpr": level * aging * AGENCY.get(p["pool_agency"], 1.0)}     # a CPR vector: month 1 is the next payment

cf = k.cashflows(settle_date="2026-11-02", speed=my_model)   # WAL 5.14 years (5.89 at a flat 8%)
```

The model is a stand-in with the usual parts: a piecewise S-curve in each pool's refinancing incentive against a 7% mortgage rate, an aging curve that ramps in over the first year and fades after the fifth, and an agency factor, Ginnie Mae pools paying 20% faster than Fannie Mae's and Freddie Mac's. Every pool gets its own CPR vector. BP's pools carry 6.8 to 6.9% rates, a little out of the money at 7%, so they start near 11% CPR and slow as they age. Section 7 covers what a model is given and what it may return. Each step is covered below. A floating-rate class runs at today's index levels unless you give your own, as shown in section 9. The package reads its databases lazily, so the first call on a deal takes a moment and later calls are fast.

## 5. Deals, groups and classes

### 5.1 Finding a deal and its classes

Two ways in, one for each identifier. `remic.cusip()` returns the `Class` behind a CUSIP; a class knows its deal, `k.deal`. `remic.deal()` returns the `Deal` behind an agency-qualified deal id. To read what a CUSIP names without loading anything, `remic.lookup()` returns a `CusipRef`.

```python
k = remic.cusip("3136B5K95")       # the Class: Fannie Mae 2019-053 FA
d = k.deal                         # its Deal
d = remic.deal("FNM:2019-053")     # the same Deal, by id

ref = remic.lookup("3136B5K95")    # what the CUSIP names, without loading the deal
if ref is None:
    ...                            # the CUSIP is not in the deal database
ref.deal_id, ref.class_name, ref.group   # ('FNM:2019-053', 'FA', '1')
```

`cusip()` and `deal()` raise `KeyError` for an identifier the deal database does not have, and `ValueError` for text not shaped like one. `lookup()` returns `None` for an unknown CUSIP, so a list of CUSIPs can be screened without catching errors, and raises `ValueError` for text not shaped like a CUSIP. A CUSIP that is found always has its deal, so the ref's `load()` and `load_class()` need no second check.

**Navigating a deal.** The `Deal`, its groups and its classes are objects. Facts about them are attributes; anything that needs a lookup or a computation is a method, and every method returns plain data.

```python
d = remic.deal("FNM:2025-060")
d.name, d.closing_date, d.original_balance, d.is_reremic
# ('Fannie Mae 2025-060', '2025-07-31', 1112954369.0, True)

d.groups
# [Group(FNM:2025-060 G1), Group(FNM:2025-060 G2), ..., Group(FNM:2025-060 G9)]

g = d.group(1)
g.classes
# [Class(FNM:2025-060 A), Class(FNM:2025-060 FA), Class(FNM:2025-060 SA), Class(FNM:2025-060 V),
#  Class(FNM:2025-060 Z), Class(FNM:2025-060 R), Class(FNM:2025-060 AT)]
g.original_balance, g.collateral_balance, g.collateral_kind
# (105000000.0, 105000000.0, 'loans')

k = d.cls("BP")                    # or d.cusip("3136BWZ66")
k.name, k.cusip, k.coupon, k.principal_type, k.interest_type, k.original_balance, k.final_distribution
# ('BP', '3136BWZ66', 5.0, 'PAC', 'FIX', 17252000.0, '2053-11')
k.group
# Group(FNM:2025-060 G2)

d.state_as_of(), d.current_balance()
# ('202609', 890673827.09)
```

**Group numbers and subgroups.** Groups are numbered 1, 2, 3 and so on, in every agency's deals. A letter after the number, such as 2A or 2B, names a subgroup: a split of one group's collateral, not a group of its own. The classes belong to the group, and the group's payment rules say which classes each subgroup's principal pays. The subgroup's loans are described by `collateral().subgroups()`; `d.group("2A")` raises `KeyError`.

```python
g = remic.deal("GNM:2024-003").group(6)
g.classes                       # [Class(GNM:2024-003 C), Class(GNM:2024-003 CY), Class(GNM:2024-003 D), Class(GNM:2024-003 DY), Class(GNM:2024-003 ID)]
g.collateral().subgroups()
# [{'subgroup': '6A', 'balance': 14133436.0, 'wac': 6.611, 'wam': 359, 'wala': 0, 'pass_through_rate': None},
#  {'subgroup': '6B', 'balance': 100000000.0, 'wac': 6.567, 'wam': 355, 'wala': 3, 'pass_through_rate': None}]
```

An exchange class made from one group's classes carries that group. A class with no single group has `k.group` `None`: an exchange class made from classes in several groups, a class the agencies label MULTIPLE, and a residual class, the residual interest in the whole trust, whichever group the agency files it under. A cashflow call never needs the group: the engine finds the collateral behind every class itself, and "Which collateral is behind a class" in section 7 shows how to see it yourself.

The methods by object:

| Object | Method | Returns |
| --- | --- | --- |
| module | `cusip(cusip)`, `deal(deal_id)` | The `Class` a CUSIP names (its deal is `k.deal`), or the `Deal` behind an agency-qualified id; `KeyError` when the deal database does not have the identifier |
| module | `lookup(cusip)` | What a CUSIP names, read without loading: a `CusipRef` with deal id, agency, series, class name, kind and group, or `None` for an unknown CUSIP. `to_dict()` gives a plain dict; `also` lists other deals printing the same CUSIP; its `load()` and `load_class()` load the `Deal` and the `Class`. |
| `Deal` | `id`, `name`, `agency`, `series`, `closing_date`, `vintage`, `original_balance`, `is_reremic` | Attributes, as issued |
| `Deal` | `groups`, `group(n)`, `classes`, `cls(name)`, `cusip(c)` | Its numbered groups and its classes |
| `Deal` | `summary()`, `page()` | All of it as a dict, or as a text page |
| `Deal` | `current_balance()`, `state_as_of()` | Total current balance; its latest factor month |
| `Group` | `number`, `original_balance`, `collateral_balance`, `collateral_kind` | Attributes, as issued; `collateral_kind` is `loans` (pools or a loan schedule), `underlying` (a re-REMIC group), `mixed`, or `None` when nothing is on file |
| `Group` | `classes`, `collateral()`, `underlying()`, `assets()` | Its classes; the collateral object (below); held certificates as rows; the prospectus's asset lines |
| `Group` | `state()`, `summary()` | Current balance and speed basis; everything as a dict |
| `Class` | `name`, `cusip`, `kind`, `coupon`, `principal_type`, `interest_type`, `original_balance`, `is_notional`, `is_accrual`, `final_distribution` | Attributes, as issued; `kind` is `regular`, `exchange` or `residual` |
| `Class` | `group`, `group_number`, `groups()`, `spans_groups`, `collateral_components()` | Its group (`None` for a class with no single group: one made from, or paying on, classes in several groups); the groups it draws on; the collateral components behind them, the keys a speed can be set on |
| `Class` | `state()`, `history()` | Latest factor row; factor and balance by month |
| `Class` | `exchanges()`, `components()`, `notional_refs()` | Exchange combinations; components; what a notional class follows |
| `Class` | `payment_terms()`, `rate_terms()`, `rate(index)` | Pay day and accrual rule; coupon rule; coupon at an index value |
| `Class` | `summary()`, `page()` | Everything as a dict, or a text page |

### 5.2 Collateral and pools

**Group collateral.** This is where to look at the pools behind a group. `group.collateral()` returns one object holding everything disclosed about the pools behind the group, at issuance and now. The example is a Fannie Mae group backed by 25 pools in three subgroups.

```python
d = remic.deal("FNM:2021-011")
col = d.group(2).collateral()
print(col)
```

```text
Fannie Mae 2021-011 Group 2 collateral: loans (UMBS 30-year 3%)   78,181,931.36 at issuance (2021-02-26)
  at issuance   WAC 3.776%  WAM 325 months  WALA 29 months  original term 360   [the prospectus's assumed characteristics]
  types         agency FNM 89%, FRE 11%; program UMBS 100%; term 30 100%; fixed 100%; loans conventional 100%   [pools, 100% of the balance on file]
  subgroup 2A         20,197,755.03  WAC 3.816%  WAM 315  WALA 38
  subgroup 2B         23,728,916.71  WAC 3.589%  WAM 301  WALA 51
  subgroup 2C         34,255,259.62  WAC 3.881%  WAM 347  WALA 8
  current (202609)  balance 33,053,318.66  factor 0.4228  WAC 3.808%  WAM 260  WALA 88   [25 of 25 listed pools on file, 100% of the listed balance]
  loans (202610)  649,879 loans in 25 pools  avg loan 219,972  LTV 76  DTI 36  FICO 743  TPO 45%  buyouts 0.01%/month   [pools, 100% of the balance on file]
                  servicers SCR 88%; SCR - Mirror 11%; Multiple 1%
  mix (202610)    purchase 48%, rate/term refi 27%, cash-out refi 25%; owner-occupied 89%, investor 7.1%, second home 3.8%; single-family 63%, PUD 28%, condo 8.1%
                  first-time buyers 22%; retail 55%, correspondent 36%, broker 8.6%; with MI 13%; 30 or more days delinquent 1.3%; 2-4 units 1.7%
                  CA 10%, TX 10%, FL 8.0%; originated 2020 63%, 2016 19%, 2017 12%   [pools, 100% of the balance on file]
  25 listed pool(s): first 5
    pool     cusip               balance     WAC     PT  WAM WALA  issued        loans  avg loan  LTV FICO
    BM5024   3140J9SN2     14,955,308.03   3.817   3.00  315   38  2018-11      20,489   277,167   75  761
    MA3143   31418CP57         73,997.93   3.780   3.00  311   42  2017-08         432   268,044   76  764
    MA3147   31418CP99        122,701.73   3.781   3.00  311   42  2017-09         757   287,810   75  763
    ZM5257   3131XYZW2        405,220.85   3.780   3.00  311   38  2018-10          77   289,506   84  761
    ZM6901   3131Y1U24         93,169.62   4.048   3.00  318   35  2018-10          25   260,520   77  741
```

The group-level figures are attributes of the object:

| Element | Meaning |
| --- | --- |
| `kind` | `loans`, `underlying` (a re-REMIC group), `mixed`, or `None` when nothing is on file |
| `program` | The program in words, from the pools on file (`UMBS 30-year 6%`, `Supers 30-year 6%`, `Ginnie Mae II ARM`, `Gold PC 30-year 4%`; two programs are named together, `Ginnie Mae I and II 30-year`), else the prospectus's asset line |
| `agency` | The agency whose pools back the group: `FNM`, `FRE` or `GNM`, or the agencies joined by `+` when a UMBS group holds both (`FRE+FNM`); `None` without pools on file |
| `types()` | The collateral by type, as balance-weighted shares: agency, program, term, rate type, pool type, issue type, loan type and features, with the coverage (below) |
| `balance`, `issue_date` | Collateral balance at issuance, and the deal's issue date |
| `wac`, `wam`, `wala`, `original_term` | Balance-weighted mortgage rate in percent; remaining term, loan age and original term in months, at issuance |
| `pass_through_rate` | The pools' security coupon, where the prospectus states one for the group |
| `io_months` | The loans' interest-only period, where there is one |
| `is_arm`, `arm` | Adjustable-rate collateral, with its index, margin, lifetime cap and floor and next adjustment date |
| `source` | Where the issuance figures come from |
| `subgroups()` | The weighted characteristics per subgroup |
| `pools()` | Every pool, with the fields below |
| `current()` | The collateral now: balance, factor, WAC, WAM, WALA, and the `basis` of those figures |
| `attributes()` | The loans behind the group: loan count and size, LTV, DTI, FICO, third-party origination, servicers, involuntary removals and the pools' flags, the pool files added up balance-weighted (below) |
| `mix()` | Purpose, occupancy, property type, channel, first-time buyers, mortgage insurance, delinquency, state, origination year and quartiles, from the supplemental files, in the agencies' codes (below) |
| `pool_speeds()`, `speeds_by(field)` | Each pool's own CPRs beside its attributes, and the speeds by attribute band: which pools pay fast and what they look like (section 6) |
| `loans()` | A Ginnie Mae multifamily group's loans, each with its pool's record in the multifamily file (below) |
| `components()` | The collateral components: the pieces the engine runs and sets speeds on (below) |
| `underlying()`, `look_through()` | A re-REMIC group's held certificates, and its collateral through the tree |
| `summary()` | All of it as a dict |

**By type.** `types()` adds the pools up by what they are, each weighted by its current balance in the group, and `agency` names the issuer of the pools: two when a UMBS group holds Fannie Mae and Freddie Mac pools, as 716 Fannie Mae and 1,056 Freddie Mac groups do. The pool types are the agencies' own words: Ginnie Mae's pool-type codes, Freddie Mac's prefix guide and Fannie Mae's Pool Prefix Glossary, all 219 prefixes. The program comes from the pools' own records, so a Ginnie Mae II group of multiple-issuer pools reads as FHA and VA loans in those shares, and a Fannie Mae group backed by a Freddie Mac Supers says so. For a re-REMIC group the walk goes through the held certificates to the leaf groups' pools (`basis` `look-through`).

```python
col = remic.deal("GNM:2024-003").group(6).collateral()
col.program, col.agency
# ('Ginnie Mae II 30-year 6%', 'GNM')
col.types()
# {'agency': {'GNM': 1.0}, 'program': {'Ginnie Mae II': 1.0}, 'term': {'30': 1.0}, 'rate_type': {'fixed': 1.0},
#  'pool_type': {'single-family level payment': 1.0}, 'issue_type': {'multiple issuer': 1.0},
#  'loan_type': {'FHA': 0.7332, 'VA': 0.2563, 'RD': 0.0094, 'Section 184': 0.0011}, 'features': {},
#  'coverage': 1.0, 'basis': 'pools', 'as_of': '202609'}

remic.deal("FNM:2021-011").group(2).collateral().types()["agency"]   # {'FNM': 0.8923, 'FRE': 0.1077}: a UMBS group
```

**Each pool.** `col.pools()` returns one dict per pool. Issuance figures come from the prospectus's or the agency's pool list; the agency fields and the security coupon come from the pool's own record in the monthly pool files; the `_now` figures are the pool's own for the latest month. On the page, each pool's row ends with its loan count, average loan, LTV and FICO from that record.

```python
p = col.pools()[0]
```

| Field | Example | Meaning |
| --- | --- | --- |
| `key` | `FNM:2021-011/2/pool:BM5024` | The pool's key for speeds |
| `pool_id`, `cusip` | `BM5024`, `3140J9SN2` | Pool number and CUSIP |
| `subgroup` | `2A` | The subgroup the pool backs |
| `pool_agency`, `prefix`, `product` | `FNM`, `CL`, `30` | Issuing agency, pool prefix, product (term in years, or `ARM`) |
| `program`, `pool_type`, `issue_type` | `UMBS`, `Conventional Long-Term, Level-Payment Mortgages; Single-Family; maturing or due in 30 years or less`, `None` | What kind of pool it is, in words: the program (`UMBS`, `Supers`, `MBS`, `Gold PC`, `Gold Giant`, `Ginnie Mae I`, `Ginnie Mae II`; Megas and Multifamily MBS for older Fannie Mae pools), the agency's own pool type, and a Ginnie Mae pool's issue type (`Ginnie Mae I`, `custom`, `multiple issuer`) |
| `term`, `rate_type`, `arm_type`, `features` | `30`, `fixed`, `None`, `[]` | Original term in years; `fixed` or `ARM`; an ARM's shape (`5-year hybrid ARM, CMT`); what sets the pool apart, the same words for every agency: `FHA/VA`, `high balance`, `high LTV 105-125`, `high LTV >125`, `relocation`, `re-performing`, `extended term`, `buydown`, `manufactured housing`, `modified`, `interest-only`, `prepayment penalty`, ... |
| `pass_through_rate` | `3.0` | The pool's security coupon |
| `original_term`, `issue_date` | `360`, `2018-11` | Original loan term in months; pool issue month |
| `balance`, `wac`, `wam`, `wala` | `14,955,308.03`, `3.817`, `315`, `38` | In the group at the deal's issuance |
| `balance_now`, `wac_now`, `wam_now`, `wala_now` | `3,733,968`, `3.802`, `242`, `105` | Now, from the pool files (the balance is the pool's share of the group's; see below) |
| `paid_off` | `False` | True when the pool is gone by the deal's latest payment month: its last pool-file record has factor 0, it dropped out of its agency's files, it is in no file while the group's other pools are, or its stated term has run out. Its balance\_now is 0 and basis is 'paid off' or 'matured'. The engine does not run it and components() leaves it out; a Speeds key naming it is accepted and has no effect. |
| `as_of`, `basis` | `202609`, `pools` | The month, and `pools` (pool files) or `aged` (issuance terms aged) |
| `is_arm`, `arm_index_code` | `False`, `None` | Adjustable-rate pool, and the agency's index code |
| `own_terms`, `source` | `True`, the pools the prospectus lists | Whether the pool's issuance terms are its own or its subgroup's |
| `attributes` | `{'fico': 761.0, 'ltv': 75.0, ...}` | What the agency discloses about the pool in its latest pool file; `None` when the pool is not in your pool files |
| `mix` | `{'purpose': {'P': 67.91, ...}, ...}` | The pool's mix from the agency's supplemental file; `None` without it |
| `multifamily` | `{'pool_type': 'PN', 'premium_end': '2029-11-01', ...}` | A Ginnie Mae multifamily pool's record in the multifamily pool file |

**Where the current figures come from.** `current()` and each pool's `_now` fields name their `basis`. `pools` means the pool is in your pool factor files: its WAC, WAM and WALA are its own for the month, the terms the engine projects it from, and `balance_now` is its share of the group's current balance, in proportion to its listed balance times its current factor. That share is exact for a pool issued at the deal's closing; a pool already seasoned then has a factor counted from its own issue, so the split between seasoned and newer pools is an estimate. `aged` means the pool is not in your files: its issuance terms move by the months since. `look-through` means a re-REMIC group read through its held certificates. `engine`, on a collateral component (section 7), means the figures are the engine's sizing of the pool: where the pool files' balances add up to the group, each subgroup is sized from them, else from the circular's assumed rows aged to the state month, and the pools of a subgroup share it by listed balance times factor; a held class is sized at the share of it the circular gives times its current balance in your class factor files, and the group's other rows share what the classes leave. A component's `balance` can therefore differ from the same pool's `balance_now` (Fannie Mae 2021-011 group 2: BM5024 is 3,733,968 in `pools()` and 6,364,633 as a component). The current balance of a group is always its class balance from the state database.

**The loans behind the group.** The `loans` and `mix` lines of the page come from two methods that add the pools up, each pool weighted by its current balance in the group. `attributes()` works from the pool files: loans and average loan size, LTV, CLTV, DTI and FICO (balance-weighted over the pools that fill each field), the third-party origination share, the servicers' shares, the month's involuntary removals (delinquent loans bought out) as a percentage of the pools' balance, and the share of the balance in interest-only, prepayment-penalty, step-rate, green or social pools. `mix()` works from the supplemental files: purpose, occupancy, property type, channel, first-time buyers, mortgage insurance, delinquency, state, origination year and the quartiles, in the agencies' own codes; `remic.pooltypes.mix_label()` puts a code into words and `mix_summary()` writes the page's line. Both carry `coverage`, the share of the group's balance the files cover, and `as_of`, the latest file month among the pools (Freddie Mac publishes before Fannie Mae, so a UMBS group can read a month ahead of its `current()` line). For a re-REMIC group both look through to the leaf groups' pools, weighted by this group's share of them (`basis` is `look-through`). A conventional group and a government group side by side, Fannie Mae 2021-011 group 2 and Ginnie Mae 2024-003 group 6, as of the October 2026 files:

|  | Fannie Mae 2021-011 group 2 | Ginnie Mae 2024-003 group 6 |
| --- | --- | --- |
| Program | UMBS 30-year 3%; Fannie Mae 89%, Freddie Mac 11% | Ginnie Mae II 30-year 6%; multiple-issuer pools |
| Loans in the pools | 649,879 in 25 pools | 33,899 in 4 pools |
| Average loan | 219,972 | 338,262 |
| LTV, CLTV, DTI | 76, 76, 36 | 94, 94, 46 |
| FICO | 743 | 702 |
| Third-party origination | 45% | not disclosed |
| Involuntary removals this month | 0.01% of the pools' balance | not disclosed (`removal_upb` in the mix) |
| Servicers | SCR 88% (Supers), SCR - Mirror 11% | multiple issuers |
| Loan type | conventional; with MI 13% | FHA 73%, VA 26%, RD 1% |
| Purpose | purchase 48%, rate/term refi 27%, cash-out refi 25% | purchase 86%, refinance 13% (cash-out 12%) |
| Occupancy and property | owner-occupied 89%, investor 7%; single-family 63%, PUD 28%, condo 8% | not in Ginnie Mae's file |
| First-time buyers | 22% | 60% |
| Channel | retail 55%, correspondent 36%, broker 9% | correspondent 42%, retail 37%, broker 21% |
| Delinquent 30 or more days | 1.3% | 12% (90 or more days 5.8%); FHA partial claims 4.5% |
| Buydowns, down-payment assistance | not disclosed for these pools | 2.7%, 2.7% |
| Top states | CA 10%, TX 10%, FL 8% | FL 12%, CA 12%, TX 10% |
| Originated | 2020 63%, 2016 19%, 2017 12% | 2023 91%, 2024 9% |
| Medians: loan, FICO, LTV, DTI | 227,837; 745; 79; 37 | 365,269; 698; 98; 47 |

```python
a = col.attributes()                 # Fannie Mae 2021-011 group 2
{x: a[x] for x in ("loan_count", "avg_loan_amount", "ltv", "cltv", "dti", "fico", "tpo_pct", "invol_pct", "coverage", "as_of")}
# {'loan_count': 649879, 'avg_loan_amount': 219972, 'ltv': 75.93, 'cltv': 76.05, 'dti': 35.64, 'fico': 743, 'tpo_pct': 44.87, 'invol_pct': 0.011, 'coverage': 1.0, 'as_of': '202610'}
a["servicers"]                       # {'SCR': 0.885, 'SCR - Mirror': 0.1077, 'Multiple': 0.0073}
m = col.mix()
m["purpose"], m["occupancy"]         # {'P': 47.65, 'N': 27.0, 'C': 25.34}, {'P': 89.16, 'I': 7.06, 'S': 3.78}   % of the balance, in the agency's codes
100 - m["delinquency"]["0"]          # 1.3, the share 30 or more days delinquent
m["quartiles"]                       # {'loan_amount': 227837.484, 'fico': 744.987, 'ltv': 79.293, 'dti': 36.708, 'age': 88.77, ...}   balance-weighted medians
remic.pooltypes.mix_label("FNM", "purpose", "N")    # 'rate/term refi'
remic.pooltypes.mix_summary("FNM", m)[0]            # 'purchase 48%, rate/term refi 27%, cash-out refi 25%'
```

**Pool attributes.** `p["attributes"]` holds what the agency's monthly pool file says about the pool, only the fields it fills, with the month in `as_of`. Fannie Mae 2021-011 group 2's pool BM5024 in September 2026: `{'net_coupon': 3.0, 'loan_count': 20489, 'wa_loan_amount': 303751.49, 'avg_loan_amount': 277166.82, 'ltv': 75.0, 'cltv': 75.0, 'dti': 36.0, 'fico': 761.0, 'tpo_pct': 53.34, 'invol_upb': 160726.94, 'invol_count': 4, 'interest_only': 0, 'prepay_penalty': 0, 'pay_delay': 55, 'servicer': 'SCR', ...}`.

- Fannie Mae and Freddie Mac pools: loan sizes (`wa_loan_amount`, `avg_loan_amount`), `ltv`, `cltv`, `dti`, `fico`, third-party origination share `tpo_pct`, `servicer` and `seller` (`SCR` for a Super), the month's involuntary removals (`invol_upb`, `invol_count`: delinquent loans bought out, which the pool's speed counts with its payoffs), `interest_only`, `prepay_penalty`, `pay_delay`, step-rate terms, and for modified or re-performing pools the origination figures (`orig_ltv`, `orig_fico`, ...), `eltv` and `updated_fico`.
- Ginnie Mae pools: the issuer (`servicer`, `servicer_id`; `9999` for a multiple-issuer pool), `issue_type` (`X` Ginnie I, `C` custom, `M` multiple issuer), loan sizes, `ltv`, `cltv`, `dti`, `fico`, the ARM gross margin `gross_margin`, and the pre-modification terms of extended-term pools.

A pool that has paid off keeps the attributes of the last month it was on file; `as_of` says which.

**Pool mix.** With the agencies' monthly supplemental files in your updates folder, each pool's `p["mix"]` gives how its balance splits, `{value: % of the pool's balance}`, in the agency's own codes (`remic.pooltypes.mix_label()` puts a code into words), and its quartiles. `col.mix()` adds the group's pools up, each weighted by its current balance in the group and each stratification normalized over the pools that report it (a modified pool's record has orig\_occupancy and no occupancy, so occupancy still adds to 100 over the rest); coverage\_by gives the share of the balance reporting each stratification, and for modification\_program that is the modified share itself. With `coverage` the share of that balance the files cover:

```python
m = remic.deal("GNM:2024-051").group(3).collateral().mix()
m["state"]              # {'NY': 100.0}
m["purpose"]            # {'1': 92.38, '2': 7.62}         1 purchase, 2 refinance
m["first_time_buyer"]   # {'Y': 80.67, 'N': 11.71, '9': 7.62}
m["delinquency"]        # {'1': 5.79, '3': 5.63, '2': 0.89}  months delinquent
m["quartiles"]          # {'fico': 692.4, 'loan_amount': 594441.6, 'ltv': 97.5, ...}   balance-weighted medians
```

- Fannie Mae and Freddie Mac: `delinquency` (0 current, 1 = 30–59 days, 2 = 60–89, ...), `purpose` (P purchase, C cash-out refinance, N no-cash-out refinance, R refinance, M modified), `occupancy` (P, S second home, I investor), `property_type`, `channel` (R retail, B broker, C correspondent), `state`, `servicer`, `first_time_buyer`, `units` (dwelling units in the property, 1 to 4), `mi`, `origination_year`, `buydown`.
- Ginnie Mae: `loan_type` (F FHA, V VA, R RD, N Section 184), `purpose` (1 purchase, 2 refinance, 3 and 4 modification, 5 re-performing), `refinance` (1 not streamlined, 2 cash-out, 3 streamline), `channel` (1 broker, 2 correspondent, 3 retail), `state`, `delinquency`, `first_time_buyer`, `down_payment_assistance`, `upfront_mip` and `annual_mip` (basis points), `buydown`, `issuer` (a multiple-issuer pool's issuers), `partial_claims`, `repooled`, `reperforming`, and the month's removals by type in dollars (`removal_upb`: 1 payoff, 2 delinquent loan bought out, 3 foreclosure, 4 loss mitigation, 5 substitution, 6 other).
- `9` (or `99`) is the agencies' not-available code. Only the latest supplemental file of each agency is read, and only for pools a deal holds.

**Multifamily loans.** A Ginnie Mae multifamily group's `col.loans()` lists its loans from the prospectus's schedule (pool number, balance, rate, FHA program, lockout and penalty dates) with each pool's record in Ginnie Mae's multifamily pool file under `now`: current balance and factor, rate, months delinquent, whether it was liquidated this month and why, lockout and prepayment-premium end dates, the premium schedule as Ginnie Mae prints it (`'10,9,8,7,6,5,4,3,2,1,0'`), property state and the number of apartment units, FHA section, and the steps of a non-level payment schedule. A multifamily pool that a deal lists by CUSIP carries the same record as `p["multifamily"]` in `pools()`.

**Every disclosed field.** The three tables below list every field a pool can carry from the agencies' files. Your prepayment model reads the same fields (section 7). A field the agency leaves blank, or fills with a not-available code, is left out, so read with `.get()`: `(p["attributes"] or {}).get("fico")`.

`p["attributes"]`, from the monthly pool files:

| Field | Fannie Mae, Freddie Mac | Ginnie Mae | Meaning |
| --- | --- | --- | --- |
| `as_of` | yes | yes | The month of the pool file read |
| `net_coupon`, `issuance_upb`, `maturity` | yes | yes | Security coupon (%), original pool balance ($), maturity month |
| `loan_count` | yes | yes | Loans in the pool now |
| `wa_loan_amount`, `avg_loan_amount` | yes | yes | Current loan size, weighted average and simple average ($) |
| `ltv`, `cltv`, `dti`, `fico` | yes | yes | Weighted averages at origination, ratios in %; `cltv` and `dti` are often blank on older pools |
| `vs4` | recent pools |  | Weighted average VantageScore 4.0 |
| `servicer` | yes | yes | Servicer name (`Multiple` for several); for Ginnie Mae, the issuer |
| `seller` | yes |  | Seller name |
| `servicer_id`, `issue_type` |  | yes | Issuer number (9999 for a multiple-issuer pool); `X` Ginnie I, `C` custom, `M` multiple issuer |
| `pay_delay`, `status` | yes |  | Payment delay in days; `A` active, `P` paid off, `C` collapsed, `D` dissolved |
| `tpo_pct` | yes |  | Share of balance from third-party origination (broker and correspondent), % |
| `invol_upb`, `invol_count` | yes |  | The month's involuntary removals: delinquent loans bought out, which count in the pool's speed |
| `interest_only`, `months_to_amort` | yes |  | 1 for a pool of interest-only loans; months until they amortize |
| `prepay_penalty` | yes |  | 1 when loans carry a prepayment penalty |
| `step_freq`, `step_next_date`, `step_months_to_next`, `step_cap_up` | step-rate pools |  | Modified step-rate loans: months between steps, next step month, months to it, rate cap |
| `orig_ltv`, `orig_cltv`, `orig_dti`, `orig_fico`, `wa_orig_loan_amount`, `avg_orig_loan_amount`, `orig_tpo_pct`, `eltv`, `updated_fico` | modified and re-performing pools |  | The loans' figures at first origination, the issuer's estimated current LTV, and an updated FICO |
| `gross_margin` |  | ARM pools | Weighted average gross margin |
| `premod_age_diff`, `premod_opb` |  | extended-term modified pools | Pre-modification loan age difference (months) and original balance |
| `green`, `social`, `mission_density` | yes | `social` only | 1 for a green or social bond; the mission density score (0 to about 2.5) |
| `description`, `subtype` | yes |  | The security description's family (`FNMS`, `FNAR`; `FGPC` Gold 45-day, `FEPC` 55-day, `FMAR` ARM) and an ARM's plan code |
| `resecuritizable`, `reduced_servicing`, `convertible`, `pay_adj_months` | yes |  | 1 when eligible for resecuritization; 1 for reduced minimum servicing; 1 for a convertible ARM; months between an ARM's payment adjustments |
| `mission_share`, `updated_vs4` | yes |  | Mission criteria share (%); updated VantageScore 4.0 |
| `wac_issuance`, `warm_issuance`, `wala_issuance`, `waolt_issuance` |  | pools issued from August 2026 | The pool's WAC, remaining term, loan age and original term at issuance |

In the September 2026 files, `fico` is filled for 96% of Fannie Mae and Freddie Mac pools and 86% of Ginnie Mae pools; `cltv` and `dti` for 63% to 87%.

`p["mix"]`, from the supplemental files, each `{code: % of the pool's balance}`:

| Name | Fannie Mae, Freddie Mac codes | Ginnie Mae codes |
| --- | --- | --- |
| `delinquency` | months behind: `0` current, `1` 30–59 days, `2` 60–89, ... | delinquent loans only: `1` one month, `2` two, `3` three or more |
| `purpose` | `P` purchase, `C` cash-out refinance, `N` no-cash-out refinance, `R` refinance, `M` modified | `1` purchase, `2` refinance, `3` and `4` modification, `5` re-performing |
| `refinance` |  | `1` not streamlined, `2` cash-out, `3` streamline |
| `loan_type` |  | `F` FHA, `V` VA, `R` RD, `N` Section 184 |
| `occupancy` | `P` primary, `S` second home, `I` investor |  |
| `property_type` | `SF` single-family, `PU` PUD, `CO` condo, `CP` co-op, `MH` manufactured |  |
| `units` | dwelling units in the property: `1` to `4` | dwelling units in the property: `1` to `4` |
| `channel` | `R` retail, `B` broker, `C` correspondent, `T` third party, unspecified | `1` broker, `2` correspondent, `3` retail |
| `first_time_buyer` | `Y`, `N` | `Y`, `N` |
| `state` | two-letter state | two-letter state |
| `origination_year` | year | year |
| `servicer` | servicer names |  |
| `issuer` |  | a multiple-issuer pool's issuers |
| `mi` | `WithMI`, `NoMI` |  |
| `buydown` | `MT`, `SE`, `O` buydown types, `7` not applicable | loan type and buydown: `F/1` FHA with a buydown, `F/2` without |
| `down_payment_assistance` |  | `Y`, `N` |
| `upfront_mip`, `annual_mip` |  | FHA insurance premium in basis points (`055` = 0.55%) |
| `partial_claims`, `repooled`, `reperforming` |  | `Y`: loans with an FHA partial claim, re-pooled from another pool, re-performing |
| `loan_type_purpose`, `loan_type_delinquency` |  | `F/2` loan type with purpose; `F/1` loan type with months delinquent |
| `msa`, `pre_modification`, `low_mod_income_area`, `low_mod_borrower_income`, `rural`, `ami`, `opportunity_zone` |  | MSA code; pre-modification; the mission fields, `Y`, `N` |
| `government_insured` | `FH` FHA, `VA` VA, `RH` Rural Housing, `IH` Section 184; the rest of the pool is conventional |  |
| `next_rate_adjustment`, `io_first_payment` | an ARM pool's next adjustment month, `2026-10`; the month interest-only loans start paying principal, `082012` |  |
| `borrowers`, `seller`, `mi_cancellation` | number of borrowers; seller names; `Y`, `N` |  |
| `origination_channel`, `orig_purpose`, `orig_occupancy` | at origination, for modified and re-performing pools: the codes of `channel`, `purpose` and `occupancy` |  |
| `modification_program`, `modification_type`, `modification_count` | `H` HAMP, `R` regular, `S` standard, `T` streamlined, `O` other; `R` rate, `T` term, `B` rate and term, `C` capitalization, `F` rate, term and forbearance; the number of modifications |  |
| `removal_upb` |  | the month's removals in dollars: `1` payoff, `2` delinquent buyout, `3` foreclosure, `4` loss mitigation, `5` substitution, `6` other |
| `quartiles` | `MIN`, `25`, `MED`, `75`, `MAX` of `loan_amount`, `rate`, `net_rate`, `term`, `rem_term`, `age`, `ltv`, `cltv`, `dti`, `fico` | the same, with `gross_margin` and without `net_rate` |

`p["mix"]["as_of"]` is the month of the file.

Multifamily, from Ginnie Mae's multifamily pool file:

| Where | Fields |
| --- | --- |
| `p["multifamily"]`, a loan's `now` | `as_of`, `cusip`, `pool_id`, `pool_type`, `issuer`, `upb`, `factor`, `rate`, `security_rate`, `dq30_upb`, `dq60_upb`, `dq90_upb`, `months_delinquent`, `liquidated`, `removal_reason`, `lockout_end`, `premium_end`, `penalty`, `prepayment_terms`, `non_level`, `non_level_terms`, `pi_amount`, `maturity`, `state`, `units`, `fha_section`, `insurance_type`, `green`, `affordable` |
| A loan in `col.loans()` | `pool_id`, `balance`, `rate`, `pass_through_rate`, `fee_rate`, `original_term`, `remaining_term`, `issue_date`, `maturity`, `fha_program`, `io_period`, `monthly_pi`, `penalty_code`, `penalty_end`, `remaining_lockout`, `remaining_penalty`, `security_type`, from the prospectus schedule; `now` |

**Walking the pools by subgroup.**

```python
for sg in col.subgroups():
    pools = [p for p in col.pools() if p["subgroup"] == sg["subgroup"]]
    print(f"{sg['subgroup']}: {len(pools)} pools, {sum(p['balance_now'] for p in pools):,.0f} now")
    for p in pools:
        print(f"   {p['pool_id']:8} {p['pass_through_rate']:.2f}%  WAC {p['wac_now']:.3f}  "
              f"WAM {p['wam_now']}  WALA {p['wala_now']}  {p['balance_now']:>13,.0f}")
```

```text
2A: 10 pools, 4,981,164 now
   BM5024   3.00%  WAC 3.802  WAM 242  WALA 105      3,733,968
   MA3143   3.00%  WAC 3.750  WAM 237  WALA 109         18,324
   ...
2B: 13 pools, 6,358,952 now
   AL9859   3.00%  WAC 3.569  WAM 229  WALA 118      3,672,489
   AS7800   3.00%  WAC 3.735  WAM 225  WALA 122          4,535
   ...
2C: 2 pools, 21,713,202 now
   FM4719   3.00%  WAC 3.880  WAM 273  WALA 75     18,277,072
   FM5231   3.00%  WAC 3.861  WAM 276  WALA 75      3,436,130
```

**A re-REMIC.** A re-REMIC is a deal whose collateral is classes of earlier deals rather than pools: the trust buys part or all of a class (Fannie Mae 2024-020 group 2 holds four, from 44.9% to 100% of each) and passes what that class pays through its own payment rules. The held class is paid in turn by its own deal's group, which may itself hold classes of other deals, so a re-REMIC group's pools sit one or more levels down, here one to three. The engine follows every branch: from the group to each held class, to the group that pays it in the other deal, through that deal's own rules, down to the groups backed by pools, the leaf groups. Each leaf pool arrives tagged for the top group it feeds, with its `level` (how many held classes down it sits) and its `share` of the top group (the share of each held class along the way, times the pool's weight in its leaf group). `print(rc)` shows the held certificates and the look-through to the leaf groups; `components()` returns the pools themselves. You set a speed on each pool, and the engine runs each pool at its speed and rolls its cashflows up through the classes held at each level to the class you ask for, each deal's rules deciding what its held class pays. The prepayment model of section 4 works unchanged: passed as the speed, it is called on each of these pools too (K: 4.84 years under my\_model, 3.85 at a flat 8%). Section 11 shows the tree itself, holding by holding.

```python
k = remic.cusip("3136BRWW3")                     # Fannie Mae 2024-020 K
rc = k.group.collateral()
print(rc)
```

```text
Fannie Mae 2024-020 Group 2 collateral: underlying (underlying certificates)   37,824,903.96 at issuance (2024-04-30)
  types         agency FRE 66%, FNM 34%; program Gold PC 62%, MBS 19%, Supers 15%; term 30 81%, 40 19%; fixed 100%; loans conventional 100%; features re-performing 19%, modified 19%   [look-through, 100% of the balance on file]
  current (202609)  balance 29,269,454.71  factor 0.7738  WAC 5.021%  WAM 185  WALA 185   [through the held certificates to their collateral]
  loans (202610)  88,767 loans in 184 pools  avg loan 214,425  LTV 91  CLTV 99  DTI 40  FICO 718  TPO 13%   [look-through, 100% of the balance on file]
                  servicers Multiple 61%; SCR 19%; WELLS FARGO BANK, NATIONAL ASSOCIATION 8%; NEW RESIDENTIAL MORTGAGE LLC 3% and 14 more
  mix (202610)    rate/term refi 62%, modified 19%, purchase 12%, cash-out refi 7.2%; owner-occupied 87%, investor 11%, second home 2.5%
                  single-family 76%, PUD 15%, condo 8.5%; first-time buyers 7.5%; retail 87%, correspondent 7.0%, broker 6.3%; with MI 5.9%
                  30 or more days delinquent 3.6%; 2-4 units 8.4%; modified 19%; CA 17%, NY 8.9%, FL 5.9%; originated 2011 49%, 2013 16%, 2003 12%   [look-through, 100% of the balance on file]
  holds 4 certificate(s):
    FNM:2020-034 K     3136BAJC9   68.6% of the class  at issue 6,386,311.01  now 4,399,145.00  WAC 5.046% WAM 231 WALA 119
    FNM:2022-076 GA    3136BPKW0   49.1% of the class  at issue 8,222,285.20  now 5,628,916.31  WAC 4.039% WAM 347 WALA 120
    FRE:4286 ET    3137B6SS1   44.9% of the class  at issue 5,047,372.40  now 4,068,970.43  WAC 5.023% WAM 104 WALA 246
    FRE:5333 B     3137HALF1  100.0% of the class  at issue 18,168,935.35  now 15,060,392.58  WAC 5.377% WAM 192 WALA 154
  look-through (202610): WAC 5.021%  WAM 185  WALA 185   over 100% of the group, 11 leaf group(s)
     28.3%  FRE:4016 G8  Gold PC 30-year 5%  WAC 5.358% WAM 163 WALA 185  (pools, 3 down)
     23.9%  FRE:4030 G7  Gold PC and Gold Giant 30-year 5%  WAC 5.389% WAM 161 WALA 184  (pools, 3 down)
     19.0%  FNM:2022-076 G5  MBS 40-year 3.5%  WAC 4.038% WAM 316 WALA 149  (pools, 1 down)
     14.8%  FNM:2019-021 G3  Supers 30-year 4.5%  WAC 5.041% WAM 201 WALA 148  (pools, 2 down)
     ...
```

```python
comps = rc.components()                                # 185 pools
from collections import defaultdict
by_leaf = defaultdict(list)
for u in comps:
    by_leaf[(u["deal_id"], u["group"], u["level"])].append(u)
for (deal, grp, level), us in by_leaf.items():
    print(f"{level} down  {deal} G{grp}: {len(us)} pools, {sum(u['share'] for u in us):.1%} of the group")
```

```text
3 down  FRE:4016 G8: 22 pools, 28.3% of the group
3 down  FRE:4030 G7: 21 pools, 23.9% of the group
1 down  FNM:2022-076 G5: 2 pools, 19.0% of the group
2 down  FNM:2019-021 G3: 1 pools, 14.8% of the group
2 down  FRE:3566 G1: 21 pools, 7.0% of the group
...
```

A component carries the same fields as a pool from `pools()`, plus where it sits: `{'key': 'FNM:2024-020/2>FRE:4016/8/pool:A93706', 'pool_key': 'FRE:4016/8/pool:A93706', 'deal_id': 'FRE:4016', 'group': '8', 'pool_id': 'A93706', 'cusip': '312942DK8', 'level': 3, 'share': 0.0109, 'balance_now': 612246.15, 'wac_now': 5.42, 'wam_now': 162, 'wala_now': 192, 'program': 'Gold PC 30-year 5%', 'basis': 'engine', ...}`. The `key` is the pool tagged for the top group, `FNM:2024-020/2`; `pool_key` is the pool's own key.

```python
sp = remic.Speeds(**{u["key"]: my_model(u) for u in comps})
cf = k.cashflows(settle_date="2026-11-02", speed=sp)      # K: WAL 4.84 years, unretired 0
```

The same checks hold: every pool at 8% gives exactly the group at 8%, and putting only the Freddie Mac pools at 25% shortens K from 3.47 to 2.29 years. Because the keys carry the top group, a speed set for this group's pools moves only this group's classes: in the same deal, group 1's pools at 25% shorten class GA from 3.70 to 1.78 years and leave K exactly where it was. A tagged key for a whole leaf group, such as `"FNM:2024-020/2>FRE:4016/8"`, covers all of that group's pools at once. A pool's own key without the tag, `"FRE:4016/8/pool:A93706"`, also works and applies wherever the pool appears; where both are set, the tagged key wins.

On the command line, `python3 -m remic collateral KEY` prints the collateral for a CUSIP's group or every group of a deal, `--json` gives the dict, and `python3 -m remic components KEY` lists the collateral components.

### 5.3 Adjustable-rate collateral

**Adjustable-rate collateral.** An ARM group adds a line with the index, margin, caps and next adjustment date (`col.arm`), and each ARM pool is flagged with its product and the agency's index code and carries its reset terms (below).

```python
a = remic.deal("GNM:2014-069")
ac = a.group(5).collateral()
print(ac)
```

```text
Ginnie Mae 2014-069 Group 5 collateral: loans (Ginnie Mae II)   104,785,743.92 at issuance (2014-05-30)
  at issuance   WAC 2.499%  WAM 223 months  WALA 137 months  original term 360   [the prospectus's assumed characteristics]
  ARM           index 1-year CMT  margin 1.500%  lifetime cap 11.000%  floor 1.500%  next adjustment October 1, 2014
  current (202608)  balance 7,206,185.86  factor 0.0688  WAC 5.949%  WAM 98  WALA 262   [330 of 541 listed pools on file, 85% of the listed balance; 5,709 loans in those pools]
  541 listed pool(s): first 3
    pool     cusip               balance     WAC     PT  WAM WALA  issued
    008006   36202J3P1          6,979.50   2.154   1.62   97  263  1992-07-01
    008008   36202J3R7          4,073.03   2.524   2.00   96  263  1992-07-01
    008022   36202J4F2         36,771.04   2.175   1.62   97  263  1992-07-01
```

One ARM pool: `{'key': 'GNM:2014-069/5/pool:080736', 'pool_agency': 'GNM', 'prefix': 'AR', 'product': 'ARM', 'is_arm': True, 'pass_through_rate': 1.625, 'issue_date': '2003-09-01', 'balance': 895346.5, 'wac': 2.311, 'wam': 231, 'wala': 129, 'balance_now': 21017.26, 'wac_now': 6.053, 'wam_now': 83, 'wala_now': 277, 'basis': 'pools'}`. Fannie Mae and Freddie Mac ARM pools also carry the agency's index code: Fannie Mae 2024-003 group 1's 284 ARM pools have codes `037` (176 pools), `010` (67) and `042` (33).

```python
comps = [u for u in a.collateral_components() if u["group"] == "5"]     # the components the engine runs
sp = remic.Speeds(**{u["key"]: {"cpr": [10 + 5 * min(1.0, m / 24) for m in range(360)]} for u in comps})
cf = a.cls("WF").cashflows(settle_date="2026-11-02", speed=sp, index={"SOFR30A": 3.65})
print(cf.to_text(n=3))
```

```text
Ginnie Mae 2014-069 WF 38379BF94  settle 2026-11-02  state month 202609  speed 325 collateral components set (cpr)  index SOFR30A 3.65 (given)
face at settlement 6,959,290.39  accrued interest 795.39  (dollars)
period       date   coupon        begin bal        principal         interest             cash          end bal
     3 2026-12-21   4.1145     6,959,290.39       123,435.63        23,861.55       147,297.18     6,835,854.76
     4 2027-01-20   4.1145     6,835,854.76       123,333.15        23,438.32       146,771.47     6,712,521.61
     5 2027-02-22   4.1145     6,712,521.61       123,130.49        23,015.45       146,145.94     6,589,391.12
... 125 more payments
 total                                          6,959,290.39       858,682.78     7,817,973.17
```

**Rate resets.** Each ARM pool carries its reset terms under `arm`; `next_reset` is the pool-file month the next new rate shows in.

- **Where the terms come from.** Fannie Mae and Freddie Mac: the agency's monthly pool file. Ginnie Mae: the pool's record in Ginnie Mae's pool supplemental file when you keep that file (index, a 30- or 45-day lookback, security and gross margins, initial, annual and lifetime caps, next adjustment date; source 'pool supplemental file'), else the group's prospectus terms (index, margin, lifetime cap and floor, annual reset with a 45-day lookback and 1% caps).
- **The index a pool resets on today.** The agency's index code is mapped to the current index: the LIBOR codes to their Term SOFR fallbacks (6-month Term SOFR + 0.42826, 12-month Term SOFR + 0.71513; Ginnie Mae moved its 1-year LIBOR pools there in 2023), the CMT codes to the constant-maturity Treasury index, COFI to its replacement, the 6-month Treasury bill codes to `TBILL_6M`. Fannie Mae's codes follow its Single-Family Single-Class Disclosure Glossary: a 12-month average of 1-year CMT (codes 006, 008) runs on `CMT_1Y`.
- **Codes with no index.** A pool whose code names no index the API carries (the agencies' 'mixed indices' code 555, and Freddie Mac's COFI, code 027) is held at its current rate, and `index_description` says which code it has.
- **Step-rate pools.** Freddie Mac's modified step-rate pools (prefixes HA and HB) step to a capped rate and stay there; they are fixed-rate pools, not ARMs.

```python
d = remic.deal("FNM:2024-003")
p = next(p for p in d.group(1).collateral().pools() if p["arm"] and p["arm"]["index"] == "TERM_SOFR_12M")
print(p["cusip"], p["wac_now"], p["pass_through_rate"])
print(p["arm"])
```

```text
31371MFZ5 6.707 5.972
{'index': 'TERM_SOFR_12M', 'ticker': 'TSFR12M Index', 'index_spread': 0.71513, 'index_code': '037', 'index_description': '1-year LIBOR, now its cash fallback (12-month Term SOFR + 0.71513)', 'mortgage_margin': 2.25, 'mbs_margin': 1.75, 'reset_months': 12, 'months_to_next_reset': 10, 'next_reset': '2027-07', 'lookback_days': 45, 'initial_fixed_years': 5, 'initial_cap_up': 5.0, 'initial_cap_down': 5.0, 'periodic_cap_up': 2.0, 'periodic_cap_down': 2.0, 'life_ceiling': 10.113, 'life_floor': 2.25, 'source': 'pool factor file', 'as_of': '202609'}
```

**Index paths for ARM pools.** The indices ARM pools reset on are optional in a cashflow call. `d.indices()` lists them with `required` False, the groups holding the pools and how many pools; `k.arm_indices()` lists those behind a class's group.

- **Not given (the default):** the index is held at its current level, the level the group's seasoned pools imply (current rate less margin and fallback spread). A fully indexed pool keeps its rate. A pool still in its initial fixed period moves to its fully indexed rate at its first reset. With fill="basis" (section 9), the index instead moves with the anchor index, at today's spread to it.
- **Given:** a flat value or a monthly vector, month 1 = the first projected month, the last value carrying forward. At each reset month the pool's rate becomes the index (looked back by the pool's lookback) plus the fallback spread and the mortgage margin, rounded to 1/8%, within the initial or periodic cap and the lifetime ceiling and floor. The net rate is the gross rate less (mortgage margin − MBS margin).

The new rates set each pool's scheduled payment and move the group's collateral rate, so WAC classes, excess-interest IOs and collateral-rate caps follow them.

```python
for e in d.indices():
    print(e["index"], e["ticker"], "required" if e["required"] else "optional", e["classes"], e["groups"], e.get("pools"))
k = d.cls("AI")                 # IO on group 1's excess interest over AF
print(k.indices_needed(), k.arm_indices())
```

```text
SOFR30A SOFR30A Index required ['AF'] [] None
TERM_SOFR_12M TSFR12M Index optional [] ['1'] 176
CMT_1Y H15T1Y Index optional [] ['1'] 67
TERM_SOFR_6M TSFR6M Index optional [] ['1'] 33
['SOFR30A'] ['CMT_1Y', 'TERM_SOFR_12M', 'TERM_SOFR_6M']
```

AI needs SOFR30A because its coupon is the collateral's interest less AF's. The three ARM indices are optional. Coupons in months 1, 7, 13, 19, 25 and 37, and total interest: held flat, 12-month Term SOFR at 2%, and rising from 3.6% to 6% over two years.

```python
up = [3.6 + 0.1 * m for m in range(24)] + [6.0]
for idx in ({"SOFR30A": 3.65},
            {"SOFR30A": 3.65, "TERM_SOFR_12M": 2.0},
            {"SOFR30A": 3.65, "TERM_SOFR_12M": up}):
    cf = k.cashflows(settle_date="2026-11-02", speed={"cpr": 10}, index=idx)
    print([round(cf.coupon()[m - 1], 3) for m in (1, 7, 13, 19, 25, 37)], f"{sum(cf.interest()):,.0f}")
```

```text
[1.435, 1.468, 1.439, 1.439, 1.438, 1.437] 1,428,960
[1.407, 0.47, 0.229, 0.22, 0.209, 0.184] 250,198
[1.435, 1.672, 1.768, 2.484, 2.619, 3.072] 2,702,893
```

The 1-year CMT and 6-month Term SOFR pools are held flat in all three runs. Ginnie Mae 2014-069 WI (Group 5 WACR less the rate of WF) under 1-year CMT held flat and at 6%, in months 1, 3, 6, 9, 12, 24 and 36 of the cashflows (month 1 is the December 2026 payment):

```python
w = remic.deal("GNM:2014-069").cls("WI")
print(w.indices_needed(), w.arm_indices())
for idx in ({"SOFR30A": 3.65}, {"SOFR30A": 3.65, "CMT_1Y": 6.0}):
    cf = w.cashflows(settle_date="2026-11-02", speed={"cpr": 10}, index=idx)
    print([round(cf.coupon()[m - 1], 3) for m in (1, 3, 6, 9, 12, 24, 36)])
```

```text
['SOFR30A'] ['CMT_1Y']
[1.343, 1.344, 1.344, 1.345, 1.346, 1.349, 1.353]
[2.166, 2.166, 2.166, 2.166, 3.084, 3.224, 3.228]
```

Group 5's pools reset once a year, in October, January, April or July, each cohort between a fifth and a third of the balance (the dates are in Ginnie Mae's supplemental file). A new rate accrues through the month it takes effect and is paid the month after, so the October pools' reset is in the November payment, before this buyer's first payment in December; the January pools' shows in February (month 3), April's in May (month 6), July's in August (month 9), and October's again in November (month 12). At 6% each cohort climbs within its 1% annual cap, so the coupon rises in steps for three years toward CMT plus the pools' margins. Held flat, each cohort moves only to the level the group's own pools imply, and the coupon barely changes.

**Re-REMICs.** An index path reaches the pools under the held certificates, and their principal follows. A re-REMIC class whose coupon is its collateral's rate (a WAC class, an excess-interest IO, a cap at the collateral rate) follows the held certificates' own coupons under the same scenario:

- A held floater or inverse floater moves by its formula.
- A held WAC or excess class moves through its own deal's collateral, ARM resets included.

The group's rate moves by the held coupons' change from their latest reported coupons, weighted by the held balances. A held class whose model does not give back its reported coupon at today's index is held at that coupon instead.

```python
ti = remic.deal("FNM:2018-018").cls("TI")   # excess of held inverse IOs over ST
for s in (1.0, 3.65, 6.0):
    print(s, round(ti.cashflows(settle_date="2026-11-02", speed={"cpr": 10}, index={"SOFR30A": s}).coupon()[11], 3))
```

```text
1.0 0.087
3.65 0.087
6.0 0.073
```

TI stays near its reported 0.087% because ST passes through most of the held IOs' interest; holding the held rate flat had given 5.1% at 6%.

Speeds, projections, trees, validation and waterfall methods have their own sections.

## 6. Current state and speeds

The API reports measured speeds three ways and never chooses one for you: projections always take the speed you pass.

The same monthly update refreshes the collateral pools: every pool a deal lists gets its balance, factor, WAC, WAM, WALA and loan count for the month from the agencies' pool factor files, and `collateral().pools()` reports them beside the issuance figures, with the pool's disclosed attributes (loan size, credit, servicer, removals).

Four more monthly files are optional (Appendix A says where each comes from). Keep them in the same updates folder and the next build reads them; without them nothing changes. `python3 -m statedb status` lists each family on hand.

| File | Agency | What it adds |
| --- | --- | --- |
| `FNM_MS_YYYYMM` | Fannie Mae | the pools' mix (`mix`) |
| `fqYYMMDD` | Freddie Mac | the pools' mix (`mix`) |
| `monthlySFS_YYYYMM` | Ginnie Mae | the pools' mix, and each ARM pool's own reset terms |
| `mfplmon4_YYYYMM` | Ginnie Mae | multifamily pools and loans (`loans()`, `multifamily`) |

The supplemental files are read for their latest month only, so one month is enough.

| Call | What it measures | Notes |
| --- | --- | --- |
| `group.speeds()` | The group's own 1, 3, 6 and 12-month CPR, in percent, as of the state month | `basis` says how: `pool` (its own collateral), `tree` (rolled up from a re-REMIC's leaves), `realized` (its classes' paydown) |
| `group.speed_history()` | The same, month by month, oldest first | Small groups swing on single payoffs |
| `group.cohort_speeds()` | Pools like the group's collateral: same agency, program, term, coupon and vintage, e.g. `FNCL 6 2025` with 9,469 pools | Steadier than the group's own reading; `components` shows each cohort matched and its weight |
| `group.collateral_pool_speeds()` | The group's own listed pools from the pool factor files, each pool weighted by the group's slice of it: a $1 million piece of a $100 million pool moves the group as $1 million | Fannie and Freddie deals that list their pools; close to group.speeds() when the files cover the pools, and steadier |
| `group.collateral().pool_speeds()` | Each listed pool's own 1, 3, 6 and 12-month CPR beside its share, WAC, WALA, loan size, FICO, LTV, TPO and servicer | Largest share first; a re-REMIC group's leaf pools, weighted by this group's share of them |
| `group.collateral().speeds_by(field)` | The pools' speeds by band of an attribute: FICO, loan size, LTV, TPO, loan age, WAC, servicer, agency, program, subgroup, ... | Each band pools its pools' monthly SMMs, weighted by share; default bands per field, or pass your own cut points |
| `deal.speeds()` | `speeds()` for every group |  |
| `remic.cohort(agency, product, coupon, vintage)` | One generic cohort's history | `remic.cohorts(agency)` lists them |

For a re-REMIC group, `projection.speed_keys()` (next section) lists its leaf groups with their share and measured speeds, so you can assign a speed to each.

Cohort and pool speeds need the agencies' monthly pool factor files in your state database. A speed window needs that many consecutive months of pool files, and a group holding more than one agency's pools counts a month only when every one of those agencies' files for it is loaded.

**Speeds by attribute.** Which of a group's pools pay fast, and what do they look like? `pool_speeds()` lists each listed pool's own CPRs beside its share of the group, WAC, loan age, loan size, FICO, LTV, third-party share and servicer, largest share first; a pool not in your pool factor files has no row, so the shares add to the share of the balance with a speed history, and a pool that paid off whole inside the window has dropped out: collateral\_pool\_speeds() counts that payoff, so it reads higher than the pooled bands in a group whose pools pay off whole. Both stop at the latest month every agency's pool file covers, as collateral\_pool\_speeds() does: the agencies publish on their own calendars, and a band read a month further for one agency's pools would show a change of mix as a change of speed. `speeds_by(field)` pools those speeds by band of an attribute: FICO, loan size, LTV, DTI, TPO, loan age, WAC, servicer, agency, program, subgroup, or any field of a pool's attributes. Each band pools its pools' monthly SMMs, weighted by their shares; the usual fields have default bands, and `bands=[700, 750]` sets your own cut points. For a re-REMIC group both read the leaf pools, weighted by this group's share of them. Fannie Mae 2021-011 group 2 shows the pattern of section 7's table: the two 2020-vintage pools of subgroup 2C, two thirds of the group, with the lower FICO and the smaller loans, pay 4% CPR against 6% for the 2016 to 2018 pools, at a higher WAC.

```python
rows = col.pool_speeds()                 # Fannie Mae 2021-011 group 2, largest share first
{x: rows[0][x] for x in ("pool_id", "share", "cpr1", "cpr3", "cpr6", "wac_now", "wala_now", "fico", "avg_loan_amount", "tpo_pct")}
# {'pool_id': 'FM4719', 'share': 0.553, 'cpr1': 3.2, 'cpr3': 2.4, 'cpr6': 3.7, 'wac_now': 3.88, 'wala_now': 75, 'fico': 733.0, 'avg_loan_amount': 188102.43, 'tpo_pct': 46.05}
rows[0]["history"][-1]                   # {'as_of': '202609', 'smm': 0.0027, 'cpr1': 3.2}: the pool's monthly SMMs behind the windows
for b in col.speeds_by("fico"):          # or "avg_loan_amount", "ltv", "tpo_pct", "wala_now", "servicer", "subgroup", ...
    print(b["band"], b["n_pools"], b["share"], b["cpr3"], b["cpr6"], b["fico"], b["avg_loan_amount"])
# 720-760  6  0.6603  3.97  4.65  733.11  188536.82
# 760+    19  0.3397  6.18  6.04  761.05  281077.69
```

The same on the command line, `python3 -m remic speeds FNM:2021-011 --by fico` (without `--by`, each pool):

```text
Fannie Mae 2021-011 Group 2 (loans)
  own     CPR 1m 5.2167 3m 5.1862 6m 5.4447 12m None (pool, as of 202609)
  pools   CPR 1m 5.2 3m 6.0 6m 5.9 12m -  (25 of 25 listed pools on file, as of 202609)
  cohort  CPR 1m 6.1 3m 6.6 6m 6.4 12m -  blend of FNCL 3 2020, FNCL 3 2018, FNCL 3 2017, FGLMC 3 2018 and 3 more (20,319 pools, as of 202610)
  ...
  by fico (202609)
    band               pools  share  CPR1  CPR3  CPR6 CPR12    WAC WALA FICO  avg loan  LTV
    720-760                6  66.0%   4.9   4.0   4.6     -   3.88   75  733   188,537   76
    760+                  19  34.0%   5.3   6.2   6.0     -   3.68  112  761   281,078   75

  pools (202609)  largest 12 of 25
    pool      share  CPR1  CPR3  CPR6 CPR12    WAC WALA   loans  avg loan  LTV FICO  TPO  servicer
    FM4719    55.3%   3.2   2.4   3.7     -   3.88   75   3,944   188,102   76  733   46  SCR
    BM5024    11.3%   6.4   7.2   6.5     -   3.80  105  20,489   277,167   75  761   53  SCR
    AL9859    11.1%   5.3   5.9   5.9     -   3.57  118  73,753   284,863   75  761   50  SCR
    FM5231    10.4%  13.7  12.1   9.4     -   3.86   75   3,135   188,158   79  733   31  SCR
    ZS4697     7.1%   4.6   5.5   5.8     -   3.58  117  13,779   273,173   74  760   40  SCR - Mirror
    ...
```

## 7. Cashflow projections

For one class, `cashflows()` takes the settlement date and the scenario and returns the class's cashflows.

```python
cf = k.cashflows(settle_date="2026-11-02", speed={"cpr": 8})

f = remic.cusip("3136B5K95")                   # a floating-rate class also takes its index
cff = f.cashflows(settle_date="2026-11-02", speed={"cpr": 8}, index={"SOFR30A": 3.65})
```

**Printing.** `print(cf)` shows the rows in dollars. `cf.to_text(per=100)` shows them per $100 of face at settlement, and `per=1` per dollar of face. Face is the class's balance at settlement (a notional class's notional), the same basis price is quoted on. `n=12` limits the print to the first 12 payments.

```text
Fannie Mae 2025-060 BP 3136BWZ66  settle 2026-11-02  state month 202609  speed cpr 8
face at settlement 15,429,523.52  accrued interest 2,142.99  (dollars)
period       date   coupon        begin bal        principal         interest             cash          end bal
     3 2026-12-28   5.0000    15,429,523.52       154,481.72        64,289.68       218,771.40    15,275,041.80
     4 2027-01-25   5.0000    15,275,041.80       153,387.51        63,646.01       217,033.52    15,121,654.29
     5 2027-02-25   5.0000    15,121,654.29       152,300.90        63,006.89       215,307.80    14,969,353.38
... 172 more payments
 total                                         15,429,523.52     4,493,024.00    19,922,547.52
```

```text
Fannie Mae 2025-060 BP 3136BWZ66  settle 2026-11-02  state month 202609  speed cpr 8
face at settlement 15,429,523.52  accrued interest 0.013889  (per 100 of face at settlement)
period       date   coupon    begin bal    principal     interest         cash      end bal
     3 2026-12-28   5.0000   100.000000     1.001209     0.416667     1.417875    98.998791
     4 2027-01-25   5.0000    98.998791     0.994117     0.412495     1.406612    98.004674
     5 2027-02-25   5.0000    98.004674     0.987075     0.408353     1.395427    97.017600
... 172 more payments
 total                                    100.000000    29.119655   129.119655
```

The settlement date and the payment dates are different things. The settlement date is the trade's: the day the buyer owns the class, whether for a purchase, a sale or a mark. The payment dates are the deal's: Fannie Mae pays on the 25th, Freddie Mac on the 15th or the 25th by deal family, Ginnie Mae on the 16th or the 20th by collateral type, each rolled to the next business day. Here December 28 is the 25th rolled past a weekend and Christmas.

The settlement date decides which payments are the buyer's and the accrued interest. A buyer settling on November 2 is not the holder of record at the end of October, so November's payment goes to the seller and the first payment delivered is December's. Interest accrues to the buyer from November 1: one day, which is 0.013889 per 100 at 5%. The face at settlement is the balance after November's payment. Cash is interest plus principal. An accrual class's accretion shows in its own column and is not cash.

**The columns.** Each column is one call, a list with one value per payment. Money columns take `per` the same way as the printout.

| Call | Returns |
| --- | --- |
| `cf.dates()` | Payment dates |
| `cf.principal(per=None)` | Principal paid |
| `cf.interest(per=None)` | Interest paid in cash |
| `cf.cash(per=None)` | Interest + principal |
| `cf.accretion(per=None)` | Interest added to the balance of an accrual class |
| `cf.beginning_balance(per=None)`, `cf.ending_balance(per=None)` | Balance before and after each payment |
| `cf.coupon()` | The coupon rate applied each period, in percent |
| `cf.totals(per=None)` | Sums of principal, interest, accretion and cash |
| `cf.wal()` | Weighted average life of the principal, in years from settlement |
| `cf.column(name, per=None)` | Any of the above by name, plus `accrual_start`, `accrual_end`, `period` |

**As rows.** `cf.rows()` and `cf.rows(per=100)` return the rows as dicts, and `cf.to_dataframe(per=100)` and `cf.to_csv(path, per=100)` export them. `cf.face`, `cf.accrued_interest` and `cf.note` carry the rest.

The class runs its whole deal once per scenario and keeps the last few runs, so the deal's other classes and its groups reuse a run on the same scenario.

**A group's collateral.** `g.cashflows()` gives what a group's collateral pays into the trust each month, before the payment rules divide it among the classes: principal, split into scheduled and prepaid, and interest at the collateral's net rate. It takes the same settlement date, speed and index as a class. Fannie Mae 2021-011 group 2 pays D, BA and C:

```python
g = remic.deal("FNM:2021-011").group(2)
cf = g.cashflows(settle_date="2026-11-02", speed={"cpr": 8})
print(cf.to_text(n=3))
```

```text
Fannie Mae 2021-011 group 2  collateral  settle 2026-11-02  state month 202609  speed cpr 8
balance at settlement 32,426,838.98  (dollars)
period       date    rate        begin bal        scheduled          prepaid        principal         interest             cash          end bal    cpr
     3 2026-12-28  3.0000    32,426,838.98        85,558.73       223,943.40       309,502.13        81,067.10       390,569.22    32,117,336.86   8.00
     4 2027-01-25  3.0000    32,117,336.86        85,232.42       221,802.55       307,034.97        80,293.34       387,328.31    31,810,301.89   8.00
     5 2027-02-25  3.0000    31,810,301.89        84,907.36       219,678.77       304,586.13        79,525.75       384,111.88    31,505,715.76   8.00
... 271 more months
 total                                        13,765,673.23    18,661,165.75    32,426,838.98     6,771,897.78    39,198,736.76
```

The rows start at the first distribution on or after settlement, on the deal's payment dates. The balance is the collateral's, which the group's classes add up to. `rate` is the net rate the collateral pays the trust: its pools' pass-through rate (3% here), the same rate a class paid at "the weighted average rate of the collateral" reads. `cpr` is each month's prepayments as an annual rate, so it gives back the speed you set.

The classes are paid exactly this principal, month by month: on December 28, 2026, group 2's classes receive $309,502.13 of principal between them, the collateral's figure above. The classes' interest is paid out of the collateral's, each at its own coupon.

`cf.rows()` returns the rows as dictionaries (the rate under `net_rate`), and `cf.rows(per=100)` per $100 of balance at settlement. `cf.principal()`, `cf.scheduled()`, `cf.prepaid()`, `cf.interest()` and `cf.cpr()` return one column each; `cf.totals()` and `cf.wal()` give the sums and the weighted average life (7.02 years here). `cf.to_dataframe()` and `cf.to_csv(path)` export the rows. On the command line, `python3 -m remic cashflow FNM:2021-011 --settle 2026-11-02 --cpr 8 --group 2` prints the same table.

A re-REMIC group's collateral is classes of other deals, and the principal they pay has no scheduled part of its own. For such a group the scheduled, prepaid and cpr columns are empty (`None`), and a note under the table says so. A group whose classes have all paid off has no collateral cashflows, and `g.cashflows()` raises `ProjectionError` saying so.

**Speed.** There is no default: you always pass one.

| Form | Example |
| --- | --- |
| Flat CPR, in percent | `{"cpr": 8}` |
| Flat PSA | `{"psa": 150}` |
| Flat SMM, a fraction of the balance (monthly) | `{"smm": 0.006924}` |
| CPR vector, one value per month (the last repeats) | `{"cpr": [6, 7, 8, 9, 10]}` |
| SMM vector, fractions of the balance | `{"smm": [0.005, 0.006, 0.007]}` |
| Per group or leaf, with a default | `{"1": {"cpr": 6}, "FNM:2019-053/1": {"psa": 200}, "default": {"cpr": 10}}` |
| Your prepayment model: a function called with every pool, returning its speed (below) | `speed=my_model` |

**Your prepayment model.** This is the usual way to set speeds: write a function that takes a pool and returns its speed, and pass the function itself as the speed. You do not need to know which groups or pools back the class. The engine calls the function on every collateral component of the deal, runs each at its own speed, adds them up per subgroup and group, and runs each group's payment rules. It then builds every class from that run: a class with its own group from its group's rules, an exchange class from the classes it is exchanged from, a notional class from what its notional follows, a re-REMIC class through each held certificate. Here the model of section 4 runs Fannie Mae 2021-011: each of group 2's 25 pools gets the CPR vector its own WAC, age and agency give it, and every class comes from the one run:

```python
d = remic.deal("FNM:2021-011")      # group 2: 25 pools in subgroups 2A, 2B and 2C

for name in ("D", "BA", "C"):       # my_model as section 4 defines it, called on each of the 25 pools
    cf = d.cls(name).cashflows(settle_date="2026-11-02", speed=my_model)
    print(f"{name}: WAL {cf.wal():.2f} years, unretired {cf.rows()[-1]['ending_balance']:,.0f}")
```

```text
D: WAL 8.80 years, unretired 0
BA: WAL 8.38 years, unretired 0
C: WAL 9.40 years, unretired 0
```

The pool `p` the model receives is a collateral component: a dictionary with the same keys for every pool:

- `key`, `pool_key`, `kind`, `deal_id`, `group`, `subgroup`, `pool_id`, `cusip`, `program`
- `balance_now`, `wac_now`, `wam_now`, `wala_now`, `as_of`; the same current figures are also under `balance`, `wac`, `wam` and `wala` (in a pool from `pools()` those four are the figures at issuance; a component's are the engine's sizing of the pool, section 5)
- `pass_through_rate`, `original_term`, `issue_date`, `product`, `pool_agency`, `prefix`, `security_type`
- `is_arm`, `arm` (the reset terms)
- `program`, `pool_type`, `issue_type`, `term`, `rate_type`, `arm_type`, `features`: what kind of pool it is, in words (section 5.2)
- `level`, `share`
- `attributes`, `mix`, `multifamily`: what the agencies' pool files disclose about the pool, every field in section 5's tables (`None` when the pool is not in your files)
- for a group the engine runs as one component (`kind` `group`): `attributes`, the group's pools added up as `col.attributes()` gives them, so a model reading `fico` or `avg_loan_amount` sees the group's figures (its `servicers` are shares, where a pool's `servicer` is a name); `mix`, the group's pools added up as `col.mix()` gives them; `loans`, a multifamily group's loans as `col.loans()` gives them; `pools`, its listed pools as `col.pools()` gives them, each with its own `attributes`, `mix` and `multifamily`

**What moves speeds.** The speed function is where the collateral attributes of section 5.2 do their work. The table lists the fields a model usually reads and the direction each is known to push prepayments; the size of every effect is the model's to decide, and `pool_speeds()` and `speeds_by()` (section 6) show what this group's own pools have done by each of them.

| What the model reads | From | The usual direction |
| --- | --- | --- |
| `wac_now` against today's mortgage rate, the refinancing incentive | pool files | The first-order driver: the further in the money, the faster, along an S-curve that flattens at both ends (section 4's model) |
| `wala_now` | pool files | Seasoning: speeds ramp up over the first one to two years; loans that stayed through earlier refinancing waves slow down (burnout) |
| `pool_agency`, `program`, `features` | pool files, prefix tables | Ginnie Mae pools pay faster at the same incentive (FHA and VA streamline refinances, delinquent buyouts); high-balance loans refinance faster; re-performing, modified and buydown pools follow their own patterns |
| `attributes["avg_loan_amount"]` | pool files | Larger loans refinance sooner: the saving per point of rate is larger and the fixed costs matter less |
| `attributes["fico"]`, `["ltv"]`, `["dti"]` | pool files | Credit: high-FICO, low-LTV borrowers qualify to refinance; low FICO, high LTV and high DTI pay slower in the money and lean more on involuntary speed |
| `attributes["tpo_pct"]`, `mix["channel"]` | pool files, supplemental | Broker and correspondent loans are solicited sooner and refinance faster than retail |
| `attributes["servicer"]` | pool files | Servicers differ in how actively they solicit refinancing; the servicer is a known speed factor |
| `mix["occupancy"]`, `mix["purpose"]` | supplemental | Investor and second-home loans pay slower; cash-out refinances tend to repeat |
| `mix["state"]` | supplemental | Housing turnover and home-price trends differ by state, moving the speed that does not depend on rates |
| `mix["delinquency"]`, `attributes["invol_upb"]` | supplemental, pool files | Delinquent loans do not refinance; serious delinquency turns into buyouts, which count as prepayments (Ginnie Mae above all) |
| `pool_speeds()`: the pool's own `cpr3`, `cpr6` | pool files | What the pool has actually done; the best short-horizon anchor for a model, and the test of one |

**Using the disclosures.** A model can price a pool on its loan size, credit and mix, not only its WAC. Fannie Mae 2025-060 BP again, where loan size, FICO and investor share move a loan-attribute model. The attributes are the pool's figures as the agencies disclose them (averages and shares over its loans), not loan-by-loan data:

```python
k = remic.cusip("3136BWZ66")

def loan_attr_model(p):
    cpr = 6 + 4 * max(0.0, p["wac_now"] - 3.5)
    a = p["attributes"] or {}              # pool file: loan size, credit, servicer, ...
    m = p["mix"] or {}                     # supplemental file: % of balance by value
    if (a.get("avg_loan_amount") or 0) > 400_000:
        cpr *= 1.25                        # larger loans refinance sooner
    if (a.get("fico") or 999) < 700:
        cpr *= 0.85
    cpr *= 1 - 0.5 * m.get("occupancy", {}).get("I", 0.0) / 100   # investor loans pay slower
    return {"cpr": cpr}

k.cashflows(settle_date="2026-11-02", speed=loan_attr_model).wal()   # 2.38 years (5.14 under section 4's my_model)
```

A Ginnie Mae multifamily group is one component, so the model sees its loans together and can return a vector. Here each loan pays 1% CPR while its prepayment premium runs and 15% after, weighted by balance (Ginnie Mae 2024-036 A):

```python
d = remic.deal("GNM:2024-036")

def mf_model(p):
    if not p["loans"]:
        return None                        # not multifamily: left to the default
    y, m = int(p["as_of"][:4]), int(p["as_of"][4:6])
    loans = [x for x in p["loans"] if x["now"] and x["now"]["upb"]]
    tot = sum(x["now"]["upb"] for x in loans)
    cpr = []
    for t in range(1, 361):                # month t of the projection
        ym = f"{y + (m + t - 1) // 12}-{(m + t - 1) % 12 + 1:02d}"
        free = sum(x["now"]["upb"] for x in loans if (x["now"]["premium_end"] or "")[:7] <= ym)
        cpr.append(1 + 14 * free / tot)
    return {"cpr": cpr}

d.cls("A").cashflows(settle_date="2026-11-02", speed=mf_model).wal()   # 10.35 years (4.13 at a flat 8%)
```

The disclosure fields come only from the files you keep in your updates folder (section 6). Without the supplemental files `mix` is `None`; without the multifamily file `multifamily` and each loan's `now` are `None`. A model should fall back when they are missing, as both models above do. Treat the fields as read-only: they are shared with `pools()`.

The model returns any speed form in the table above, or `None` to leave a pool to a default. You name the convention:

- `{"cpr": ...}`: annual CPR in percent (8 is 8%), the usual way to state an overall speed.
- `{"smm": ...}`: the monthly rate as a fraction of the balance (0.006924 is 8% CPR), the usual way to state month-by-month speeds. SMMs the API reports (speed histories, cohorts) are fractions too.
- `{"psa": ...}`: PSA in percent of the benchmark (150 is 150% PSA).

Each can be one number or a monthly vector. Month 1 is the first payment after the state month, and the last value repeats. The same speeds in either convention give the same cashflows: 8% CPR and an SMM of 0.006924 give identical principal. A model may also mix the conventions across pools, and a vector changes the speed month by month exactly where it says. A step from 8% to 30% CPR at month 13 leaves the first 12 payments as they are at a flat 8%.

A bare number is refused: the convention is always named. Values that cannot be right are errors: a CPR above 100, an SMM above 1. Values that look like another convention raise a `remic.SpeedWarning`, which warns but never stops the run:

- a CPR whose values are all below 1 (0.08: a fraction, or an SMM);
- an SMM whose typical value is above 0.2 (0.69: a percent);
- a PSA all below 5, or above 5000.

Fast stretches stay quiet: 46% or 80% CPR, or an SMM spike to 0.12 for a few months, are real. A model applied to every pool warns once. `warnings.simplefilter("error", remic.SpeedWarning)` makes the warning an error.

Where the prospectus lists no pools, the component is a subgroup or the whole group, and the same keys are present (`None` where not known). To inspect or adjust the speeds before a run, build them yourself: `sp = remic.Speeds.from_model(my_model, d.collateral_components(), default={"cpr": 8})`, or walk the pools with `for p in d.collateral_components(): sp[p["key"]] = my_model(p)`. Either gives the same cashflows as `speed=my_model`.

A group with no collateral components of its own is one component, of kind `group`, keyed by the group (`FNM:2012-095/1`). That is a group holding certificates the engine runs as pass-throughs, or one whose prospectus gives no collateral. Its balance is the group's. For held certificates, its WAC, WAM and age are their collateral's, weighted by the face held and aged to the state month; with nothing on file they are `None`. A model called on it gives the group its own speed, and a paid-off group appears with a balance of 0.

The model gives every pool a speed, so no `default` is needed. Two checks show the speeds reach the right classes. Giving every pool 8% CPR gives exactly the cashflows of the group run at 8%. With every pool at 8%, speeding up only subgroup 2C's two pools to 30% moves class C, which 2C pays, from 7.38 to 2.67 years, and leaves class D, paid by 2A, at 6.83.

**Any class.** The same call works for a class with no group of its own. Freddie Mac 5690 SB is an inverse IO made by exchange from classes in groups 2 and 4; BF and DF are classes of those groups. A call projects only the groups the class is figured from, here groups 2 and 4, so the model is called on their 26 components: 25 pools in group 2 and 1 in group 4, not the deal's other 87. The groups a class is figured from include those of the classes its notional follows, the components it is exchanged from and the classes its coupon is computed from, so every class's cashflows are the same as a run of the whole deal would give. The first call loads the deal (0.4 seconds on the MacBook Air of the timings below); later runs at new speeds take about 6 milliseconds.

```python
d = remic.deal("FRE:5690")
for name in ("SB", "BF", "DF"):
    cf = d.cls(name).cashflows(settle_date="2026-11-02", speed=my_model, index={"SOFR30A": 3.65})
    print(name, f"interest {cf.totals()['interest']:,.0f}", f"WAL {cf.wal():.2f}" if cf.wal() else "(notional)")
```

```text
SB interest 23,352,883 (notional)
BF interest 50,834,153 WAL 10.48
DF interest 10,142,819 WAL 10.52
```

**Setting speeds by hand.** A model function covers every class, so most work needs nothing more. To set speeds on particular pools yourself, or to see what drives a class, list the components. `k.collateral_components()` lists the components behind a class, each with its key and its characteristics now: exactly the collateral the engine runs for the class, read off a run of the deal. `group.collateral().components()` gives one group's components and `d.collateral_components()` the whole deal's. `remic.Speeds` maps keys to speeds; the engine runs each component at its speed, adds them up to the group, and runs the group's payment rules.

```python
k = remic.deal("FNM:2021-011").cls("C")
comps = k.collateral_components()               # group 2: 25 pools in subgroups 2A, 2B and 2C
comps[0]
# {'key': 'FNM:2021-011/2/pool:BM5024', 'kind': 'pool', 'subgroup': '2A', 'pool_id': 'BM5024', 'cusip': '3140J9SN2',
#  'balance': 6364632.6, 'wac': 3.802, 'wam': 242, 'wala': 105, 'program': 'UMBS 30-year 3%', 'level': 0, 'share': 0.193,
#  'as_of': '202609', 'basis': 'engine', ...}

sp = remic.Speeds(default={"cpr": 8})
sp["FNM:2021-011/2/pool:BM5024"] = {"cpr": 12}                 # one pool, a constant
sp["FNM:2021-011/2/2B"] = {"cpr": [6, 7, 8, 9, 10]}            # a subgroup, a vector
sp.assign(comps, lambda u: u["wac"] > 4.0, {"psa": 150})        # every pool meeting a rule
cf = k.cashflows(settle_date="2026-11-02", speed=sp)
```

**Which collateral is behind a class.** Some classes have no single group, and `k.group` is `None` for them: an exchange class made from classes in several groups; a class the agencies label MULTIPLE, such as an interest-only class whose notional follows classes in two groups; and a residual class that belongs to the whole trust. An exchange class made from one group's classes carries that group. `k.groups()` lists the groups any class draws on, and `k.collateral_components()` the components behind them, so the same code serves every class.

```python
d = remic.deal("FRE:5690")
k = d.cls("SB")                  # an inverse IO, exchanged for BS (group 2) and DS (group 4)
k.group, k.groups()               # (None, ['2', '4'])
len(k.collateral_components())         # 26: 25 pools in group 2, 1 in group 4
d.cls("R").groups()               # ['1', '2', '3', '4', '5']   the residual: the whole trust
d.cls("BF").groups()              # ['2']                       a class with a group: just that group
```

`groups()` takes every group named by the class's components, by the classes it is exchanged from (followed through an exchange of an exchange), and by the classes or groups whose balances set its notional ("Group 3, 5 and 7 Assets"). A class with none of these on file gets `[]`, and `collateral_components()` raises `ValueError` naming it. These are mostly older Freddie exchange classes listed without their components, which the projection cannot produce either.

Setting every one of SB's components to a speed gives exactly the cashflows of that speed passed flat:

```python
k = remic.deal("FRE:5690").cls("SB")
comps = k.collateral_components()               # 26 pools: 25 in group 2, 1 in group 4
ix = {"SOFR30A": 3.65}
interest = lambda sp: k.cashflows(settle_date="2026-11-02", speed=sp, index=ix).totals()["interest"]

sp = remic.Speeds(default={"cpr": 8})
sp.assign(comps, lambda u: u["group"] == "4", {"cpr": 20})     # group 4's pool only
interest(sp)                                                    # 17,998,454  (19,724,789 at a flat 8%)

sp = remic.Speeds(default={"cpr": 8}, **{u["key"]: {"cpr": 20} for u in comps})
interest(sp), interest({"cpr": 20})                             # (9,315,842, 9,315,842)   every component at 20 = a flat 20
```

| Component | Key | Where it occurs |
| --- | --- | --- |
| A pool | `FNM:2021-011/2/pool:BM5024` | Every group whose pools are listed: all three agencies |
| A pool feeding a re-REMIC group | `FNM:2024-020/2>FRE:4016/8/pool:A93706` | The pools under a re-REMIC group, tagged for that top group |
| A held class run on its own terms | `FNM:2006-106/2>FNM:2003-099/class:TK` | A held certificate the engine runs as a pass-through on its WAC and WAM: past the depth followed, or its deal not on file |
| A subgroup | `GNM:2024-003/6/6A` | Groups whose collateral the prospectus splits into subgroups, where a subgroup has no listed pools |
| A group | `FNM:2019-053/1`, or `1` for this deal's own group | Every group; the leaf groups of a re-REMIC, tagged or not |
| `default` | `default` | Everything no finer key names |
| A rep line | `FNM:2021-039/1/pool:MA4356/line:12` | A pool whose loans are on file, run with `collateral="lines"`: its loans grouped by rate, FICO, LTV, size, age and remaining term |

The finest key wins: pool, then subgroup, then group, then the top-level group the collateral feeds, then `default`. A group whose components all carry keys needs no group speed. What the engine runs can depend on the speeds: a held certificate sized at your speed can tip a group into a fallback, collateral at the classes' own terms. Such collateral runs at the group's own key if set, else at the month-by-month mean of the speeds you set on the group's components, never at the default ahead of your own speeds. Each component's level counts the held classes down from the top group; share is each component's share of the top group, a held pool's being its leaf group's share times its weight within the leaf (its balance stays its balance in its own deal). A key the deal does not have raises `ValueError` naming the deal's components. `deal.collateral_components()` lists every group's components at once.

**A re-REMIC's components are its leaf groups' pools.** The pools behind a re-REMIC group sit in other deals, one or more levels down (section 5 walks one). `components()` returns the leaf groups' components with their `level` and their `share` of this group, so one speed set covers the whole tree and the engine rolls the leaves' cashflows up through each held class. `g.speed_keys()` lists the keys a per-group speed dict may name for group g, the group and the leaf groups under it, each with its share and measured CPRs.

```python
comps = remic.deal("FNM:2024-020").cls("GA").collateral_components()
len(comps), {(u["deal_id"], u["group"]) for u in comps}
# (68, {('FNM:2011-144', '8'), ('FNM:2011-124', '7')})      68 pools behind two leaf groups, three levels down
comps[0]["key"], comps[0]["level"], round(comps[0]["share"], 4)
# ('FNM:2024-020/1>FNM:2011-124/7/pool:AH4795', 3, 0.0309)     the pool, tagged for group 1 at the top
sp = remic.Speeds(default={"cpr": 8}, **{"FNM:2024-020/1>FNM:2011-144/8": {"cpr": 25}})   # all of that leaf group's pools
```

**What the components are.** Pools, for all three agencies. Fannie Mae and Freddie Mac disclose the pools behind each group in PoolTalk, and the circular often lists them too; Ginnie Mae lists them in each deal's Final Data Statement. The engine runs those pools one by one, each from its own WAC, remaining term and loan age in the monthly pool factor files at the state month, with its balance moved by its own factor; a pool not in your pool files takes its terms at issuance, aged from then. A group with no pool list on file, a few older deals, is one component per subgroup or one component for the group. Because the components are the rows the engine runs, giving every component the same speed reproduces the plain group speed to the cent. On the command line, `python3 -m remic components KEY` prints a group's components.

**Loan-level collateral.** Where the loans behind a pool are on file (Appendix A, `statedb loans`), `collateral="lines"` runs that pool as its rep lines instead of one row: the pool's loans grouped by note rate (to 1/8%), FICO band, LTV, loan size, age and remaining term, each line sized to its share of the pool and amortizing on its own rate and term. The model then sees each line, with `loans`, `fico`, `ltv`, `orig_amount` and `net_rate` beside the pool's fields, and `components(detail="lines")` lists them, keyed `FNM:2021-039/1/pool:MA4356/line:12`; a speed on the pool's key covers all its lines. Fannie Mae and Freddie Mac pools run as lines alike, in deals of either agency (a Fannie Mae deal holding Freddie Mac UMBS pools runs them on Freddie Mac's loans). A pool with no loans on file (a Mega, Super or Giant, a Fannie Mae MBS issued before 2013, a Freddie Mac PC issued before December 2005, a Ginnie Mae pool) stays one row, so a group can mix the two, and `kind` says which each component is.

```python
k = remic.deal("FNM:2021-039").cls("BT")                # one pool, 51,644 loans on file
lines = k.collateral_components(detail="lines")          # 3,941 rep lines
lines[0]
# {'key': 'FNM:2021-039/1/pool:MA4356/line:0', 'kind': 'line', 'loans': 727, 'balance': 8592288.6, 'wac': 3.248,
#  'wam': 295, 'wala': 64, 'fico': 786, 'ltv': 81.1, 'orig_amount': 346625, 'net_rate': 2.5, 'program': 'UMBS', ...}

def my_loan_model(p):
    if p["kind"] != "line":                                # a pool with no loans on file
        return {"cpr": 8}
    return {"cpr": 4 + 10 * ((p["fico"] or 740) >= 760) + 0.00002 * (p["orig_amount"] or 250000)}

k.cashflows(settle_date="2026-11-02", speed=my_loan_model, collateral="lines").wal()   # 4.77 years (7.52 at a flat 8%)
```

Many paths in one call work on lines too: `k.cashflows(settle, model, paths=paths, collateral="lines")`, each path the same as its one-path call. With a model reading each line's FICO, LTV and loan size over 300 paths (MacBook Air M5): Freddie Mac 5048 CZ, three pools as 3,149 lines, 26 ms a path against 200 ms one path at a time; Freddie Mac 5648 MZ, 4,100 lines, 39 against 320 ms; Fannie Mae 2021-039 BT, 3,941 lines, 29 against 149 ms. Thousands of lines hold more memory per path, so such a call runs its paths a chunk at a time within about a gigabyte; `remic.configure(batch_memory_gb=4)` lets a chunk hold more, which is faster if the machine has it (Fannie Mae 2021-004 C, 6,978 lines: 69 ms a path at the default, 33 at 4 GB).

Lines are an aggregation of the loans, not a model of them: on this pool, the 3,941 lines reproduce a loan-by-loan projection to 0.001% of value and 0.002 years of WAL, where the single pool-level row is 0.13% and 0.16 years off, and 0.8 points off on an accrual class behind it. A run on lines costs about ten times a run on pools in the current engine: 0.2 seconds a scenario for Fannie Mae 2021-011's 13,000 lines against 0.02 on its pools.

**Index.** Floating, inverse and other index-driven classes accrue on an index, and you need not give one. If you leave it out, every index the deal uses is taken at today's level and held flat. To set your own, pass `index=` with any indices you like: a level, monthly levels such as `{"SOFR30A": [3.65, 3.60, 3.55]}`, or a dated series keyed by payment month. Month 1 of an index vector is the first payment month after the state month, the same as a speed vector: with state month 202609 the first value sets the coupon paid in October, whatever the settlement date. The deal takes the indices it uses, ignores the rest, and fills any you left out at today's level. `cf.index_used`, and the header of a printed class, say how each index was set. Section 9 lists every option: a function of your simulated rates, `remic.Market` with a rule for the indices you leave out, and today's levels in `remic.current_indices()`. `k.indices_needed()` lists the indices a class depends on (its own, and those of any class its coupon is figured from); `d.indices()` lists a deal's. Indices that only ARM collateral resets on are listed by `k.arm_indices()`. A path you give resets the pools; one you don't give is held at the level the pools imply (section 5). Coupons that depend on the collateral (WAC classes, excess-interest IOs, caps tied to the collateral rate) are computed inside the run from the projected collateral, ARM resets included. In a re-REMIC they come from the held certificates' own coupons under the same scenario (section 5).

**Monte Carlo paths.** For an OAS study, run the class on each path with its own model and index path. A model may return numpy arrays, and index paths may be numpy arrays. The deal's components are listed once, and a group's pools are projected together with numpy; results agree with pool-by-pool arithmetic to about 1e-14 relative. Median time per path on a MacBook Air (Apple M5) with a numpy model giving every pool a 360-month vector: 31 ms for Fannie Mae 2021-011 (5 groups), 0.11 s for Fannie Mae 2009-011 (12 groups, 481 pools), 62 ms for Freddie Mac 3417 (2,111 pools in a re-REMIC tree) and 0.69 s for Ginnie Mae 2020-077 (2,763 pools). Each path is one `k.cashflows()` call; the deal is loaded on the first.

```python
import numpy as np

k = remic.deal("FRE:5690").cls("SB")
for rates in paths:                                   # each path: 360 monthly index levels, a numpy array
    def model(u, rates=rates):
        w = u["wac_now"]
        return {"cpr": np.clip(6 + 8 * (w - rates - 1.5), 1, 60)}
    cf = k.cashflows(settle_date="2026-11-02", speed=model, index={"SOFR30A": rates})
```

To move every index the deal uses with one simulated rate, pass the path through `remic.Market` with `fill="basis"`. Each other index follows it, at its spread to SOFR30A fixed at today's level (section 9):

```python
cf = k.cashflows(settle_date="2026-11-02", speed=model, index=remic.Market({"SOFR30A": rates}, fill="basis"))
```

**Many paths in one call.** `k.cashflows()` takes many paths at once with `paths=`: a `remic.Paths` of your own arrays, one row per path, under any names and with any meaning (a short rate, a hybrid or fixed refinancing rate, home prices, whatever your model reads). The engine never reads them itself. Your model takes two arguments, `model(p, x)`: it is called once per collateral component for all paths, with `x["name"]` the array of paths by months as you gave it, and returns each path's speeds the same way (paths by months, or anything that broadcasts to it). A model written for one path at a time goes through `remic.per_path(model)`: it is then called path by path, with `x["name"]` one path's months, while the pools and payment rules still run every path together. A speed dict, a one-argument model, or speeds given per path (`{"cpr": paths x months}`) work too. ARM pools and floating classes reset on an index; `index=` names which of your paths each index follows (`{"CMT_1Y": "short"}`; `k.arm_indices()` lists the indices a class's ARM pools reset on), and an index you do not name is held at today's level on every path. The result holds the class's columns as arrays of paths by payments, `wal()` and `price_yield()` per path, and `cf[i]`, path i exactly as a one-path call gives it. Groups of all three agencies, fixed-rate pools, ARM pools and Ginnie Mae multifamily loans alike, run every path together (a multifamily group at each path's own flat CPR, its loans' lockouts, penalties and default table as in a one-path call), and `cf.engine` says which way a call ran. `cashflows_many()` and `cashflows_batch()` with `remic.Scenarios`, the earlier forms, still work for now but are deprecated.

```python
import numpy as np
import remic

k = remic.deal("FRE:5155").cls("F")                    # a group of ARM pools
short, hybrid, fixed = my_rate_model(n=300, months=360)  # your own paths, each (300, 360)
paths = remic.Paths(short=short, hybrid=hybrid, fixed=fixed)

def model(p, x):                                        # p: one component; x: your paths, as given
    incentive = p["wac"] - x["fixed"]                   # (300, 360)
    if p["is_arm"]:                                     # an ARM refinances into a hybrid or a fixed loan
        incentive = np.maximum(incentive, p["wac"] - x["hybrid"])
    return {"cpr": x.xp.clip(6 + 8 * (incentive - 1.5), 1, 60)}

resets = {ix: "short" for ix in k.arm_indices()}       # the ARM pools' indices follow your short path
cf = k.cashflows("2026-11-02", model, paths=paths, index=resets)
cf.cash()                    # (300, payments)
cf.wal()                     # (300,)
cf.price_yield(price=99.5)["yield"]
cf[17]                       # path 17, as a one-path k.cashflows() gives it

one_at_a_time = remic.per_path(lambda p, x: {"cpr": my_scalar_model(p, x["fixed"])})   # x["fixed"]: one path
cf = k.cashflows("2026-11-02", one_at_a_time, paths=paths, index=resets)
```

## 8. Payment dates and accrual

Rows carry real payment dates from each agency's calendar.

| Program | Payment day |
| --- | --- |
| Fannie Mae REMIC | 25th |
| Freddie Mac REMIC, standard (Gold era) | 15th |
| Freddie Mac REMIC, 55-day (UMBS era) | 25th |
| Freddie Mac REMIC, 75-day | 15th |
| Freddie Mac REMIC, older series (176 to 486, from the SF factor files) | 15th |
| Ginnie Mae REMIC on Ginnie I | 16th |
| Ginnie Mae REMIC on Ginnie II | 20th |

A payment day falling on a weekend or US Federal Reserve holiday rolls to the next business day.

| Rule | Delay classes | No-delay classes |
| --- | --- | --- |
| Which classes | Fixed-rate classes, PO and IO strips, WAC classes, and any class not named no-delay | Most floating and inverse classes: Fannie no-delay classes, Freddie delay of 0 days, Ginnie "Delay 0" classes |
| Accrual period | The calendar month before the payment month | From the previous month's payment day to the day before this month's |
| Record date | Last day of the month before the payment month | The day before the payment day |

Interest accrues 30/360 with 30-day periods. Accrued interest at settlement counts 30/360 days from the start of the accrual period the settlement falls in. A buyer settling on or before the record date receives that month's payment.

For index-driven classes, the index value you supply for projected month k sets the coupon of the accrual period paid in month k. `cls.payment_terms()` reports the rule applied to any class, and `python3 -m remic rules` prints this summary.

These payment-date and accrual rules are our reading of each agency's practice. Send corrections and we will update them.

## 9. Floating-rate classes and indices

Every class that does not pay a fixed coupon carries a coupon rule, read from the prospectus and checked against the agencies' reported coupons. You supply the index levels, or let the API take today's; it applies the rule each period.

```python
k = remic.deal("FNM:2025-060").cls("FA")
k.rate_terms()   # {'rule': 'index', 'effective_index': 'SOFR30A', 'const': 1.35, 'mult': 1.0,
                 #  'cap': 6.5, 'floor': 1.35, 'delay_days': 0, ...}
k.rate(3.65)     # 5.0 -- the coupon at SOFR30A = 3.65%
```

| Rule | Meaning |
| --- | --- |
| `index` | `mult` x index + `const`, within `cap` and `floor` (an inverse has a negative `mult`) |
| `toggle` | Switches between rates by the level of the index |
| `exchange` | An exchange class: the coupon of the classes it is exchanged from, each taken at its amount in the combination |
| `excess` | An IO taking the collateral's interest left after the named classes' interest, or all of it (a Ginnie multifamily IO paid its underlying certificates' interest) |
| `collateral_wac`, `collateral_expr` | Set by the collateral's weighted average rate (Ginnie's WACR), or a formula on it |

The last three depend on the collateral and are computed inside each projection run, so they move with your speed scenario.

**Freddie step and WAC classes.** A Freddie Ascending Rate class steps its coupon on a printed schedule ('July 2018 to June 2019 2.75%, July 2019 and thereafter 3.0%'). Its rule is `schedule`, with `steps` listing the payment month each rate starts, and a projection pays each month's scheduled rate. A Weighted Average Coupon class written as 'Group 1 WAC' or 'Group 1 WAC minus the Class Coupon for HB' is read as that formula. Exchange classes built from these classes follow them. Where a circular prints a floater's maximum rate as 'None', the class has no cap, whatever the deal file's cap field says.

**Ginnie formulas.** A Ginnie WAC or IO class's rate is written as a formula on WACR, read from the supplement's sentences: lesser and greater of, sums, differences, products, a divisor, a floor ('but not less than 4.34%'), another class's rate, and the weighted average of other classes' rates. Some of those classes enter the average at an assumed rate, which may itself move with WACR ('Class PB assumed to be the lesser of WACR or 3%'). Formulas may also use balances: a ratio of class balances ('the quotient of the sum of the Class Principal Balances for Classes A, B and FA divided by ... Classes A and B'), a subgroup's share of the trust assets, or subgroup WACRs weighted by class or asset balances. A rate may change after a number of accrual periods ('during each of the first 120 Accrual Periods. Thereafter ...'). 'Adjusted WACR' is taken from the supplement's own definition. Each subgroup's WACR is implied from the classes whose formulas name it, so classes on different subgroups don't pull each other's rates. Only the supplement's own pages are read, not the underlying deals' pages reprinted in its exhibits. `rate_terms()` shows the formula as text under `formula_text`:

```python
remic.deal("GNM:2014-088").cls("IA").rate_terms()["formula_text"]
# 'WACR - weighted average rate of AB, AE, AH, AJ, B, BC, C, VA (AB at lesser of (WACR, 2.75%); AE at lesser of (WACR, 2.75%); AH at lesser of (WACR, 2.9%))'
```

A class whose rule could not be read is projected at its latest reported coupon, and its `note` says so. In the Ginnie tape check these are a small share of the outstanding variable-rate classes, mostly one-off multifamily formulas, and the formula classes that were read reproduce their reported coupons.

**Indices and LIBOR.** Each rule names an effective index. A class whose prospectus names a LIBOR rate now accrues on its replacement: 1-month LIBOR becomes 30-day Average SOFR plus 0.11448%, with the 3, 6 and 12-month spreads 0.26161%, 0.42826% and 0.71513%. COFI falls back to its replacement index. `rate_terms()` shows the printed index and the adjustment.

| Index | Ticker | Notes |
| --- | --- | --- |
| `SOFR30A` | SOFR30A Index | 30-day Average SOFR; the effective index of most floaters, including former LIBOR classes |
| `SOFR` | SOFRRATE Index | Overnight SOFR |
| `TERM_SOFR_1M` | TSFR1M Index | 1-month CME Term SOFR, used by some Ginnie classes; distinct from SOFR30A |
| `LIBOR_1M` ... `LIBOR_12M` | US0001M ... US0012M Index | Ceased 2023-06-30; listed for reference |
| `COFI` | COF11 Index | Discontinued 2022 |
| `TERM_SOFR_6M`, `TERM_SOFR_12M` | TSFR6M Index, TSFR12M Index | ARM pools: the cash fallbacks of 6-month and 1-year LIBOR (+0.42826, +0.71513) |
| `CMT_1Y`, `CMT_3Y`, `CMT_5Y`, `CMT_10Y` | H15T1Y ... H15T10Y Index | ARM pools: constant-maturity Treasury |
| `COFI_REPL` | ECOFI Index | ARM pools: Enterprise 11th District COFI Replacement Index |
| `TBILL_6M`, `PRIME` | USGG6M Index, PRIME Index | ARM pools: 6-month Treasury bill, WSJ Prime Rate |

`deal.indices()` lists the indices a deal depends on, with the classes on each and the printed indices that now fall back to it. An index a floating class accrues on has required True. An index only the deal's ARM pools reset on has required False, with the groups holding those pools and the number of pools. `remic.indices()` lists every index the API knows.

**Supplying indices.** You never have to look up which indices a deal uses. Every cashflow call takes one `index=` argument, and the engine picks out the indices the deal needs. It ignores the rest, and fills any you left out. Each result records how every index was set, in `cf.index_used`, and a printed class shows it in its header.

| `index=` | What the engine does |
| --- | --- |
| left out, or `"current"` | Every index at today's level, held flat. The default |
| `{"SOFR30A": 3.65}` | Your level, held flat. Give any indices you have, more than the deal needs if you like |
| `{"SOFR30A": [3.65, 3.60, ...]}` | Your monthly levels: month 1 is the first payment month after the state month, as for a speed vector, and the last value carries on. A numpy array works too |
| `{"SOFR30A": {"2027-01": 3.4, "2027-07": 3.1}}` | A dated series keyed by payment month: each month takes the latest value dated at or before it |
| a function `f(name, months)` | Called once for each index the deal uses; returns a level or monthly levels. Suits Monte Carlo |
| `remic.Market(values, fill=...)` | Your values, plus a rule for the indices you left out (below) |

An index the deal uses that you did not give is filled by the `fill` rule. The default is `"current"`:

| `fill` | An index you did not give |
| --- | --- |
| `"current"` (default) | Today's level, held flat |
| `"basis"` | Follows the anchor index (SOFR30A unless you set `anchor=`), at today's spread to it |
| `"error"` | Stops the run and names the index |

`"basis"` is the usual Monte Carlo choice. You simulate one rate, and every other index moves with it, at a spread fixed at today's level. Under `"current"`, an index only ARM pools reset on is held at the level each group's own pools imply.

```python
cf = k.cashflows("2026-11-02", {"cpr": 8})                                  # today's levels
cf = k.cashflows("2026-11-02", {"cpr": 8}, {"SOFR30A": 3.65})               # SOFR30A given, the rest today's
cf = k.cashflows("2026-11-02", {"cpr": 8}, remic.Market({"SOFR30A": path}, fill="basis"))
cf.index_used
# {'SOFR30A': {'source': 'given', 'first': 3.64018},
#  'CMT_1Y': {'source': 'basis', 'from': 'SOFR30A', 'spread': -0.01819, 'first': 3.62199}}
```

**Today's levels.** `remic.current_indices()` shows the levels the engine fills in, each from your own latest files:

- **Floater indices** (SOFR30A, 1-month Term SOFR): the median, over plain floaters on the index, of the coupon the latest tapes paid less the class's margin.
- **ARM indices** (CMT, 6- and 12-month Term SOFR, COFI replacement): the median, over seasoned ARM pools on the index, of the pool's rate less its margin.
- **No floater and no pool:** the index is taken at the anchor's level.

```python
remic.current_indices()
# {'SOFR30A': {'level': 3.64319, 'as_of': '202610', 'from': 'floater coupons on the latest tapes'},
#  'TERM_SOFR_1M': {'level': 3.65245, ...}, 'CMT_1Y': {'level': 3.625, ..., 'from': 'ARM pool rates less margins (4957 pools)'},
#  'TERM_SOFR_12M': {'level': 3.58987, ...}, 'TERM_SOFR_6M': {'level': 3.69674, ...}, ...}
```

These are estimates. They lag the market by the one or two months the agencies take to publish, and an index on only a few pools is noisy. To use your own market levels, pass them in `index=`, as a dict, or a `remic.Market` filling only the gaps.

**Names.** Use the API's index names (SOFR30A, TERM\_SOFR\_1M, CMT\_1Y) or their tickers ('SOFR30A Index', 'TSFR1M'), in any case. A misspelt name stops the run and suggests the nearest. LIBOR is not an input: a LIBOR class accrues on its replacement plus the ISDA spread, which the engine adds, so you give SOFR30A.

**Published rates.** The API also keeps the published history of the rates and indices that deals and mortgage models refer to, each value with its date. `remic.update_index_data()` downloads them from free public sources into `rates.db` in your `REMIC_HOME`. The first run takes each series' whole history, about a minute; later runs take only what is new, so you can run it daily.

```python
remic.update_index_data()                              # what is new, every series
remic.index_history("SOFR30A", start="2026-10-26")
# [{'date': '2026-10-26', 'value': 3.89253}, {'date': '2026-10-27', 'value': 3.89355}, {'date': '2026-10-28', 'value': 3.89522}]
remic.index_level("CMT_1Y", "2026-10-25")              # the latest value on or before a date
# {'series': 'CMT_1Y', 'date': '2026-10-23', 'value': 4.44}
remic.index_history("COFI_REPL", start="2026-08-01")
# [{'date': '2026-08-01', 'value': 2.838, 'published': '2026-09-30'}]
remic.index_series()                                    # every series: source, terms, first and last date
```

| Series | What | Source | From |
| --- | --- | --- | --- |
| `SOFR`, `SOFR30A`, `SOFR90A`, `SOFR180A`, `SOFR_INDEX` | SOFR, its 30-, 90- and 180-day averages and its index | New York Fed | 2018; averages 2020 |
| `EFFR`, `OBFR`, `BGCR`, `TGCR` | Fed funds, overnight bank funding, general collateral rates | New York Fed | 2000, 2016, 2018 |
| `CMT_1M` to `CMT_30Y` | Constant maturity Treasury yields, 14 maturities | Treasury par yield curve | 1990; newer maturities from their start |
| `TBILL_4W` to `TBILL_1Y`; `_CE` | Treasury bills, bank discount basis; coupon equivalent | Treasury daily bill rates | 2002 |
| `CMT_1Y_MONTHLY`, `MTA` | Monthly 1-year CMT; the 12-month Treasury average | Computed from `CMT_1Y`, rounded as H.15 publishes | 1990 |
| `COFI_REPL`, `COFI_REPL_INST`, `COFI_FEDERAL` | COFI replacement indices (consumer, institutional); Federal COFI | Freddie Mac | 2022; 1976 |
| `PMMS_30Y`, `PMMS_15Y`, `PMMS_51ARM` | Weekly mortgage rates | Freddie Mac PMMS | 1971, 1991, 2005 to 2022 |
| `PRIME`; `OBMMI_...` | Bank prime rate; Optimal Blue's rate-lock mortgage indices (conforming, jumbo, FHA, VA, USDA, and conforming by FICO and LTV) | FRED: needs a free FRED API key in `FRED_API_KEY` | 1955; 2017 |

A daily value's date is the rate's effective date; a PMMS value's is the survey week; a monthly index's is the first of the month the rate is for, with the date it was `published` where the source gives one. Names are the same as in `index=`, or Bloomberg-style tickers, in any case. LIBOR is not kept, since it has ceased and the engine accrues a LIBOR class on its SOFR fallback. Neither is CME Term SOFR: CME licenses it, and there is no free source.

The published history does not change how a projection fills an index you leave out: that is still today's level, as above. To project on a published value, pass it: `index={"SOFR30A": remic.index_level("SOFR30A")["value"]}`. Each source's terms come with its data (`index_series()`, `terms`). New York Fed data is subject to its Terms of Use, and Treasury data is public domain. Freddie Mac's may be used with attribution, unaltered. Optimal Blue's indices are copyrighted: personal use, or Optimal Blue's permission. On the command line, `python3 -m remic rates` lists the series and `python3 -m remic rates MTA --from 2026-01-01` prints one.

## 10. Price and yield

Price and yield are computed on a class's cashflows, so each answer is tied to their settlement date and scenario, and nothing is passed twice.

```python
cf = k.cashflows(settle_date="2026-11-02", speed={"cpr": 8})
cf.price_yield(price=100.5)   # price -> yield
cf.price_yield(yld=5.0)       # yield -> price

f = remic.cusip("3136B5K95")                          # Fannie Mae 2019-053 FA, a floater
f.cashflows(settle_date="2026-11-02", speed={"cpr": 8}, index={"SOFR30A": 3.65}).price_yield(dm=45)   # discount margin in bp -> price

# several speeds at once
runs = [k.cashflows(settle_date="2026-11-02", speed={"cpr": s}) for s in (4, 8, 15, 25)]
remic.yield_table(runs, price=100.5)                  # yield, WAL, duration at each speed

# effective duration: your own view of speed against rates, one scenario each way
cf_down = k.cashflows(settle_date="2026-11-02", speed={"cpr": 12}, index={"SOFR30A": 3.40})   # rates 25 bp lower, faster
cf_up = k.cashflows(settle_date="2026-11-02", speed={"cpr": 6}, index={"SOFR30A": 3.90})      # rates 25 bp higher, slower
remic.effective_duration(cf_down, cf_up, yld=5.0, shift_bp=25)
```

**Conventions.** These follow agency MBS street practice.

- **Price** is clean, per 100 of the balance you own at settlement (a notional class's notional). Dirty price is clean plus accrued interest.
- **Cash** to the holder is interest paid in cash plus principal. An accrual class's accretion is not cash.
- **Discounting** is from each actual payment date, delay included, back to settlement, over 30/360 months at the monthly compounded yield.
- **Quoted yield** is the bond-equivalent yield, semi-annual, as Bloomberg's YT shows it: BEY = 2 x ((1 + m)^6 - 1), where m is the monthly yield. The monthly yield is returned beside it.
- **Discount margin** discounts each cashflow at the run's index value for its period plus the margin.
- **Durations and convexity** hold the cashflows fixed. Effective duration needs your own view of speed against rates: run the class under a lower-rate and a higher-rate scenario and pass both to `effective_duration`.

**Output.** `class`, `settle`, `face`, `notional`, `price`, `accrued_interest`, `dirty_price`, `yield`, `yield_monthly`, `wal`, `first_payment`, `last_payment`, `n_payments`, `modified_duration`, `macaulay_duration`, `convexity`, and for floaters `dm` and `index_at_settle`.

**Option-adjusted spread.** Discounting along rate paths is yours to write, and the example `examples/09_oas.py` does it end to end on `cashflows(paths=)` (section 7): 300 short-rate paths, the model of section 4 reading them, each path's cash discounted along its own rate plus a spread, the spread that prices the class at par, the option cost against the average path, effective duration and convexity from the paths shifted 50 bp, and the engine's time per path.

These price/yield conventions are our reading of market practice. Send corrections and we will update them.

## 11. Re-REMIC trees

A re-REMIC group holds classes of other deals; the tree calls show what each group holds, level by level, with current balances. Deal pages do not show these children, so use these calls when you need them.

```python
t = remic.deal("FRE:5615").tree_view(max_depth=8)   # or deal.group(7).tree_view()
print(remic.tree.render(t))                          # indented text
remic.tree.edges(t)                                  # flat parent -> child list, for drawing a graph
remic.cusip("3137HB6F6").holders()                   # which re-REMIC groups hold this class
```

Each group in the tree reports its kind (`loans`, `re-REMIC` or `mixed`), current balance, measured speed and, where listed, its validation summary. Each holding reports the held deal and class, CUSIP, the share of the class the group holds, the held balance now, the class factor, and a status:

| Status | Meaning |
| --- | --- |
| `ok` | The held class's group is expanded below it |
| `paid_off` | The held class has no balance this month |
| `cycle` | The held group is already on the path above |
| `depth_limit` | `max_depth` reached |
| `not_on_file` | The held deal or class is not in the deal database; the CUSIP is shown |

For the leaf groups whose collateral the speeds rest on, with their shares, use `group.leaves()`.

## 12. Validation summaries

A validated group is one whose modeled weighted average lives reproduce the prospectus's own decrement tables; the summaries show that comparison for the group and each class.

```python
d = remic.deal("FRE:4452")
d.validation()             # the deal's validated groups
d.group(3).validation()    # {'validated': True, 'cells': 25, 'ok': 25, 'tolerance_years': 0.25, 'classes': [...]}
d.cls("AK").validation()   # prospectus vs modeled WAL at each published speed
```

```
FRE:4452 AK (group 3)  WAL in years, prospectus vs model
    speed  prospectus   model   diff
        0       13.60   13.65  +0.05
      150        3.80    3.86  +0.06
      213        3.80    3.84  +0.04
      244        3.80    3.84  +0.04
      500        2.50    2.51  +0.01
```

**How a group is validated.** The model is run from the deal's issue date at each speed the prospectus publishes, and each class's WAL is compared with the printed one. A group is listed when every published column was scored and no more than two WALs differ by more than 0.25 years. Each group is tested on its own prospectus only: a re-REMIC group's collateral is rebuilt from its own tables, not from the deals it holds.

A group or class without a summary returns `None`.

Summaries come from the model layer shipped with each release (`model.db`, next to the deal database, or `remic.configure(model_db=...)`).

## 13. Waterfall logic

Each group's allocation rules are given as the model runs them, as a structure and as generated English; the text is written by our templates, not copied from the prospectus.

```python
g = remic.deal("GNM:2024-051").group(3)
print(g.waterfall_text())
```

```
GNM:2024-051 Group 3
Group 3 principal, paid
   50% to AF until retired.
   50% in this order:
      1. to PK, PM and PW, sequentially, until reduced to their scheduled balances.
      2. to QD until reduced to its scheduled balance.
      3. to QU until retired.
      4. to QD until retired (what remains after the schedules).
      5. to PK, PM and PW, sequentially, until retired (what remains after the schedules).
AS is a notional class: its notional balance is 100% of AF.
AF: SOFR30A + 0.5%, capped at 7%, floored at 0.5%.
PK: fixed 5%.
```

The text lists each source of cash (the group's principal, a subgroup's principal, an accrual class's interest added to its balance), the order and stopping rule of each step, what each notional class follows, and each class's coupon rule.

**The structure.** `g.waterfall()` returns the same rules as data, the same shape for all three agencies:

| Node | Meaning |
| --- | --- |
| `sequential` | Classes paid one after another, each `until` a rule |
| `pro_rata` | Classes paid in proportion to their balances |
| `in_order` | Steps, each before the next |
| `split` | The amount divided by percentages |
| `condition` | Paid only while or once a condition holds: a date, classes retired, an aggregate schedule, a dollar cap, a collateral balance test |
| `date_switch` | One rule before a date, another after |

`until` is `retired`, `scheduled_balance`, `remaining` (what is left after the schedules, until retired) or `floor`.

**A class's role.** `cls.role()` returns the steps that pay the class, which classes share them, where an accrual class's accretion goes, what a notional class follows, and its coupon rule.

## 14. Command line

The same calls are available from a terminal; KEY is a CUSIP or an agency-qualified deal id.

| Command | What it prints |
| --- | --- |
| `python3 -m remic lookup CUSIP` | Deal, class and group of a CUSIP |
| `python3 -m remic page KEY` | The deal page, or the class page for a CUSIP |
| `python3 -m remic class CUSIP` | The class page |
| `python3 -m remic summary KEY` | The deal summary as JSON |
| `python3 -m remic collateral KEY [--json]` | The collateral of the CUSIP's group, or of every group of a deal |
| `python3 -m remic components KEY` | The collateral components a speed can be set on, with their keys and characteristics; --loans lists a pool's rep lines |
| `python3 -m remic speeds KEY` | Own, cohort and own-pool speeds of the group (or every group) |
| `python3 -m remic cashflow KEY --settle 2026-11-30 --cpr 8 --index SOFR30A=3.65` | Dated rows of the class; for a deal id, one line per group's collateral (`--group N` for a group's rows); `--psa`, `--smm`, `--json` |
| `python3 -m remic price_yield CUSIP --settle D --cpr 8 --index SOFR30A=3.65 --price 99.5` | Yield, WAL and durations; `--yield Y` or `--dm BP` instead of a price |
| `python3 -m remic yield_table CUSIP --settle D --cpr 4,8,15,25 --index SOFR30A=3.65 --price 99.5` | Yield and WAL at several speeds |
| `python3 -m remic indices KEY` | The indices a deal needs |
| `python3 -m remic rules` | The payment-date rules |
| `python3 -m remic tree KEY --depth 3` | The re-REMIC tree as text |
| `python3 -m remic edges KEY` | The tree as a JSON edge list |
| `python3 -m remic holders CUSIP` | The groups holding a class |
| `python3 -m remic validation KEY` | Validated groups of a deal, or a class's WAL comparison |
| `python3 -m remic walk KEY`, `leaves KEY` | A group's branches; its leaf groups and shares |
| `python3 -m remic rates [NAME --from D --to D] [--update]` | The published rates on file, or one series' dated values; `--update` downloads what is new first (section 9) |

`cashflow`, `price_yield` and `yield_table` take indices as `--index NAME=RATE`, repeatable. An index you don't give is taken at today's level. `--index-fill basis` makes it follow SOFR30A at today's spread instead, and `--index-fill error` stops the command and names the index.

The state database has its own commands, `python3 -m statedb build` and `python3 -m statedb status`, described in Appendix A.

## 15. Performance

Speed is where the engine is going as much as where it is, so this section gives both: what a run costs today, and what the compiled engine, measured on prototypes against the current engine, delivers.

**Today.** A class's cashflows project only the groups the class is figured from, and each group's payment rules and pool amortization run compiled, for all three agencies. One path, at new speeds each time, after the deal has loaded:

| Class | Group | Earlier engine (October 28) | Now |
| --- | --- | --- | --- |
| Fannie Mae 2021-011 C | 2, three subgroups of pools | 20.7 ms | 3.7 ms |
| Ginnie Mae 2020-077 MA | 16 of 19, holding certificates of other deals | 257 ms | 24 ms |
| Freddie Mac 5690 SB | exchanged from groups 2 and 4 | 21.8 ms | 2.9 ms |
| Freddie Mac 3417 FA | 1 | 236 ms | 38 ms |
| Fannie Mae 2022-022 AB | 6, holding Freddie Mac certificates | 1,900 ms | 483 ms |

The slowest case left is a deep re-REMIC tree: Freddie Mac 5269 BA's collateral reaches 863 deals, and one path takes 2.8 s.

**Many paths at once.** `cashflows()` with `paths=` (section 7) runs every path through one pass of each group: your model called once per pool for all the paths, every pool of every path amortized in one compiled call across the processor's cores (an ARM pool on each path's own reset rates), and the group's payment rules run for all paths together, held deals included. 300 paths, each with its own rate paths and a prepayment model reading them (MacBook Air M5):

| Class | Collateral components | Per path, 300 paths in one call | 300 one-path calls, same model, per path |
| --- | --- | --- | --- |
| Fannie Mae 2021-011 C | 26 | 0.26 ms | 1.7 ms |
| Ginnie Mae 2020-077 MA | 184 in its group's tree | 1.1 ms | 9.4 ms |
| Freddie Mac 3417 FA | 801 in its group's tree | 18 ms | 66 ms |
| Freddie Mac 5217 C | 495 pools | 1.8 ms | 25 ms |
| Fannie Mae 2015-021 WF | 321 ARM pools | 3.1 ms | 27.5 ms |
| Ginnie Mae 2014-069 WF | 325 ARM pools | 2.2 ms | 20.6 ms |
| Freddie Mac 5155 F | 216 ARM pools | 2.5 ms | 21.4 ms |
| Ginnie Mae 2024-086 A | 248 multifamily loans | 2.3 ms | 89 ms |

Both columns are timed the same way, after the deal has loaded. The first four rows use the model of section 4 on one SOFR path per path; the ARM rows a toy model reading three rate paths of the user's (short, hybrid and fixed), with every index the ARM pools reset on following the short path, so each path's resets differ. A one-path call builds only the class it is asked for and what that class is figured from, coupons included; until October 31 it worked out every class of the group, and on 2020-077 MA with this model six other classes re-ran their held deals on every path (2.1 s a path). Each path of many is checked against its one-path call: 13,725 classes of 258 deals, four paths each, all within a cent, and since November 1 a further 2,853 classes of 51 deals, ARM groups of all three agencies among them, and 690 classes of 40 multifamily deals, all equal. The multifamily row uses the same toy model, one speed for the group on each path. A model written for one path at a time, through `remic.per_path`, gives up about half of the gain on the ARM groups (4.8, 4.2 and 3.6 ms a path). Freddie Mac 3417's and 5217's one-path figures are the mean of 30 calls; 5217 group 4, the Freddie Mac group with the most pools, runs its 300 paths in 0.54 s, about 0.2 s of it the model itself. With one speed per path, Freddie Mac 5269 BA, whose collateral reaches 863 deals, takes 0.66 s a path in a batch of 64 against 2.8 s one at a time. Many paths whose speeds would pass about a gigabyte run a chunk at a time. A model that gives every one of 5269's 23,544 collateral components its own speed still needs several gigabytes either way.

**The compiled engine.** Each group's payment rules are compiled once into a program that runs in C, in 64-bit arithmetic, together with the amortization of its pools. It is built into the package, so there is nothing extra to install. Groups of all three agencies run compiled today. In a test over 184 Fannie Mae and Ginnie Mae deals, 98.5% of group runs compiled, and over 300 Freddie Mac deals 99.7%, and every one gave the interpreter's balances to within a billionth of a dollar. The rest, a few rule types such as par curves and segment pots, stay on the interpreter. Running many paths at once, one per processor thread, is where the compiled program pays off most, as these prototype measurements show, checked to the cent on every class and every month over 300 random prepayment paths:

| Group | Payment rules | Current engine, per path | Compiled, per path |
| --- | --- | --- | --- |
| Fannie Mae 2025-114, group 1 | a PAC pair and an accrual class | 2.9 ms | 1.5 µs |
| Fannie Mae 2022-022, group 6 | 16 classes: a PAC schedule, two accrual classes, pro rata steps, splits over five subgroups | 1,851 ms (whole deal) | 7.8 µs |
| Fannie Mae 2022-029, group 2 | 20 classes: four accrual classes, nested splits, per-date dollar caps | 1,323 ms (whole deal) | 8.0 µs |
| Fannie Mae 2024-044 holding 2021-039 BT | a re-REMIC: the held deal's waterfall feeding the holder's | 2.8 s (both deals) | 10 µs |

The whole-deal figures include the other groups and the trees of certificates those groups hold; the compiled figure is the group's waterfall given its collateral, and the rest of the deal compiles the same way. A realistic Monte Carlo, 300 rate paths as a lookup grid, an S-curve prepayment model evaluated at every pool, path and month, discounting along each path and the average over paths, came to 2.5 ms for a single-pool group, 22 ms for a 16-class group over 55 pools and 0.5 s for 2,600 pools, all on the CPU. Model evaluation times pools is the cost; the waterfall, the discounting and the averaging are negligible beside it.

**GPUs.** A GPU helps on the pool-and-model stage of many-pool groups (8 times faster on 2,600 pools) and on heavy prepayment models, and not on waterfalls, where it is slower than the CPU cores below thousands of paths. Exact cashflows need 64-bit arithmetic, which NVIDIA GPUs provide and Apple's do not, so the compiled engine runs on the CPU cores on every machine, with the GPU as an option where it computes in 64-bit, or in 32-bit for statistics where dollars do not matter.

**Loan level.** Rep lines (section 7) keep loan-level modelling on the CPU: 3,940 lines reproduce a 51,644-loan projection to 0.001% of value and 0.002 years of WAL in a fifteenth of the time. On Freddie Mac's pools the same: the largest held Freddie Mac pool, 12,538 loans in 1,323 lines, and two others of 6,463 and 6,829 loans, come within 0.005% of value and 0.004 years of WAL of every loan run one by one, and a PAC/Z waterfall's classes on them within 0.05 of a point, where a single pool-level row misses by 0.3% to 0.6% of value and up to 2.9 points on the Z.

The timings are on a MacBook Air (Apple M5); yours will differ.

## 16. Approximations and scope

A few cases are approximated or not yet covered; where a projection approximates, the class's `note` says so.

- **Classes without cashflows.** A small share of outstanding classes, mostly older Freddie exchange classes whose combinations were not read, are not projected: `k.cashflows()` raises `ProjectionError` saying why. So is a class whose balance at the state month is not in your class factor files, such as a Freddie 75-day class when the state month is the first month your files cover: the error names its group and the first month on file, and the group runs from the next state month. A class the deal has issued but not yet paid at the state month starts at its face.
- **Collateral not on file.** A group whose collateral the prospectus does not describe is projected as a pass-through of its classes at the highest class coupon plus 0.50%, and every class in it carries a note.
- **Unread coupon rules.** A small number of classes have no coupon rule read: mostly Ginnie multifamily WAC and IO classes with one-off formulas, plus a few Fannie Mae and Freddie Mac floaters and inverses; they are projected at their latest reported coupon, with a `note`.
- **Speed-keyed structures.** Jump and gate rules tied to a single prepayment speed use the scenario's average CPR over the first 60 months; Ginnie multifamily groups take one flat CPR from a vector.
- **Not supported.** Ginnie reverse-mortgage (HECM) REMICs.
- **Pool balances inside a sized subgroup.** `pools()` shares a group's current balance among its listed pools by listed balance times current factor; the engine sizes a subgroup from the circular's assumed rows, aged, when the pool files do not add up to the group, so a pool's balance as a collateral component can differ from its `balance_now` (Fannie Mae 2021-011 group 2: BM5024 is 3,733,968 in `pools()` and 6,364,633 as a component). The exact split needs each pool's factor at the deal's closing, which the agencies' monthly files do not carry (section 5.2).

## Appendix A. Monthly updates

The state database is built from agency files you download yourself each month. Put them, as downloaded, in the `updates` folder under your `REMIC_HOME`, then run `python3 -m statedb build`. Zipped files are fine. Don't rename them: the build recognises each file by its name. A build reads only files it has not seen before, so you can run it after each download. A Python session that is already running keeps the old month until you call `remic.clear_caches()` or start it again.

**How many months to keep.** The most recent month is all you need for current balances, factors, pools and cashflows. Older months are used only for historical speeds: the measured group, pool and cohort speeds in section 6. If you don't use those, download just the latest month of each file. Speeds need consecutive months of every file family:

| Speed window | Consecutive months needed |
| --- | --- |
| 1-month CPR | 2 |
| 3-month CPR | 4 |
| 6-month CPR | 7 |
| 12-month CPR | 13 |

For historical speeds, start with the last 13 months of each required file, then add each new month as it comes out. A missing month stops every window that spans it, and the API leaves those speeds empty rather than guessing. Without the history, every speed is empty, and projections still run on the speeds you pass. The supplemental and multifamily files are read for the latest month only, so older ones can be deleted.

**When the files come out.** Fannie Mae and Freddie Mac publish on the 4th business day. Ginnie Mae publishes its pool files on the 6th business day and its class factors in the middle of the month, so a Ginnie month is complete only after about the 18th:

| When | What |
| --- | --- |
| 4th business day, 4:30 pm ET | Fannie Mae and Freddie Mac class factors and pool files |
| 6th business day | Ginnie Mae pool files |
| 8th business day | Freddie Mac strip and giant factors for Ginnie Mae collateral (`SFYYMM09`) |
| 1 business day before the 16th | Ginnie Mae `remic1` |
| 2 business days before the 20th | Ginnie Mae `remic2` |

No files come out on Federal Reserve holidays; the release moves to the next business day.

**Ginnie Mae.** From [Ginnie Mae's Disclosure Data Download](https://bulk.ginniemae.gov/). Downloads need a Disclosure Data Download account ([sign-in](https://www.ginniemae.gov/disclosure/download-login)). A Ginnie file's label is the month before it pays: the 202608 files describe the September distribution.

| File | What it is | Needed for |
| --- | --- | --- |
| `remic1_YYYYMM` | REMIC class factors for deals backed by Ginnie I, paying on the 16th to 19th | Required |
| `remic2_YYYYMM` | REMIC class factors for deals backed by Ginnie II, paying on the 20th or later | Required |
| `monthlySFPS_YYYYMM` | Single-family pool statistics | Pools, pool and cohort speeds |
| `monthlySFS_YYYYMM` | Single-family pool supplemental: each pool's mix, and ARM pools' reset terms | Optional, latest month only |
| `mfplmon4_YYYYMM` | Multifamily pools and loans | Optional, latest month only |

**Fannie Mae.** From [PoolTalk](https://mbsdisclosure.fanniemae.com/PoolTalk2/index.html), which needs a free registration. Fannie keeps its monthly files from June 2019 on ([FAQ](https://capitalmarkets.fanniemae.com/sites/capmrkt/files/2023-03/single-family-mbs-disclosures-faqs.pdf), Q15).

| File | What it is | Needed for |
| --- | --- | --- |
| `FNM_REMIC_YYYYMM_DD` | REMIC class factors; `DD` is the release day | Required |
| `FNM_MF_YYYYMM` | MBS pool factors | Pools, pool and cohort speeds |
| `FNM_MS_YYYYMM` | Pool supplemental: each pool's mix | Optional, latest month only |
| `FNM_MLLD_YYYYMM` | Loan-level file: every loan in MBS issued since 2013 | Optional, latest month only: the loans behind your deals' pools (`statedb loans`) |
| `fuYYMMDD` | Freddie Mac's loan-level file: every loan in PCs issued since December 2005, the same layout | Optional, latest month only, as FNM\_MLLD (statedb loans) |

**Freddie Mac.** From [Freddie Mac's disclosure files](https://capitalmarkets.freddiemac.com/mbs/security-lookup/off-platform). The day in each name (`05`, `09`) is part of the name Freddie gives the file ([file directory](https://capitalmarkets.freddiemac.com/mbs/docs/FRE_Disclosure_File_Single_Security_Dispositions_External.pdf)).

| File | What it is | Needed for |
| --- | --- | --- |
| `GTYYMM05` | REMIC class factors | Required |
| `wjYYMM05` | 55-day REMIC class factors | Required |
| `FTYYMM05` | 75-day REMIC class factors | Required |
| `MDYYMM05` | Multifamily REMIC class factors | Required for multifamily deals |
| `SFYYMM05`, `SFYYMM09` | Factors for the older REMIC series (176 to 486) and for strips: Gold and 75-day strips (`05`), Ginnie strips and giants (`09`) | Required |
| `fdYYMM05` | Pool factors | Pools, pool and cohort speeds |
| `fqYYMM05` | Pool supplemental: each pool's mix | Optional, latest month only |
| `wlYYMM05` | 55-day component factors | Not read yet; keep it with `wj` |

Pool files before April 2026 leave out ARM, modified and reinstated pools, which Freddie published separately until then ([disclosure guide](https://capitalmarkets.freddiemac.com/mbs/docs/disclosure_guide.pdf)).

**Published rates.** Rates and indices (SOFR, Treasury yields, COFI, mortgage rates) are not in the agency files. `python3 -m statedb rates update`, or `remic.update_index_data()`, downloads what is new from the New York Fed, the Treasury and Freddie Mac (section 9), one request at a time. It needs no files in `updates`, and it writes its own `rates.db`, so it can run on any day. Prime and Optimal Blue's indices come through FRED's API, which needs a free key from the St. Louis Fed in the environment variable `FRED_API_KEY`; without one they are skipped.

**Loan-level files.** Fannie Mae's monthly loan-level file, `FNM_MLLD_YYYYMM` from PoolTalk (business day 4), lists every loan in MBS issued since January 2013 with its balance, rates, age, remaining term, LTV, DTI, FICO, purpose, occupancy, property type, channel, state, servicer and delinquency: about 15 million loans and 5 GB a month. Put it in `updates` like the other files and run `python3 -m statedb loans build`: it keeps only the loans behind the pools your deals hold (about 4 million, one month, 84 seconds on the MacBook Air of the timings above) in `loans.db` in your `REMIC_HOME`, a separate file replaced each month. A Mega or Super has no loan rows of its own; its loans sit under the pools it holds. `python3 -m statedb loans status` and `python3 -m statedb loans show POOL` report what is on file. Freddie Mac's monthly loan-level file, fuYYMMDD, from its data-files site (you sign in there; business day 4), has the same layout for every loan in PCs issued since December 2005: about 13 million loans, 0.5 GB zipped and 4.6 GB unzipped. Put it in updates beside Fannie Mae's: loans build loads each agency's newest file (--agency FNM or FRE for one), and a build of one leaves the other's loans in place. Freddie Mac's October 2026 file gave 1.5 million loans behind 52,063 held pools in 47 seconds, every pool's loan count and balance matching its pool file. Freddie Mac's Supers and Giants (SD, G0 and the like) have no loan rows of their own, as Fannie Mae's Megas and Supers have none. Ginnie Mae's loan-level file is not read yet.

**Checking what you have.** `python3 -m statedb status` lists each file family on hand, the latest month of each, and any family that is behind the others.

**Using an AI agent for the downloads.** An AI coding agent can do the monthly routine for you: work out which months are missing, fetch them, put them in `updates` and run the build. Give it the rules up front. A prompt like this one works as a starting point; change the folder and months to suit:

```text
Each month, bring my REMIC_HOME/updates folder up to date with the agency files
listed in Appendix A of the REMIC API User's Guide (required files, plus the optional
supplemental files). REMIC_HOME is ~/remic_home.

1. Run `python3 -m statedb status` and list which files are missing for the last
   13 months, per agency. Show me the list before downloading anything.
2. Download only from the agencies' own sites named in Appendix A. Fetch one file at
   a time, pause a few seconds between files, and stop if a site returns an error or
   asks you to slow down. Never download in parallel or in bulk loops.
3. Where a site needs me to sign in, stop and let me sign in in my own browser.
   Never ask me for a password, and never store one.
4. If a site blocks automated access, stop and tell me which files to download by
   hand. Do not try to get around the block.
5. Keep each file exactly as downloaded (name and zip). Do not rename, edit or unzip.
6. When the files are in place, run `python3 -m statedb build`, then
   `python3 -m statedb status`, and report what was added and anything still missing.
```

A few things to keep in mind:

- **Each agency's terms apply to you.** You are responsible for following each agency's terms of use, whoever or whatever does the downloading. Read them before you automate anything: some sites limit or forbid automated access, and bulk or feed access may need a separate agreement (Freddie Mac's [data subscriptions](https://capitalmarkets.freddiemac.com/mbs/info-requests/data-subscriptions), for example).
- **Your account stays yours.** Sign in yourself. Don't give an agent your password, and don't let it sign in or create accounts for you.
- **Go slowly.** One file at a time, with pauses, is how a person would download them, and it keeps you within the sites' limits. Stop on errors rather than retrying in a loop.
- **The files are for your own use.** This guide does not give you any right to the agencies' data or to redistribute it. Check the agencies' terms before sharing files or anything derived from them.
- **Check the result.** An agent can make mistakes. Read its report and the `statedb status` output before relying on a month's numbers.

We don't run, endorse or support automated access to the agencies' sites. Using an agent for it is your choice and your responsibility.
