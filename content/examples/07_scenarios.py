"""7. Many scenarios on one class: per-group speeds, a model, a list of
scenarios, Monte Carlo rate paths one path at a time, and many paths in one
call (cashflows with paths=: the user's own paths, a model reading them, ARM
pools resetting on a named path, a model written for one path at a time).

Guide section 7 (Cashflow projections: Speed, Monte Carlo paths, Many paths
in one call). Figures in the comments are as of state month 202609.

    REMIC_HOME=/path/to/home python3 examples/07_scenarios.py
"""

import remic

S = "2026-11-02"

def main():
    d = remic.deal("FNM:2025-060")
    bp, sb = d.cls("BP"), d.cls("SB")

    # -- per-group speeds in one dict, and a model function, the same call
    flat = bp.cashflows(S, {"cpr": 8})
    r2 = bp.cashflows(S, {"1": {"cpr": 6}, "2": {"psa": 200}, "default": {"cpr": 10}})
    r3 = bp.cashflows(S, lambda u: {"cpr": 6 + 4 * max(0.0, u["wac_now"] - 3.5)})
    print("BP WAL: flat 8%", round(flat.wal(), 2), "| group 2 at 200 PSA", round(r2.wal(), 2), "| model", round(r3.wal(), 2))

    # -- a few scenarios: a loop of one-path calls
    print("BP WAL by CPR:", [round(bp.cashflows(S, {"cpr": c}, index={"SOFR30A": 3.65}).wal(), 2) for c in (4, 8, 15, 25)])

    # -- Monte Carlo: each path its own model and index path, numpy throughout
    import numpy as np
    rng = np.random.default_rng(0)
    paths = [np.clip(3.65 + np.cumsum(rng.normal(0.0, 0.12, 360)), 0.5, 10.0) for _ in range(4)]   # 4 rate paths, 360 months
    for rates in paths[:2]:
        def model(u, rates=rates):                           # faster as the pool's WAC rises above the path
            return {"cpr": np.clip(6 + 8 * (u["wac_now"] - rates - 1.5), 1, 60)}
        ix = remic.Market({"SOFR30A": rates}, fill="basis")  # every other index follows SOFR30A
        cf = sb.cashflows(S, model, index=ix)
        print(f"path: SOFR30A {rates[0]:.2f} -> {rates[-1]:.2f}  SB interest {cf.totals()['interest']:,.0f}  "
              f"BP WAL {bp.cashflows(S, model, index=ix).wal():.2f}  index_used: {sorted(cf.index_used)}")

    # -- many paths in one call: paths= takes the user's own paths, the model reads them
    sofr = np.stack(paths)                                   # the same 4 paths, (4, 360)
    loop = [sb.cashflows(S, (lambda u, r=r: {"cpr": np.clip(6 + 8 * (u["wac_now"] - r - 1.5), 1, 60)}),
                         index={"SOFR30A": r}) for r in paths]
    cf = sb.cashflows(S, lambda u, x: {"cpr": np.clip(6 + 8 * (u["wac_now"] - x["rate"] - 1.5), 1, 60)},
                      paths=remic.Paths(rate=sofr), index={"SOFR30A": "rate"})
    print("4 paths in one call; SB interest:", [f"{cf[i].totals()['interest']:,.0f}" for i in range(4)],
          "| same as the loop:", all(cf[i].rows() == loop[i].rows() for i in range(4)))

    # -- 300 paths: the user's own rate paths (any names, any meaning), a model reading them
    rng = np.random.default_rng(1)
    short = np.clip(3.65 + np.cumsum(rng.normal(0.0, 0.12, (300, 360)), axis=1), 0.5, 10.0)
    p300 = remic.Paths(short=short, hybrid=short + 1.9, fixed=short + 2.4)

    def model(p, x):                                         # p: one pool; x: the paths, as given
        incentive = p["wac"] - x["fixed"]                    # (300, 360)
        if p.get("is_arm"):                                  # an ARM refinances into a hybrid or a fixed loan
            incentive = np.maximum(incentive, p["wac"] - x["hybrid"])
        return {"cpr": x.xp.clip(6 + 8 * (incentive - 1.5), 1, 60)}
    for did, name in (("FNM:2021-011", "C"), ("FRE:5217", "C"), ("FRE:5155", "F")):  # 5217 C: 495 pools; 5155 F: ARM pools
        k = remic.deal(did).cls(name)
        resets = {ix: "short" for ix in k.arm_indices()}    # the indices its ARM pools reset on, on the short path
        cf = k.cashflows(S, model, paths=p300, index=resets)
        wal = cf.wal()
        same = []
        for i in (0, 150, 299):                              # path i is what a one-path call gives
            xi = {n: p300[n][i] for n in p300.keys()}
            one = k.cashflows(S, lambda p, xi=xi: {"cpr": np.clip(6 + 8 * (max_inc(p, xi) - 1.5), 1, 60)},
                              index={ix: short[i] for ix in resets})
            same.append(cf[i].rows() == one.rows())
        print(f"{did} {name}: {cf.cash().shape[0]} paths in one call ({cf.engine}), ARM indices {sorted(resets)}  WAL min {wal.min():.2f} "
              f"mean {wal.mean():.2f} max {wal.max():.2f}  yield at 99.5, path 0: {cf.price_yield(price=99.5)['yield'][0]:.3f}"
              f"  paths 0, 150, 299 as one-path calls: {all(same)}")

    # -- a model written for one path at a time: remic.per_path calls it path by path, the rest runs together
    k = remic.deal("FNM:2021-011").cls("C")
    one_path = remic.per_path(lambda p, x: {"cpr": float(np.clip(6 + 8 * (p["wac"] - x["fixed"][0] - 1.5), 1, 60))})
    cf = k.cashflows(S, one_path, paths=p300)
    print("per_path model:", cf.engine, "| path 7 WAL", round(float(cf.wal()[7]), 2))

def max_inc(p, x):
    """The one-path form of model's incentive (path i's months, 1-D)."""
    import numpy as np
    inc = p["wac"] - x["fixed"]
    return np.maximum(inc, p["wac"] - x["hybrid"]) if p.get("is_arm") else inc

if __name__ == "__main__":
    main()
