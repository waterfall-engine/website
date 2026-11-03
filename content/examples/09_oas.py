"""9. A Monte Carlo OAS on hundreds of paths: your own short-rate paths and
prepayment model, every path's cashflows in one call, discounting along each
path, the option-adjusted spread, the option cost against the average path,
effective duration and convexity from shifted paths, and the engine's time per
path.

Guide sections 7 (Cashflow projections: Many paths in one call), 10 (Price and
yield) and 15 (Performance). Figures in the comments are as of state month
202609; the timings are this machine's, after each deal has loaded.

    REMIC_HOME=/path/to/home python3 examples/09_oas.py
"""
import datetime as dt
import time

import numpy as np

import remic

S = "2026-11-02"                                    # settlement
PRICE = 100.0                                       # every class is valued at par here, clean
N, M = 300, 360                                     # paths, months
VOL = 0.20                                          # annual volatility of the short rate
MORTGAGE_SPREAD = 2.4                               # the refinancing rate over the short rate, percent
SHIFT = 0.50                                        # the rate shift for effective duration, percent
AGENCY = {"FNM": 1.0, "FRE": 1.0, "GNM": 1.2}       # as in the guide's model: Ginnie Mae pools about 20% faster

R0 = remic.current_indices()["SOFR30A"]["level"]    # today's short rate, where the paths start

def rate_paths(seed, n=N, shift=0.0):
    """Lognormal short-rate paths from today's level, (n, 360), in percent: a stand-in for a calibrated
    term-structure model. Paths of your own, under any names, work the same way."""
    z = np.random.default_rng(seed).normal(0.0, VOL / np.sqrt(12), (n, M)).cumsum(axis=1)
    t = np.arange(1, M + 1) / 12
    return np.clip(R0 * np.exp(z - 0.5 * VOL ** 2 * t) + shift, 0.25, 15.0)

def paths_of(short):
    """What the model and the engine read: the short rate, and the refinancing rate above it."""
    return remic.Paths(short=short, fixed=short + MORTGAGE_SPREAD)

def model(p, x):
    """The guide's prepayment model (section 4) read on paths: p is one collateral component, x the paths;
    x["fixed"] is the refinancing rate on every path (paths x months), and the CPR comes back the same shape."""
    incentive = p["wac_now"] - x["fixed"]                                  # the pool's rate less what its borrowers could refinance into
    level = np.interp(incentive, [-0.5, 0, 1, 2], [7.5, 12.5, 25, 40])     # S-curve: CPR 50 bp out of the money, at the money, 100 and 200 bp in
    age = (p["wala_now"] or 0) + np.arange(1, M + 1)                       # loan age in each projected month
    aging = np.interp(age, [0, 12, 60, 120], [0, 1, 1, 0.5])               # seasoning: ramps in over 12 months, full to 60, fades to half by 120
    return {"cpr": level * aging * AGENCY.get(p["pool_agency"], 1.0)}

def present_value(cf, short, spread_bp):
    """Each path's cashflows discounted along its own short rate plus a spread, month by month from
    settlement; per 100 of face, averaged over the paths: the dirty price the spread implies."""
    cash = cf.cash(per=100)                                   # (paths, payments), zero after a path's last payment
    first = cf[0].column("period")[0]                         # the first paid period, counted from the state month
    n = cash.shape[1]
    r = short[:, first - 1:first - 1 + n]                     # the short rate through each payment's month
    if r.shape[1] < n:                                        # payments past the paths' horizon: hold the last rate
        r = np.concatenate([r, np.repeat(r[:, -1:], n - r.shape[1], axis=1)], axis=1)
    g = 1.0 / (1.0 + (r + spread_bp / 100.0) / 1200.0)        # one month's discount factor, on each path
    f = (cf.dates()[0] - dt.date.fromisoformat(S)).days / 30  # settlement to the first payment, in months
    df = np.cumprod(g, axis=1) * g[:, :1] ** (f - 1.0)
    return float((cash * df).sum(axis=1).mean())

def solve_spread(cf, short, target):
    """The spread, in basis points, at which the paths' average present value is the target price."""
    lo, hi = -1000.0, 5000.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if present_value(cf, short, mid) > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2

base = rate_paths(1)                                                 # the paths every class is valued on
up, down = rate_paths(1, shift=SHIFT), rate_paths(1, shift=-SHIFT)   # the same paths shifted, for effective duration
avg = base.mean(axis=0, keepdims=True)                               # the average path, for the zero-volatility spread

print(f"Monte Carlo OAS at price {PRICE:g}, settle {S}: {N} short-rate paths (lognormal, {VOL:.0%} vol, "
      f"from SOFR30A {R0:.2f}), refinancing rate = short + {MORTGAGE_SPREAD:.2f}")
print(f"{'class':19} {'type':15} {'comps':>5} {'per path':>9} {'OAS bp':>7} {'ZV bp':>6} {'option':>7} {'eff dur':>8} {'eff cvx':>8} {'WAL':>6}")
t_all = time.perf_counter()
for did, name in (("FNM:2025-060", "BP"), ("FRE:5217", "C"), ("FNM:2015-021", "WF"), ("FNM:2024-020", "K")):
    k = remic.deal(did).cls(name)
    follow = {ix: "short" for ix in set(k.indices_needed()) | set(k.arm_indices())}   # every index the class or its ARM pools
    k.cashflows(S, model, paths=paths_of(avg), index=follow)                           # reset on follows the short path; loads the deal

    t = time.perf_counter()
    cf = k.cashflows(S, model, paths=paths_of(base), index=follow)                     # 300 paths in one call
    per_path = (time.perf_counter() - t) / N * 1000

    dirty = PRICE + cf.price_yield(price=PRICE)["accrued_interest"][0]                 # the clean price plus accrued, per 100
    oas = solve_spread(cf, base, dirty)
    zv = solve_spread(k.cashflows(S, model, paths=paths_of(avg), index=follow), avg, dirty)   # one path: the average
    pv_up = present_value(k.cashflows(S, model, paths=paths_of(up), index=follow), up, oas)
    pv_down = present_value(k.cashflows(S, model, paths=paths_of(down), index=follow), down, oas)
    eff_dur = (pv_down - pv_up) / (2 * dirty * SHIFT / 100)
    eff_cvx = (pv_up + pv_down - 2 * dirty) / (dirty * (SHIFT / 100) ** 2)

    typ = " ".join(str(x) for x in (k.principal_type, k.interest_type, k.coupon) if x)
    print(f"{did + ' ' + name:19} {typ:15} {len(k.collateral_components()):5d} {per_path:6.2f} ms {oas:7.0f} {zv:6.0f} "
          f"{zv - oas:7.0f} {eff_dur:8.2f} {eff_cvx:8.1f} {np.nanmean(cf.wal()):6.2f}")
print(f"four classes, {4 * 3 * N + 8} paths in all, {time.perf_counter() - t_all:.1f} s")
