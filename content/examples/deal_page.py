#!/usr/bin/env python3
"""App level: print a deal page for a CUSIP (or an agency-qualified deal id).

    REMIC_HOME=/path/to/home REMIC_DEALS_DB=/path/to/deals.db python3 examples/deal_page.py 3136B5K95 [--json]
"""
import json
import sys

import remic

key = sys.argv[1]
try:
    obj = remic.cusip(key) if ":" not in key else remic.deal(key)   # the Class behind a CUSIP, or the Deal behind a deal id
except KeyError as e:
    sys.exit(e.args[0])
deal = getattr(obj, "deal", obj)              # a Class carries its deal
cls = obj if deal is not obj else None
if "--json" in sys.argv:
    print(json.dumps(deal.summary(), indent=1, default=str))
else:
    if cls:
        print(f"{cls.cusip} -> {deal.name} class {cls.name} (group {cls.group_number})")
    from remic.summary import deal_page
    print(deal_page(deal, cls.cusip if cls else None))
