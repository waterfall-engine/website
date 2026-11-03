"""2. What is behind a group: pools, the loans behind them (size, credit,
purpose, occupancy, geography, delinquency), subgroups, a re-REMIC's
look-through, the collateral components a speed can be set on, and how fast the collateral
has paid.

Guide sections 5.2 (Collateral and pools) and 6 (Current state and speeds).
Figures in the comments are as of state month 202609.

    REMIC_HOME=/path/to/home python3 examples/02_collateral.py
"""
from collections import defaultdict

import remic

# -- a Fannie Mae group backed by 25 listed pools in three subgroups
d = remic.deal("FNM:2021-011")
col = d.group(2).collateral()
print(col)                                                   # the collateral page: issuance, subgroups, current, first pools
print("kind", col.kind, "| program", col.program, "| at issuance WAC", col.wac, "WAM", col.wam, "WALA", col.wala)
print("now:", col.current())                                 # balance, factor, WAC, WAM, WALA and their basis
print("agency", col.agency, "| types:", {x: col.types()[x] for x in ("agency", "program", "term", "rate_type", "loan_type")})
gc = remic.deal("GNM:2024-003").group(6).collateral()        # a Ginnie Mae group: program, issue type and loan types from the pool files
print("GNM:2024-003 G6:", gc.program, "|", {x: gc.types()[x] for x in ("issue_type", "loan_type")})

# -- the loans behind the group: the pool files' attributes added up (balance-weighted), and the mix in the agency's codes
a = col.attributes()
print("loans:", {x: a[x] for x in ("loan_count", "avg_loan_amount", "ltv", "cltv", "dti", "fico", "tpo_pct", "invol_pct", "coverage", "as_of")})
print("servicers:", dict(list(a["servicers"].items())[:3]))
gm = col.mix()                                               # the group's pools added up, weighted by current balance
print("mix:", {x: gm[x] for x in ("purpose", "occupancy", "first_time_buyer", "mi")}, "| coverage", gm["coverage"])
print("delinquent 30+ days:", round(100 - gm["delinquency"].get("0", 0), 2), "% | top states:", dict(list(gm["state"].items())[:3]))
print("medians:", {x: gm["quartiles"][x] for x in ("loan_amount", "fico", "ltv", "dti", "age")})
print("in words:", remic.pooltypes.mix_label("FNM", "purpose", "N"), "|", remic.pooltypes.mix_summary(col.agency, gm))
ga = gc.attributes()                                         # the Ginnie Mae group: FHA/VA loans look different
print("GNM:2024-003 G6 loans:", {x: ga.get(x) for x in ("loan_count", "avg_loan_amount", "ltv", "dti", "fico", "invol_pct")})
print("GNM:2024-003 G6 mix:", {x: gc.mix()[x] for x in ("loan_type", "delinquency")}, "| medians:", {x: gc.mix()["quartiles"][x] for x in ("loan_amount", "fico", "ltv", "dti")})
print("in words:", remic.pooltypes.mix_summary("GNM", gc.mix()))

# -- each pool: issuance figures, the agency's own figures now, what it discloses, and what kind of pool it is
p = col.pools()[0]
print({x: p[x] for x in ("key", "pool_id", "subgroup", "balance", "balance_now", "wac_now", "wam_now", "wala_now", "as_of", "basis", "paid_off")})
print("type:", {x: p[x] for x in ("pool_agency", "program", "pool_type", "term", "rate_type", "features")})
a = p["attributes"] or {}                                    # from the monthly pool file; None when the pool is not in your files
print("attributes:", {x: a.get(x) for x in ("loan_count", "avg_loan_amount", "ltv", "fico", "tpo_pct", "servicer")})
m = p["mix"]                                                 # from the supplemental file; None without it
print("mix:", None if m is None else {x: m.get(x) for x in ("purpose", "occupancy", "property_type", "channel")})

# -- walking the pools by subgroup
for sg in col.subgroups():
    pools = [q for q in col.pools() if q["subgroup"] == sg["subgroup"]]
    print(f"{sg['subgroup']}: {len(pools)} pools, {sum(q['balance_now'] or 0 for q in pools):,.0f} now")

# -- the collateral components a speed can be set on (section 7 uses them)
comps = col.components()
print(len(comps), "components; first key", comps[0]["key"], "| share", round(comps[0]["share"], 3))

# -- how fast it has paid (section 6): the group's own reading, pools like it, its own listed pools, pool by pool and by attribute
g = d.group(2)
print("group speeds:", g.speeds())                           # cpr1/3/6/12 in percent, with the basis
cs = g.cohort_speeds() or {}                                 # pools of the same agency, program, coupon and vintage
print("cohort speeds:", {x: cs.get(x) for x in ("label", "n_pools", "cpr1", "cpr3", "cpr6", "cpr12")})
ps = g.collateral_pool_speeds() or {}                        # the group's own listed pools, aggregated
print("own-pool speeds:", {x: ps.get(x) for x in ("n_pools", "coverage", "cpr1", "cpr3", "cpr6", "cpr12")})
print("history, last 3 months:", [(h["pay_month"], h.get("cpr1")) for h in g.speed_history()[-3:]])
rows = col.pool_speeds()                                     # each pool's own CPRs beside what it is, largest share first
for r in rows[:4]:
    print("pool speed:", {x: (round(r[x], 1) if isinstance(r[x], float) else r[x]) for x in ("pool_id", "share", "cpr1", "cpr3", "cpr6", "wac_now", "wala_now", "fico", "avg_loan_amount", "tpo_pct")})
for field in ("fico", "avg_loan_amount", "subgroup"):        # which pools pay fast, and what they look like
    for b in col.speeds_by(field):
        print(f"by {field}:", {x: (round(b[x], 1) if isinstance(b[x], float) else b[x]) for x in ("band", "n_pools", "share", "cpr1", "cpr3", "cpr6", "wac_now", "wala_now", "fico", "avg_loan_amount")})

# -- a re-REMIC group: the pools sit in other deals; components() walks down to them
k = remic.cusip("3136BRWW3")                                 # Fannie Mae 2024-020 K
rc = k.group.collateral()
print(rc)                                                    # held certificates, then the look-through to the leaf groups
print("look-through types:", {x: rc.types()[x] for x in ("basis", "agency", "program")})   # the leaf pools, weighted by this group's share
print("look-through loans:", {x: rc.attributes()[x] for x in ("basis", "loan_count", "avg_loan_amount", "ltv", "fico")})
comps = rc.components()                                           # 185 pools, keyed as feeding this top group
by_leaf = defaultdict(list)
for u in comps:
    by_leaf[(u["deal_id"], u["group"], u["level"])].append(u)
for (deal, grp, level), us in sorted(by_leaf.items(), key=lambda kv: -sum(u["share"] or 0 for u in kv[1]))[:5]:
    print(f"{level} down  {deal} G{grp}: {len(us)} pools, {sum(u['share'] or 0 for u in us):.1%} of the group")
print("one component:", {x: comps[0][x] for x in ("key", "pool_key", "level", "share", "basis")})

# -- a Ginnie Mae multifamily group: its loans, with each pool's record in the multifamily file
mf = remic.deal("GNM:2024-036").cls("A").group.collateral()
loans = mf.loans()
print(len(loans), "multifamily loans; first:", {x: loans[0].get(x) for x in ("pool_id", "balance", "rate", "penalty_end")},
      "| now:", None if not loans[0].get("now") else {x: loans[0]["now"].get(x) for x in ("upb", "premium_end", "months_delinquent")})

# -- the same on the command line: python3 -m remic collateral FNM:2021-011 [--json], python3 -m remic components 3136BRWW3
