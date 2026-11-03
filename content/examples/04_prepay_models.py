"""4. Prepayment speeds: a model function called on every pool, the forms a
speed can take, setting speeds by hand on particular collateral components, and the checks
that show the speeds reach the right classes.

Guide section 7 (Cashflow projections: Speed, Your prepayment model, Setting
speeds by hand, Which collateral is behind a class, A re-REMIC's components).
Figures in the comments are as of state month 202609.

    REMIC_HOME=/path/to/home python3 examples/04_prepay_models.py
"""
import warnings

import numpy as np

import remic

S = "2026-11-02"

# -- a model is a function of a pool; pass the function itself as the speed
MORTGAGE_RATE = 7.0                                          # today's 30-year mortgage rate, percent
AGENCY = {"FNM": 1.0, "FRE": 1.0, "GNM": 1.2}                # Fannie Mae and Freddie Mac pools alike; Ginnie Mae about 20% faster

def my_model(p):                                             # section 4's model: refinancing incentive, seasoning, agency
    incentive = p["wac_now"] - MORTGAGE_RATE                 # the pool's rate less what its borrowers could refinance into
    level = np.interp(incentive, [-0.5, 0, 1, 2], [7.5, 12.5, 25, 40])   # S-curve: CPR 50 bp out of the money, at the money, 100 and 200 bp in
    age = (p["wala_now"] or 0) + np.arange(1, 361)           # loan age in each projected month
    aging = np.interp(age, [0, 12, 60, 120], [0, 1, 1, 0.5])  # seasoning: ramps in over 12 months, full to 60, fades to half by 120
    return {"cpr": level * aging * AGENCY.get(p["pool_agency"], 1.0)}   # a CPR vector: month 1 is the next payment

k = remic.cusip("3136BWZ66")                                 # Fannie Mae 2025-060 BP
print("BP: WAL", round(k.cashflows(settle_date=S, speed=my_model).wal(), 2), "years under my_model,",
      round(k.cashflows(settle_date=S, speed={"cpr": 8}).wal(), 2), "at a flat 8%")
for u in k.collateral_components()[:3]:                           # the model's inputs, and its CPR in months 1 and 120
    v = my_model(u)["cpr"]
    print(f"  {u['key']}: {u['pool_agency']} wac {u['wac_now']}, age {u['wala_now']} -> CPR {v[0]:.1f} in month 1, {v[119]:.1f} by month 120")

# -- the pool the model receives is a collateral component, with the same keys for every pool
d = remic.deal("FNM:2021-011")                               # group 2: 25 pools in subgroups 2A, 2B and 2C
u = d.collateral_components()[0]
print("a component:", {x: u[x] for x in ("key", "kind", "subgroup", "balance_now", "wac_now", "wam_now", "wala_now", "level", "share")})

# -- the same model on a whole deal: each class of FNM:2021-011 from one run of its pools
for name in ("D", "BA", "C"):
    cf = d.cls(name).cashflows(settle_date=S, speed=my_model)
    print(f"{name}: WAL {cf.wal():.2f} years, unretired {cf.rows()[-1]['ending_balance']:,.0f}")

# -- using the disclosures: loan size, credit and mix from the agencies' pool files
def loan_attr_model(p):
    cpr = 6 + 4 * max(0.0, p["wac_now"] - 3.5)
    a = p["attributes"] or {}                                # pool file: loan size, credit, servicer, ...
    m = p["mix"] or {}                                       # supplemental file: % of balance by value
    if (a.get("avg_loan_amount") or 0) > 400_000:
        cpr *= 1.25                                          # larger loans refinance sooner
    if (a.get("fico") or 999) < 700:
        cpr *= 0.85
    cpr *= 1 - 0.5 * m.get("occupancy", {}).get("I", 0.0) / 100   # investor loans pay slower
    return {"cpr": cpr}

print("BP: WAL", round(k.cashflows(settle_date=S, speed=loan_attr_model).wal(), 2), "under loan_attr_model")   # 2.38

# -- a Ginnie Mae multifamily group is one component: the model sees its loans together
def mf_model(p):
    if not p["loans"]:
        return None                                          # not multifamily: left to the default
    y, m = int(p["as_of"][:4]), int(p["as_of"][4:6])
    loans = [x for x in p["loans"] if x["now"] and x["now"]["upb"]]
    tot = sum(x["now"]["upb"] for x in loans)
    cpr = []
    for t in range(1, 361):                                  # 1% CPR while a loan's prepayment premium runs, 15% after
        ym = f"{y + (m + t - 1) // 12}-{(m + t - 1) % 12 + 1:02d}"
        free = sum(x["now"]["upb"] for x in loans if (x["now"]["premium_end"] or "")[:7] <= ym)
        cpr.append(1 + 14 * free / tot)
    return {"cpr": cpr}

a = remic.deal("GNM:2024-036").cls("A")
print("GNM:2024-036 A: WAL", round(a.cashflows(settle_date=S, speed=mf_model).wal(), 2), "under mf_model,",
      round(a.cashflows(settle_date=S, speed={"cpr": 8}).wal(), 2), "at a flat 8%")           # 10.35, 4.13

# -- the forms a speed can take; the convention is always named
for sp in ({"cpr": 8}, {"smm": 0.006924}, {"psa": 150}, {"cpr": [6, 7, 8, 9, 10]}):
    print(f"  {str(sp):28} WAL {k.cashflows(settle_date=S, speed=sp).wal():.2f}")              # 8% CPR and SMM 0.006924 agree
try:
    k.cashflows(settle_date=S, speed=8)
except (TypeError, ValueError) as e:
    print("a bare number:", str(e)[:80])
with warnings.catch_warnings(record=True) as w:              # a value that looks like another convention warns
    warnings.simplefilter("always")
    k.cashflows(settle_date=S, speed={"cpr": 0.08})
    print("warning:", str(w[0].message)[:90] if w else None)

# -- setting speeds by hand: the components behind a class, and remic.Speeds
kc = d.cls("C")
comps = kc.collateral_components()                                # 25 pools
sp = remic.Speeds(default={"cpr": 8})
sp["FNM:2021-011/2/pool:BM5024"] = {"cpr": 12}               # one pool, a constant
sp["FNM:2021-011/2/2B"] = {"cpr": [6, 7, 8, 9, 10]}          # a subgroup, a vector
sp.assign(comps, lambda x: x["wac"] > 4.0, {"psa": 150})     # every pool meeting a rule
print("C: WAL", round(kc.cashflows(settle_date=S, speed=sp).wal(), 2), "with hand-set speeds")
sp = remic.Speeds.from_model(my_model, d.collateral_components(), default={"cpr": 8})   # a model's speeds, to inspect first
print("from_model keys:", len(sp.keys()) if hasattr(sp, "keys") else "n/a")

# -- two checks: every pool at 8% is the group at 8%; only subgroup 2C's pools faster moves C, not D
flat = kc.cashflows(settle_date=S, speed={"cpr": 8})
every = kc.cashflows(settle_date=S, speed=remic.Speeds(**{x["key"]: {"cpr": 8} for x in comps}))
print("every pool at 8 == flat 8:", every.principal() == flat.principal())
sp = remic.Speeds(default={"cpr": 8})
sp["FNM:2021-011/2/2C"] = {"cpr": 30}
for name in ("C", "D"):
    print(f"  {name}: {d.cls(name).cashflows(settle_date=S, speed={'cpr': 8}).wal():.2f} -> "
          f"{d.cls(name).cashflows(settle_date=S, speed=sp).wal():.2f} with 2C at 30%")      # C 7.38 -> 2.67, D 6.83 -> 6.83

# -- any class: an exchange class made from classes in two groups
dd = remic.deal("FRE:5690")
sb = dd.cls("SB")                                            # an inverse IO exchanged for BS (group 2) and DS (group 4)
print("SB group", sb.group, "| draws on", sb.groups(), "|", len(sb.collateral_components()), "components | R draws on", dd.cls("R").groups())
for name in ("SB", "BF", "DF"):
    cf = dd.cls(name).cashflows(settle_date=S, speed=my_model, index={"SOFR30A": 3.65})
    print(f"  {name}: interest {cf.totals()['interest']:,.0f}", f"WAL {cf.wal():.2f}" if cf.wal() else "(notional)")

# -- a re-REMIC: the components are the leaf groups' pools, keyed as feeding this top group
kk = remic.cusip("3136BRWW3")                                # Fannie Mae 2024-020 K
comps = kk.collateral_components()
print("K:", len(comps), "components; one key:", comps[0]["key"])
sp = remic.Speeds(**{x["key"]: my_model(x) for x in comps})
print("K: WAL", round(kk.cashflows(settle_date=S, speed=sp).wal(), 2), "under my_model,",
      round(kk.cashflows(settle_date=S, speed={"cpr": 8}).wal(), 2), "at a flat 8%")          # 4.84, 3.85
sp = remic.Speeds(default={"cpr": 8})
sp["FNM:2024-020/2>FRE:4016/8"] = {"cpr": 25}                # one whole leaf group, tagged for this top group
print("K: WAL", round(kk.cashflows(settle_date=S, speed=sp).wal(), 2), "with FRE:4016 G8 at 25%")
print("speed keys:", [(x["key"], x["share"]) for x in kk.group.speed_keys()[:4]])
