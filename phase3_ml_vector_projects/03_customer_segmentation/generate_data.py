"""
Generates SYNTHETIC e-commerce customers (data/customers.csv) from 5 hidden behaviour groups.
The hidden 'true_group' column is stored ONLY to sanity-check the clustering afterwards;
it is never used as a feature.  To use real data supply data/customers.csv with columns:
 customer_id, recency_days, frequency, monetary, tenure_months, discount_share, return_rate
"""
import numpy as np, pandas as pd, os
rng = np.random.default_rng(7)
# name: (share, recency, frequency, avg_order_value, tenure, discount_share, return_rate)
G = {"champion":  (.15,  10, 28, 120, 36, .15, .04),
     "loyal":     (.25,  30, 14,  70, 30, .25, .05),
     "discount":  (.18,  40, 12,  35, 18, .75, .15),
     "new":       (.17,  20,  2,  60,  3, .30, .06),
     "lapsed":    (.25, 200,  5,  55, 30, .30, .08)}
rows = []
n_total = 2500
for name, (share, rec, fr, aov, ten, disc, ret) in G.items():
    n = int(n_total * share)
    f = np.maximum(1, rng.poisson(fr, n))
    aov_i = rng.lognormal(np.log(aov), 0.3, n)
    rows.append(pd.DataFrame(dict(
        recency_days=np.clip(rng.lognormal(np.log(rec), 0.45, n), 1, 365).round(),
        frequency=f,
        monetary=(f * aov_i).round(2),
        tenure_months=np.clip(rng.normal(ten, max(2, ten * .25), n), 1, 72).round(1),
        discount_share=np.clip(rng.normal(disc, .1, n), 0, 1).round(3),
        return_rate=np.clip(rng.normal(ret, .04, n), 0, 1).round(3),
        true_group=name)))
df = pd.concat(rows, ignore_index=True).sample(frac=1, random_state=7).reset_index(drop=True)
df.insert(0, "customer_id", [f"C{i:05d}" for i in range(1, len(df) + 1)])
os.makedirs("data", exist_ok=True); df.to_csv("data/customers.csv", index=False)
print("Saved data/customers.csv", df.shape); print(df.describe().round(1).T[["mean", "50%", "max"]])
