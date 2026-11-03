"""3. One class's cashflows: the call, the printout, the columns, the rows,
and what the settlement date does.

Guide sections 7 (Cashflow projections, the one-class part) and 8 (Payment
dates and accrual). Figures in the comments are as of state month 202609.

    REMIC_HOME=/path/to/home python3 examples/03_cashflows.py
"""
import os
import tempfile

import remic

k = remic.cusip("3136BWZ66")                                 # Fannie Mae 2025-060 BP, a 5% PAC

# -- the call: a settlement date and a speed; there is no default speed
cf = k.cashflows(settle_date="2026-11-02", speed={"cpr": 8})
print(cf.to_text(n=3))                                       # dollars; print(cf) shows every row
print(cf.to_text(per=100, n=3))                              # per 100 of face at settlement, the basis price is quoted on
print("WAL", round(cf.wal(), 2), "years")                    # 5.89

# -- the columns: one call each, one value per payment
print("dates:", cf.dates()[:3])
print("principal per 100:", [round(x, 4) for x in cf.principal(per=100)[:3]])
print("coupon:", cf.coupon()[:3])
print("totals:", {x: round(v, 2) for x, v in cf.totals().items()})
print("face at settlement", f"{cf.face:,.2f}", "| accrued", round(cf.accrued_interest, 2), "| note:", cf.note)

# -- the rows: dicts, a DataFrame, a CSV
rows = cf.rows(per=100)
print("first row:", {x: rows[0][x] for x in ("period", "date", "accrual_start", "accrual_end", "coupon", "principal", "interest")})
path = os.path.join(tempfile.gettempdir(), "bp_cashflows.csv")
cf.to_csv(path, per=100)
print("wrote", os.path.basename(path), "to the temp folder (", len(rows), "rows )")

# -- settlement date vs payment dates (section 8): the deal pays on its day; the buyer gets the payments after settling
print(k.payment_terms())
for settle in ("2026-10-30", "2026-11-02"):                  # on or before the record date (Oct 31) the buyer gets November's payment
    c = k.cashflows(settle_date=settle, speed={"cpr": 8})
    print(f"settle {settle}: first payment {c.dates()[0]}, accrued {c.accrued_interest:,.2f}, face {c.face:,.2f}")

# -- a floating-rate class also takes its index (section 9 has every form)
f = remic.cusip("3136B5K95")                                 # Fannie Mae 2019-053 FA
cff = f.cashflows(settle_date="2026-11-02", speed={"cpr": 8}, index={"SOFR30A": 3.65})
print(cff.to_text(n=2))
print("FA accrual:", f.payment_terms()["accrual"], "| coupon rule:", f.rate_terms()["rule"])

# -- an accrual class: its interest is added to its balance, not paid in cash
z = k.deal.cls("Z")
cz = z.cashflows(settle_date="2026-11-02", speed={"cpr": 8})
print("Z: first accretion", round(cz.accretion()[0], 2), "| cash", round(cz.cash()[0], 2), "| interest paid", round(cz.interest()[0], 2))

# -- the same deal's other classes reuse the run: the whole deal is projected once per scenario (07_scenarios.py)

# -- a group's collateral: what it pays the trust before the payment rules split it (section 7, "A group's collateral")
g = remic.deal("FNM:2021-011").group(2)                       # pays D, BA and C
gc = g.cashflows(settle_date="2026-11-02", speed={"cpr": 8})
print(gc.to_text(n=3))                                       # the guide prints this table
print("group 2 WAL", round(gc.wal(), 2), "| first cpr", round(gc.cpr()[0], 4))
