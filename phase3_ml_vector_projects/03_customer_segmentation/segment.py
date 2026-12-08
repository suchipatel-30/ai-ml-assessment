"""
Project 2 - Customer Segmentation with K-Means
Steps: preprocess (log + standardise) -> evaluate K=2..10 with 5 criteria -> choose K ->
       fit final model -> profile segments -> NAME each segment -> attach a business action.
Run: python generate_data.py && python segment.py
"""
import os, json, warnings
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score, davies_bouldin_score, calinski_harabasz_score, adjusted_rand_score
warnings.filterwarnings("ignore")
SEED = 42; K_RANGE = range(2, 11); BUSINESS_K = (3, 7)   # marketing can realistically run 3-7 playbooks
MAX_SEGMENT_SHARE = 0.35   # business guard: a segment holding >35% of customers is too broad to act on
MIN_STABILITY = 0.90       # business guard: segments must be reproducible across resamples
os.makedirs("reports", exist_ok=True)

df = pd.read_csv("data/customers.csv")
FEATS = ["recency_days", "frequency", "monetary", "tenure_months", "discount_share", "return_rate"]
SKEWED = ["recency_days", "frequency", "monetary"]

# ---------------- 1. preprocessing ----------------
X = df[FEATS].copy()
X[SKEWED] = np.log1p(X[SKEWED])                 # tame heavy right tails (RFM are log-normal-ish)
scaler = StandardScaler().fit(X)
Z = scaler.transform(X)                          # K-Means uses Euclidean distance -> features must share a scale

# ---------------- 2. choose K ----------------
def stability(k, n_rep=12, frac=0.7):
    """Fit on two random 70% subsamples, label ALL points with each, compare with ARI (1 = reproducible)."""
    rng = np.random.default_rng(SEED + k); scores = []
    for _ in range(n_rep):
        a = rng.choice(len(Z), int(frac * len(Z)), replace=False); b = rng.choice(len(Z), int(frac * len(Z)), replace=False)
        la = KMeans(k, n_init=5, random_state=int(rng.integers(1e6))).fit(Z[a]).predict(Z)
        lb = KMeans(k, n_init=5, random_state=int(rng.integers(1e6))).fit(Z[b]).predict(Z)
        scores.append(adjusted_rand_score(la, lb))
    return float(np.mean(scores))

rows = []
for k in K_RANGE:
    km = KMeans(k, n_init=20, random_state=SEED).fit(Z)
    rows.append(dict(K=k, inertia=km.inertia_, silhouette=silhouette_score(Z, km.labels_),
                     davies_bouldin=davies_bouldin_score(Z, km.labels_),
                     calinski_harabasz=calinski_harabasz_score(Z, km.labels_), stability_ARI=stability(k),
                     largest_segment_share=np.bincount(km.labels_).max() / len(Z)))
ks = pd.DataFrame(rows)

# elbow = point farthest from the straight line joining first and last inertia (kneedle idea)
x = ks.K.values.astype(float); yv = ks.inertia.values
xn, yn = (x - x.min()) / np.ptp(x), (yv - yv.min()) / np.ptp(yv)
elbow_k = int(x[np.argmax(np.abs(xn + yn - 1) / np.sqrt(2))])

# Two-stage choice:
#  (1) statistical criteria -> which K is best on pure math (reported for transparency)
#  (2) business guards -> keep only K that are stable, within 3-7 segments and not dominated by one giant segment
in_range = ks[(ks.K >= BUSINESS_K[0]) & (ks.K <= BUSINESS_K[1])].copy()
def rank_score(d):
    return (d.silhouette.rank(ascending=False) + d.davies_bouldin.rank() +
            d.stability_ARI.rank(ascending=False) + (d.K - elbow_k).abs().rank())
in_range["rank"] = rank_score(in_range)
stat_k = int(in_range.sort_values(["rank", "K"]).iloc[0].K)
ok = in_range[(in_range.largest_segment_share <= MAX_SEGMENT_SHARE) & (in_range.stability_ARI >= MIN_STABILITY)].copy()
if ok.empty: ok = in_range
ok["rank"] = rank_score(ok)
best_k = int(ok.sort_values(["rank", "K"]).iloc[0].K)
ks["chosen"] = ks.K == best_k
ks.round(4).to_csv("reports/k_selection.csv", index=False)
print(ks.round(3).to_string(index=False))
print(f"\nElbow suggests K={elbow_k}; silhouette-best K={int(ks.loc[ks.silhouette.idxmax(),'K'])}; best on statistics alone (K in 3-7) = {stat_k}")
if stat_k != best_k:
    print(f"K={stat_k} is rejected by the business guards (largest segment {ks.loc[ks.K==stat_k,'largest_segment_share'].iloc[0]:.0%} of customers > {MAX_SEGMENT_SHARE:.0%}, "
          f"i.e. too coarse to act on). Eligible K: {list(ok.K)}")
print(f"CHOSEN K={best_k}  (stable, <= {MAX_SEGMENT_SHARE:.0%} per segment, best rank on silhouette / Davies-Bouldin / stability / elbow)")

fig, ax = plt.subplots(1, 4, figsize=(19, 4))
for a, col, t in zip(ax, ["inertia", "silhouette", "davies_bouldin", "stability_ARI"],
                     ["Elbow: inertia (lower)", "Silhouette (higher)", "Davies-Bouldin (lower)", "Stability ARI (higher)"]):
    a.plot(ks.K, ks[col], "o-"); a.axvline(best_k, color="red", ls="--", label=f"chosen K={best_k}")
    a.set_title(t); a.set_xlabel("K"); a.grid(alpha=.3); a.legend()
plt.tight_layout(); plt.savefig("reports/k_selection.png", dpi=130); plt.close()

# ---------------- 3. final model ----------------
km = KMeans(best_k, n_init=50, random_state=SEED).fit(Z)
df["cluster"] = km.labels_
centers_z = pd.DataFrame(km.cluster_centers_, columns=FEATS)          # centroids in standardised space

# ---------------- 4. name segments (data-driven) ----------------
# Archetype templates = desired standardised profile  [recency(high=bad), freq, monetary, tenure, discount, returns]
ARCH = {
 "Champions":        ([-1.0,  1.2,  1.2,  0.6, -0.4, -0.3]),
 "Loyal Regulars":   ([-0.3,  0.3,  0.3,  0.7, -0.1, -0.2]),
 "Discount Hunters": ([ 0.0,  0.0, -0.6, -0.3,  1.6,  1.0]),
 "New Customers":    ([-0.6, -1.2, -0.9, -1.6,  0.0,  0.0]),
 "At-Risk / Lapsed": ([ 1.5, -0.4, -0.4,  0.5, -0.1, -0.2]),
 "Lost Customers":   ([ 2.2, -1.3, -1.3,  0.0,  0.0,  0.0]),
}
ACTIONS = {
 "Champions":        ("Reward & retain", "VIP / early-access programme, referral incentives, no blanket discounts", "Retention rate, referrals"),
 "Loyal Regulars":   ("Grow basket size", "Cross-sell & bundle offers, loyalty-points tiers to move them toward Champion", "Avg order value, upgrade rate"),
 "Discount Hunters": ("Protect margin", "Limit blanket coupons, use threshold offers (spend X get Y), push higher-margin bundles", "Gross margin, coupon cost per order"),
 "New Customers":    ("Onboard & convert to 2nd purchase", "Welcome series, 2nd-order incentive within 30 days, product education", "2nd-purchase rate in 30/60 days"),
 "At-Risk / Lapsed": ("Win back before they churn", "Personalised 'we miss you' email/SMS, time-limited comeback offer, feedback survey", "Reactivation rate, win-back ROI"),
 "Lost Customers":   ("Low-cost last attempt", "One cheap automated reactivation; then suppress from paid campaigns to save budget", "Cost per reactivation"),
}
names = list(ARCH); T = np.array([ARCH[n] for n in names])
cost = np.linalg.norm(centers_z.values[:, None, :] - T[None, :, :], axis=2)      # cluster x archetype
r, c = linear_sum_assignment(cost)                                                # one-to-one best matching
seg_name = {}
for ci, ai in zip(r, c): seg_name[ci] = names[ai]
for ci in range(best_k):                                                          # K > #archetypes (not the case here)
    if ci not in seg_name: seg_name[ci] = names[int(cost[ci].argmin())] + f" (variant {ci})"
df["segment"] = df.cluster.map(seg_name)
base = lambda n: n.split(" (variant")[0]

# ---------------- 5. profile ----------------
df["avg_order_value"] = df.monetary / df.frequency
prof = df.groupby("segment").agg(customers=("customer_id", "count"),
        recency_days=("recency_days", "median"), frequency=("frequency", "median"),
        monetary=("monetary", "median"), avg_order_value=("avg_order_value", "median"),
        tenure_months=("tenure_months", "median"), discount_share=("discount_share", "mean"),
        return_rate=("return_rate", "mean"), total_revenue=("monetary", "sum"))
prof["pct_customers"] = (100 * prof.customers / len(df)).round(1)
prof["pct_revenue"] = (100 * prof.total_revenue / df.monetary.sum()).round(1)
prof["action"] = [ACTIONS[base(n)][0] for n in prof.index]
prof["tactics"] = [ACTIONS[base(n)][1] for n in prof.index]
prof["kpi"] = [ACTIONS[base(n)][2] for n in prof.index]
prof = prof.sort_values("pct_revenue", ascending=False).round(2)
prof.to_csv("reports/segment_profile.csv")
df.drop(columns=["cluster"]).to_csv("data/customers_segmented.csv", index=False)
pd.set_option("display.width", 220); pd.set_option("display.max_columns", 30)
print("\n=== SEGMENT PROFILE (medians) ===")
print(prof.drop(columns=["tactics", "kpi", "total_revenue"]).to_string())

# Sanity check vs hidden generator labels (only possible with synthetic data)
if "true_group" in df:
    print(f"\nValidation vs hidden groups: ARI={adjusted_rand_score(df.true_group, df.cluster):.3f}")
    print(pd.crosstab(df.segment, df.true_group))

# ---------------- 6. visuals ----------------
pca = PCA(2, random_state=SEED).fit(Z); P = pca.transform(Z)
fig, ax = plt.subplots(1, 2, figsize=(15, 5.5))
for s in prof.index:
    m = (df.segment == s).values; ax[0].scatter(P[m, 0], P[m, 1], s=8, alpha=.6, label=f"{s} ({prof.loc[s,'pct_customers']}%)")
ax[0].set_title(f"K-Means segments (K={best_k}) in PCA space - {pca.explained_variance_ratio_.sum():.0%} variance")
ax[0].set_xlabel("PC1"); ax[0].set_ylabel("PC2"); ax[0].legend(markerscale=2, fontsize=8); ax[0].grid(alpha=.3)
heat = pd.DataFrame(km.cluster_centers_, columns=FEATS, index=[seg_name[i] for i in range(best_k)])
im = ax[1].imshow(heat.values, cmap="RdBu_r", vmin=-2.5, vmax=2.5, aspect="auto")
ax[1].set_xticks(range(len(FEATS))); ax[1].set_xticklabels(FEATS, rotation=30, ha="right")
ax[1].set_yticks(range(best_k)); ax[1].set_yticklabels(heat.index)
for i in range(best_k):
    for j in range(len(FEATS)): ax[1].text(j, i, f"{heat.values[i,j]:.1f}", ha="center", va="center", fontsize=8)
ax[1].set_title("Segment centroids (z-scores; red = above average)"); plt.colorbar(im, ax=ax[1])
plt.tight_layout(); plt.savefig("reports/segments.png", dpi=130); plt.close()

with open("reports/segment_playbook.md", "w") as f:
    f.write(f"# Segment playbook (K={best_k})\n\n| Segment | % customers | % revenue | Business action | Tactics | KPI |\n|---|---|---|---|---|---|\n")
    for s, r_ in prof.iterrows():
        f.write(f"| **{s}** | {r_.pct_customers}% | {r_.pct_revenue}% | {r_.action} | {r_.tactics} | {r_.kpi} |\n")
json.dump(dict(chosen_k=best_k, elbow_k=elbow_k, statistically_best_k=stat_k, silhouette=float(ks.loc[ks.K == best_k, "silhouette"].iloc[0])),
          open("reports/summary.json", "w"), indent=2)
print("\nSaved reports/: k_selection.png/.csv, segments.png, segment_profile.csv, segment_playbook.md")
