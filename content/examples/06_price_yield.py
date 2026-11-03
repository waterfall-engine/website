"""6. Price and yield on a class's cashflows: price from yield, yield from
price, discount margin, a yield table across speeds, and effective duration.

Guide section 10 (Price and yield). Figures in the comments are as of state
month 202609.

    REMIC_HOME=/path/to/home python3 examples/06_price_yield.py
"""

import remic

S = "2026-11-02"

def show(label, py):
    print(f"{label:34}", {x: (round(v, 4) if isinstance(v, float) else v) for x, v in py.items()
                           if x in ("price", "yield", "dm", "wal", "modified_duration", "convexity", "accrued_interest", "dirty_price")})

# -- on one class's cashflows: the answer is tied to that settlement date and scenario
k = remic.cusip("3136BWZ66")                                 # Fannie Mae 2025-060 BP, a 5% PAC
cf = k.cashflows(settle_date=S, speed={"cpr": 8})
show("price 100.5 -> yield", cf.price_yield(price=100.5))
show("yield 5.0 -> price", cf.price_yield(yld=5.0))
print("full output keys:", sorted(cf.price_yield(price=100.5)))

# -- a floater: discount margin in basis points
f = remic.cusip("3136B5K95")                                 # Fannie Mae 2019-053 FA
cff = f.cashflows(settle_date=S, speed={"cpr": 8}, index={"SOFR30A": 3.65})
show("FA dm 45 -> price", cff.price_yield(dm=45))
show("FA price 99.5 -> dm", cff.price_yield(price=99.5))

# -- several speeds at once
runs = [k.cashflows(settle_date=S, speed={"cpr": s}) for s in (4, 8, 15, 25)]
for row in remic.yield_table(runs, price=100.5):
    print("  ", {x: (round(v, 3) if isinstance(v, float) else v) for x, v in row.items()})

# -- effective duration: your own view of speed against rates, one scenario each way
cf_down = k.cashflows(settle_date=S, speed={"cpr": 12}, index={"SOFR30A": 3.40})   # rates 25 bp lower, faster
cf_up = k.cashflows(settle_date=S, speed={"cpr": 6}, index={"SOFR30A": 3.90})      # rates 25 bp higher, slower
print("effective duration:", {x: (round(v, 4) if isinstance(v, float) else v)
                              for x, v in remic.effective_duration(cf_down, cf_up, yld=5.0, shift_bp=25).items()})

# -- the same on the command line:
#   python3 -m remic price_yield 3136BWZ66 --settle 2026-11-02 --cpr 8 --price 100.5
#   python3 -m remic yield_table 3136BWZ66 --settle 2026-11-02 --cpr 4,8,15,25 --price 100.5
