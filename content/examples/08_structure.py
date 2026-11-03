"""8. Reading a deal's structure: a re-REMIC's tree, who holds a class, the
leaf groups a group rests on; the validation summaries; and each group's
payment rules as text and as data.

Guide sections 11 (Re-REMIC trees), 12 (Validation summaries) and 13
(Waterfall logic).

    REMIC_HOME=/path/to/home python3 examples/08_structure.py
"""
import json

import remic

# -- a re-REMIC tree: what each group holds, level by level, with current balances
d = remic.deal("FRE:5615")
t = d.tree_view(max_depth=8)                                 # or d.group(7).tree_view()
text = remic.tree.render(t)
print("\n".join(text.splitlines()[:18]), "\n...")
edges = remic.tree.edges(t)                                  # flat parent -> child list, for drawing a graph
print(len(edges), "edges; first:", edges[0])
print("holders of 3137HB6F6:", remic.cusip("3137HB6F6").holders())
g = remic.cusip("3136BRWW3").group              # Fannie Mae 2024-020 group 2, a re-REMIC three levels deep
print("leaf groups its speed rests on:", [(lf["deal_id"], lf["grp"], lf["depth"], round(lf["share"], 3)) for lf in g.leaves()[:4]], "...")

# -- validation: modeled WALs against the prospectus's decrement tables
d = remic.deal("FRE:4452")
v = d.validation()
print("validated groups:", [(x["grp"], x["ok"], x["cells"]) for x in v["groups"]], "| tolerance", v["tolerance_years"], "years")
print("group 3:", {x: d.group(3).validation()[x] for x in ("validated", "cells", "ok", "tolerance_years")})
ak = d.cls("AK").validation()                                # prospectus vs modeled WAL at each published speed
print("AK (group 3), WAL in years at each published speed:")
for r in ak["rows"]:
    print(f"  {r['speed']:>6.0f}  prospectus {r['prospectus_wal']:6.2f}  model {r['model_wal']:6.2f}  diff {r['difference']:+.2f}")
# a group or class without a summary returns None

# -- the waterfall: each group's rules as English written by our templates, and as data
g = remic.deal("GNM:2024-051").group(3)
print(g.waterfall_text())
wf = g.waterfall()                                           # the same rules as a structure, one shape for all three agencies
print("structure keys:", sorted(wf) if isinstance(wf, dict) else type(wf))
print(json.dumps(wf, default=str)[:600], "...")
print("AF's role:", json.dumps(g.classes[0].role(), default=str)[:400])

# -- the same on the command line:
#   python3 -m remic tree FRE:5615 --depth 3 | python3 -m remic holders 3137HB6F6 | python3 -m remic leaves FRE:5615
#   python3 -m remic validation FRE:4452 | python3 -m remic validation <CUSIP of AK>
