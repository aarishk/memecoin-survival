"""Read-only check of the pooled Phase 3 30-day KM (498 tokens): event ranks near S=0.5, float value of S at the median, and exact no-spell proportions with Wilson CIs. No network; writes nothing."""
import sys, json
sys.path.insert(0, "/Users/aarish/Documents/MSCompSci/CMPT983/memecoin-results/source-validation")
import numpy as np
import analyze_october_expansion as ae
from analyze_october_duration import day_prices
from analyze_october_venues import token_venues

def no_net(*a, **k): raise RuntimeError("network disabled")
ae.aod.price_chart = no_net
ae.HOURLY_BUDGET = 0
daily, hourly = day_prices(), ae.Hourly()
s984, s985 = token_venues(), ae.phase3_venues()
data = {t: ae.token_data(v, daily, hourly) for t, v in {**s984, **s985}.items() if v["complete"]}
res = {t: ae.bounded(d["states"], 30, ae.ORIG) for t, d in data.items()}
elig = [r for r in res.values() if r and r["status"] == "eligible"]
n = len(elig)
ev = sorted(r["duration_days"] for r in elig if r["event"])
cens = sorted(r["duration_days"] for r in elig if not r["event"])
print("eligible", n, "events", len(ev), "censored", len(cens), "censoring times", set(cens))
print("event times ranks 90-110:", list(enumerate(ev, 1))[89:110])
from lifelines import KaplanMeierFitter
km = KaplanMeierFitter().fit([r["duration_days"] for r in elig], [r["event"] for r in elig])
sf = km.survival_function_.iloc[:, 0]
near = sf[(sf > 0.45) & (sf < 0.55)]
print("S(t) near 0.5:", [(int(t), repr(float(s))) for t, s in near.items()])
print("lifelines median", km.median_survival_time_)
# R convention: if S hits exactly 0.5 on a flat step, median = midpoint of that step
exact = [t for t, s in sf.items() if abs(s - 0.5) < 1e-9]
print("times where S==0.5 within 1e-9:", exact)
for day in (90, 180, 270, 365, 540, 730):
    k = sum(d >= day for d in [r["duration_days"] for r in elig])
    p = k / n; z = 1.96
    c = (p + z*z/(2*n)) / (1 + z*z/n); h = z*np.sqrt(p*(1-p)/n + z*z/(4*n*n)) / (1 + z*z/n)
    print(f"no spell before day {day}: {k}/{n} = {p:.3f}  Wilson [{c-h:.3f}, {c+h:.3f}]  KM S={float(km.predict(day-1e-9)):.3f}")
