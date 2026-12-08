"""
Task 1 - Vectors, cosine similarity and distance metrics (runnable revision).
Run:  python 01_foundations/vectors_and_metrics.py
Produces printed examples + reports/metrics_geometry.png
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports")
os.makedirs(OUT, exist_ok=True)

# ---------- metric implementations (from scratch, so the maths is visible) ----------
def dot(a, b):        return float(np.dot(a, b))
def norm(a):          return float(np.sqrt(np.dot(a, a)))
def cosine_sim(a, b): return dot(a, b) / (norm(a) * norm(b))
def cosine_dist(a, b):return 1.0 - cosine_sim(a, b)
def euclidean(a, b):  return norm(a - b)
def manhattan(a, b):  return float(np.abs(a - b).sum())
def chebyshev(a, b):  return float(np.abs(a - b).max())

def report(name, a, b):
    print(f"{name:<34} cos_sim={cosine_sim(a,b):+.3f}  cos_dist={cosine_dist(a,b):.3f}  "
          f"euclid={euclidean(a,b):.3f}  manhattan={manhattan(a,b):.3f}  "
          f"chebyshev={chebyshev(a,b):.3f}")

print("=== 1. Basic vectors ===")
a = np.array([1.0, 2.0, 3.0])
b = np.array([2.0, 4.0, 6.0])      # same direction as a, twice as long
c = np.array([3.0, 2.0, 1.0])      # different direction
d = np.array([-1.0, -2.0, -3.0])   # opposite direction
report("a vs b (same direction, 2x len)", a, b)
report("a vs c (different direction)",    a, c)
report("a vs d (opposite)",               a, d)
print("-> Cosine ignores LENGTH (a,b = 1.0) but Euclidean/Manhattan do not.\n")

print("=== 2. Why cosine for text: document length ===")
short_doc = np.array([2, 1, 0])      # word counts over vocab [cat, dog, mouse]
long_doc  = np.array([20, 10, 0])    # same topic, 10x longer
other     = np.array([0, 1, 5])
report("short vs long (same topic)", short_doc, long_doc)
report("short vs other topic",       short_doc, other)
print("-> Euclidean says short/long are FAR apart; cosine says IDENTICAL topic.\n")

print("=== 3. Normalisation: cosine == dot product on unit vectors ===")
ua, uc = a / norm(a), c / norm(c)
print(f"dot(unit a, unit c) = {dot(ua, uc):.4f} | cosine(a, c) = {cosine_sim(a, c):.4f}")
print(f"Euclid^2 on unit vectors = {euclidean(ua, uc)**2:.4f} = 2*(1-cos) = {2*(1-cosine_sim(a,c)):.4f}")
print("-> On L2-normalised vectors, Euclidean and cosine give the SAME ranking.\n")

print("=== 4. Curse of dimensionality (random vectors) ===")
rng = np.random.default_rng(0)
for dim in (2, 10, 100, 1000):
    X = rng.normal(size=(500, dim)); q = rng.normal(size=dim)
    dists = np.linalg.norm(X - q, axis=1)
    print(f"dim={dim:<5} (max-min)/min distance contrast = {(dists.max()-dists.min())/dists.min():.3f}")
print("-> As dimension grows, nearest and farthest points become almost equally far.\n")

# ---------- figure ----------
fig, ax = plt.subplots(1, 3, figsize=(15, 4.6))
q = np.array([1.0, 0.5])
ax[0].set_title("Cosine: only the ANGLE matters")
for v, col in [(np.array([2, 1.0]), "tab:green"), (np.array([0.5, 1.5]), "tab:orange"),
               (np.array([-1, -0.4]), "tab:red"), (q, "k")]:
    ax[0].arrow(0, 0, v[0], v[1], head_width=0.06, color=col, length_includes_head=True)
    ax[0].text(v[0], v[1], f" cos={cosine_sim(q, v):.2f}", color=col)
ax[0].set_xlim(-1.5, 2.8); ax[0].set_ylim(-1, 2); ax[0].set_aspect("equal"); ax[0].grid(alpha=.3)

theta = np.linspace(0, 2*np.pi, 400)
ax[1].set_title("Unit balls: distance = 1 from origin")
ax[1].plot(np.cos(theta), np.sin(theta), label="Euclidean (L2)")
ax[1].plot([1, 0, -1, 0, 1], [0, 1, 0, -1, 0], label="Manhattan (L1)")
ax[1].plot([1, 1, -1, -1, 1], [1, -1, -1, 1, 1], label="Chebyshev (L-inf)")
ax[1].legend(fontsize=8); ax[1].set_aspect("equal"); ax[1].grid(alpha=.3)

dims = [2, 5, 10, 50, 100, 500, 1000, 5000]
contrast = []
for dim in dims:
    X = rng.normal(size=(500, dim)); qq = rng.normal(size=dim)
    ds = np.linalg.norm(X - qq, axis=1); contrast.append((ds.max()-ds.min())/ds.min())
ax[2].semilogx(dims, contrast, "o-"); ax[2].set_title("Curse of dimensionality")
ax[2].set_xlabel("dimensions"); ax[2].set_ylabel("(max-min)/min distance"); ax[2].grid(alpha=.3)
plt.tight_layout(); plt.savefig(os.path.join(OUT, "metrics_geometry.png"), dpi=130)
print("Saved figure ->", os.path.join(OUT, "metrics_geometry.png"))
