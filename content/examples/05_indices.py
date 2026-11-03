"""5. Floating-rate classes and indices: a class's coupon rule, every way to
supply index levels, today's levels, ARM collateral resetting on an index
path, and a re-REMIC's held coupons.

Guide sections 9 (Floating-rate classes and indices) and 5.3 (Adjustable-rate
collateral). Figures in the comments are as of state month 202609.

    REMIC_HOME=/path/to/home python3 examples/05_indices.py
"""

import remic

S = "2026-11-02"

# -- the coupon rule, and the coupon at an index value
k = remic.deal("FNM:2025-060").cls("FA")
t = k.rate_terms()
print({x: t.get(x) for x in ("rule", "effective_index", "const", "mult", "cap", "floor", "delay_days")})
print("FA at SOFR30A 3.65:", k.rate(3.65))                   # 5.0
print("a fixed class has no rule:", remic.deal("FNM:2025-060").cls("BP").rate_terms())

# -- the indices a deal depends on, and today's levels the engine fills in
d = remic.deal("FNM:2019-053")
print("deal indices:", [(e["index"], e["ticker"], "required" if e["required"] else "optional", e["classes"]) for e in d.indices()])
cur = remic.current_indices()
print("today's levels:", {x: (v["level"], v["as_of"]) for x, v in cur.items() if x in ("SOFR30A", "TERM_SOFR_1M", "CMT_1Y")})

# -- every way to pass index=; each result says how each index was set
fa = d.cls("FA")
forms = [("left out", None),
         ("a level", {"SOFR30A": 3.65}),
         ("monthly levels", {"SOFR30A": [3.65, 3.60, 3.55]}),                # month 1 = the first payment month after the state month
         ("a dated series", {"SOFR30A": {"2027-01": 3.4, "2027-07": 3.1}}),  # keyed by payment month
         ("a function", lambda name, months: 3.5),
         ("a ticker, any case", {"sofr30a index": 3.65}),
         ("Market, fill=basis", remic.Market({"SOFR30A": 3.65}, fill="basis"))]
for label, idx in forms:
    cf = fa.cashflows(S, {"cpr": 8}, idx)
    print(f"  {label:20} FA coupon, first 3 payments: {[round(c, 3) for c in cf.coupon()[:3]]}  index_used: {cf.index_used['SOFR30A']}")
try:
    fa.cashflows(S, {"cpr": 8}, {"SOFR3OA": 3.65})           # a misspelt name stops the run and suggests the nearest
except ValueError as e:
    print("misspelt:", str(e)[:90])
try:
    fa.cashflows(S, {"cpr": 8}, remic.Market({}, fill="error"))   # fill="error": a missing index stops the run
except ValueError as e:
    print("fill=error:", str(e)[:90])

# -- a LIBOR class accrues on its replacement: you give SOFR30A, the engine adds the spread
f = remic.cusip("3136B5K95")                                 # Fannie Mae 2019-053 FA, printed as 1-month LIBOR
t = f.rate_terms()
print("printed index", t["index_printed"], "-> effective", t["effective_index"], "+", t["fallback_adj"], "|", t["formula_text"])

# -- ARM collateral (section 5.3): the pools' reset terms, and the optional ARM indices
d = remic.deal("FNM:2024-003")
pool = next(q for q in d.group(1).collateral().pools() if q["arm"] and q["arm"]["index"] == "TERM_SOFR_12M")
print(pool["cusip"], pool["wac_now"], pool["pass_through_rate"],
      {x: pool["arm"][x] for x in ("index", "index_description", "mortgage_margin", "mbs_margin", "months_to_next_reset", "next_reset", "life_ceiling")})
for e in d.indices():
    print(" ", e["index"], "required" if e["required"] else "optional", e["classes"], e["groups"], e.get("pools"))
k = d.cls("AI")                                              # an IO on group 1's excess interest over AF
print("AI needs", k.indices_needed(), "| ARM indices behind it", k.arm_indices())
up = [3.6 + 0.1 * m for m in range(24)] + [6.0]              # 12-month Term SOFR rising from 3.6% to 6% over two years
for idx in ({"SOFR30A": 3.65},                               # ARM indices not given: held at the level the pools imply
            {"SOFR30A": 3.65, "TERM_SOFR_12M": 2.0},
            {"SOFR30A": 3.65, "TERM_SOFR_12M": up}):
    cf = k.cashflows(settle_date=S, speed={"cpr": 10}, index=idx)
    print("  AI coupons months 1,7,13,19,25,37:", [round(cf.coupon()[m - 1], 3) for m in (1, 7, 13, 19, 25, 37)], f"total interest {sum(cf.interest()):,.0f}")

# -- a Ginnie Mae ARM group on 1-year CMT: WI is Group 5's WACR less the rate of WF
w = remic.deal("GNM:2014-069").cls("WI")
print("WI needs", w.indices_needed(), "| ARM indices", w.arm_indices())
for idx in ({"SOFR30A": 3.65}, {"SOFR30A": 3.65, "CMT_1Y": 6.0}):
    cf = w.cashflows(settle_date=S, speed={"cpr": 10}, index=idx)
    # held flat, then CMT at 6%: the pools reset once a year in October, January, April or July (the
    # supplemental file's dates), each step within its 1% annual cap, paid from the month after the reset:
    # from a December first payment, the January pools' step shows in February (month 3), April's in May (6), July's in August (9)
    print("  WI coupons months 1,3,6,9,12,24,36:", [round(cf.coupon()[m - 1], 3) for m in (1, 3, 6, 9, 12, 24, 36)])

# -- a re-REMIC follows the held certificates' own coupons under the same scenario
ti = remic.deal("FNM:2018-018").cls("TI")                    # excess of held inverse IOs over ST
for s in (1.0, 3.65, 6.0):
    print("  TI coupon at SOFR30A", s, "->", round(ti.cashflows(settle_date=S, speed={"cpr": 10}, index={"SOFR30A": s}).coupon()[11], 3))   # 0.087, 0.087, 0.073

# -- a Ginnie Mae formula class: the rule as text
print(remic.deal("GNM:2014-088").cls("IA").rate_terms()["formula_text"])
