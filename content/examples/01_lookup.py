"""1. From a CUSIP to a deal, its groups and its classes.

Guide sections 3 (Concepts), 4 (Quick start) and 5.1 (Finding a deal and
its classes). Figures in the comments are as of state month 202609.

    REMIC_HOME=/path/to/home python3 examples/01_lookup.py
"""

import remic

# -- a CUSIP names a class: cusip() returns the Class, and the class knows its deal
k = remic.cusip("3136BWZ66")                                                            # Fannie Mae 2025-060 BP
print(k.deal.id, "|", k.deal.name, "| class", k.name, "| group", k.group.number)        # FNM:2025-060 | Fannie Mae 2025-060 | class BP | group 2
try:
    remic.cusip("999999999")                                                            # a CUSIP the deal database does not have
except KeyError as e:
    print("cusip() says:", e.args[0])

# -- lookup() reads what a CUSIP names without loading anything; None for an unknown CUSIP
ref = remic.lookup("3136BWZ66")
print(ref.deal_id, "| class", ref.class_name, "| group", ref.group, "| unknown ->", remic.lookup("999999999"))

# -- the Deal: facts are attributes, anything computed is a method
d = k.deal                                                                              # or remic.deal("FNM:2025-060")
print(d.name, "| closed", d.closing_date, "| original balance", f"{d.original_balance:,.0f}", "| re-REMIC:", d.is_reremic)
print(len(d.groups), "groups,", len(d.classes), "classes | state month", d.state_as_of(),
      "| current balance", f"{d.current_balance():,.2f}")                              # 9 groups, 202609, 890,673,827.09

# -- a group and its classes
g = d.group(2)
print(f"group {g.number}: {len(g.classes)} classes, original balance {g.original_balance:,.0f}, "
      f"collateral '{g.collateral_kind}' {g.collateral_balance:,.0f}")
print("  classes:", [k.name for k in g.classes])

# -- a class, three ways: by name or CUSIP within its deal, or straight from its CUSIP
k = d.cls("BP")                                                                         # d.cusip("3136BWZ66"), remic.cusip("3136BWZ66")
print(k.name, k.cusip, "| coupon", k.coupon, "|", k.principal_type, k.interest_type,
      "| original", f"{k.original_balance:,.0f}", "| final", k.final_distribution)     # BP 3136BWZ66 | 5.0 | PAC FIX | 17,252,000 | 2053-11
st = k.state()                                                                          # the latest factor row
print("  latest factor row:", {x: st.get(x) for x in ("pay_month", "factor", "current_balance")})
print("  history months on file:", len(k.history()))

# -- an exchange class carries the group its components come from; one made from several groups has none
at = d.cls("AT")
print(f"  AT: kind {at.kind}, group {at.group}, draws on groups {at.groups()}, exchanged from {[e.get('classes') or e for e in at.exchanges()][:1]}")
sb = remic.deal("FRE:5690").cls("SB")                                                   # an inverse IO from classes in groups 2 and 4
print(f"  FRE:5690 SB: kind {sb.kind}, group {sb.group}, draws on groups {sb.groups()}")  # None, ['2', '4']

# -- everything as plain data, or as a page
s = d.summary()                                                                         # a dict, JSON-ready
print("deal summary keys:", sorted(s)[:10], "...")
print(k.page()[:400], "...")
