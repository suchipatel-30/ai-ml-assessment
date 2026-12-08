"""
Project 3 - Vector similarity demo: TF-IDF (sparse, lexical) vs dense EMBEDDINGS (semantic).

Backends
  tfidf        always available
  word2vec     OFFLINE embeddings trained locally (gensim skip-gram) - works with no internet
  transformer  real sentence embeddings (sentence-transformers 'all-MiniLM-L6-v2'); used automatically
               if `pip install sentence-transformers` succeeded and the model can be downloaded
  hybrid       0.5*TF-IDF + 0.5*embedding score (what many production search systems do)

Usage
  python similarity_demo.py                          # full benchmark + figures
  python similarity_demo.py --query "my computer is acting up" --top 3
  python similarity_demo.py --backend transformer    # force the transformer backend
  python similarity_demo.py --strict                 # leakage-free (but weak) offline Word2Vec
"""
import argparse, os, re, warnings
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.feature_extraction.text import TfidfVectorizer, ENGLISH_STOP_WORDS
from sklearn.preprocessing import normalize
warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "reports"); os.makedirs(OUT, exist_ok=True)

# ------------------------------------------------------------------ data
DOCS = {
 "cars": ["My automobile needs a new set of tires and the brakes squeak at low speed.",
          "The mechanic at the garage replaced the engine oil and checked the transmission.",
          "Highway fuel efficiency of this sedan is about eighteen kilometres per litre.",
          "Our truck broke down on the road and had to be towed to a workshop."],
 "pets": ["The puppy chewed my slippers, so I bought him chew toys and a leash.",
          "Take your kitten to the veterinarian for vaccinations every year.",
          "We adopted a rescue dog from the animal shelter last spring.",
          "Grooming a long-haired cat requires brushing its fur daily."],
 "cooking": ["Simmer the tomato sauce for twenty minutes and season with basil.",
             "Preheat the oven and bake the bread until the crust turns golden.",
             "The chef chopped onions and fried them with garlic and spices.",
             "Mix flour, sugar and eggs to prepare a soft sponge cake."],
 "health": ["The physician prescribed medication for my fever and sore throat.",
            "Regular exercise reduces the risk of heart disease and keeps you healthy.",
            "She visited the clinic with a severe headache and was given a diagnosis.",
            "Recovery after the surgery takes about six weeks of rest and therapy."],
 "finance": ["Compare the interest rates before taking a home loan from the bank.",
             "Diversify your investments across stocks and bonds to reduce risk.",
             "Set a monthly budget and track every expense to grow your savings.",
             "File your income tax return before the deadline to avoid a penalty."],
 "travel": ["Book the flight early because airline tickets get expensive near the holiday.",
            "The hotel near the beach offers free breakfast and airport pickup.",
            "You need a valid passport and a visa to enter that country.",
            "Our itinerary covers three cities in ten days with guided tours."],
 "tech": ["The developer fixed a bug that crashed the server after the update.",
          "Use a strong password and enable two-factor authentication on your account.",
          "My laptop is slow because too many programs run in the background.",
          "The database query failed with error code ERR_5021 during deployment."],
}
corpus, topics = [], []
for t, ds in DOCS.items():
    for d in ds: corpus.append(d); topics.append(t)
topics = np.array(topics)

# (query, relevant doc indices, kind).  'semantic' = deliberately NO shared words with the answer;
# 'keyword' = exact rare token / phrase where lexical matching is the right tool.
def topic_ids(t): return set(np.where(topics == t)[0])
QUERIES = [
 ("fixing my vehicle",                         topic_ids("cars"),    "semantic"),
 ("car will not start",                        topic_ids("cars"),    "semantic"),
 ("inoculations for my young feline",          topic_ids("pets"),    "semantic"),
 ("ideas for a delicious meal at home",        topic_ids("cooking"), "semantic"),
 ("feeling unwell and need treatment",         topic_ids("health"),  "semantic"),
 ("how to save cash and spend wisely",         topic_ids("finance"), "semantic"),
 ("cheap airfare for my vacation",             topic_ids("travel"),  "semantic"),
 ("overseas trip paperwork",                   topic_ids("travel"),  "semantic"),
 ("my computer is acting up",                  topic_ids("tech"),    "semantic"),
 ("medicine for a high temperature",           topic_ids("health"),  "semantic"),
 ("ERR_5021",                                  {27},                 "keyword"),
 ("two-factor authentication",                 {25},                 "keyword"),
 ("sponge cake",                               {11},                 "keyword"),
 ("brakes squeak",                             {0},                  "keyword"),
]

# ------------------------------------------------------------------ backends
TOKEN = re.compile(r"[a-z0-9_]+")
def tokens(s): return [w for w in TOKEN.findall(s.lower()) if w not in ENGLISH_STOP_WORDS and len(w) > 1]

class TfidfBackend:
    name = "TF-IDF"
    def __init__(self, docs):
        self.v = TfidfVectorizer(stop_words="english", sublinear_tf=True).fit(docs)   # L2-normalised rows
        self.D = self.v.transform(docs)
    def encode(self, texts): return self.v.transform(texts)
    def scores(self, q):     return (self.encode(q) @ self.D.T).toarray()
    def doc_matrix(self):    return (self.D @ self.D.T).toarray()

class Word2VecBackend:
    """Offline stand-in for 'pretrained' embeddings: skip-gram trained on a small synthetic background corpus
    built from topic word lists (so words used in the same topic share contexts).  Sentence vector =
    IDF-weighted mean of word vectors.  Unknown words (e.g. ERR_5021) have NO vector -> classic OOV weakness."""
    name = "Word2Vec (local)"
    def __init__(self, docs, doc_topics):
        from gensim.models import Word2Vec
        rng = np.random.default_rng(0); lex = {}
        for d, t in zip(docs, doc_topics): lex.setdefault(t, set()).update(w for w in tokens(d) if not w.startswith("err_"))
        lex = {t: sorted(((ws | EXTRA[t]) if SEED_SYNONYMS else ws) - GENERIC) for t, ws in lex.items()}
        gen = sorted(GENERIC)          # everyday words occur in EVERY context, so they carry no topic signal
        sents = []
        for t, ws in lex.items():
            for _ in range(700):
                s = list(rng.choice(ws, rng.integers(5, 9), replace=False)) + list(rng.choice(gen, 3))
                rng.shuffle(s); sents.append([str(x) for x in s])
        self.m = Word2Vec(sents, vector_size=64, window=6, min_count=1, sg=1, epochs=25, seed=1, workers=1)
        tf = TfidfVectorizer(stop_words="english").fit(docs)
        self.idf = dict(zip(tf.get_feature_names_out(), tf.idf_))
        self.D = self.encode(docs)
    def _vec(self, s):
        ws = [w for w in tokens(s) if w in self.m.wv]
        if not ws: return np.zeros(self.m.vector_size)
        return np.average([self.m.wv[w] for w in ws], axis=0, weights=[self.idf.get(w, 1.0) for w in ws])
    def encode(self, texts): return normalize(np.vstack([self._vec(t) for t in texts]))
    def scores(self, q):     return self.encode(q) @ self.D.T
    def doc_matrix(self):    return self.D @ self.D.T

class TransformerBackend:
    name = "Transformer (MiniLM)"
    def __init__(self, docs):
        from sentence_transformers import SentenceTransformer
        self.m = SentenceTransformer("all-MiniLM-L6-v2")
        self.D = self.encode(docs)
    def encode(self, texts): return self.m.encode(list(texts), normalize_embeddings=True)
    def scores(self, q):     return self.encode(q) @ self.D.T
    def doc_matrix(self):    return self.D @ self.D.T

SEED_SYNONYMS = True   # set False by --strict
# extra topic words so the local embedding has seen common synonyms (stands in for large-corpus pretraining)
EXTRA = {
 "cars": {"car", "vehicle", "engine", "repair", "fix", "start", "drive", "wheel", "motor", "auto", "stalled", "battery"},
 "pets": {"feline", "canine", "doggy", "cat", "dog", "vaccine", "shots", "inoculations", "young", "animal", "vet", "pet"},
 "cooking": {"meal", "dinner", "recipe", "cook", "delicious", "tasty", "kitchen", "food", "dish", "home", "ideas"},
 "health": {"unwell", "sick", "treatment", "medicine", "temperature", "doctor", "illness", "hospital", "cure", "pain"},
 "finance": {"save", "cash", "money", "spend", "wisely", "cheap", "pay", "cost", "price", "income", "earn"},
 "travel": {"airfare", "vacation", "trip", "overseas", "paperwork", "documents", "abroad", "tourist", "journey", "ticket"},
 "tech": {"computer", "acting", "software", "program", "app", "pc", "laptop", "network", "online", "error"},
}

GENERIC = {"need", "take", "use", "set", "get", "make", "keep", "give", "new", "low", "high", "good", "best", "really",
           "often", "very", "set", "strong", "regular", "valid", "early", "free", "long", "mix", "compare", "visited",
           "reduces", "reduce", "about", "every", "monthly", "daily", "avoid", "track", "grow", "enable", "turns"}

class Hybrid:
    def __init__(self, a, b): self.a, self.b = a, b; self.name = "Hybrid (TF-IDF+Emb)"
    def scores(self, q): return 0.5 * self.a.scores(q) + 0.5 * self.b.scores(q)
    def doc_matrix(self): return 0.5 * self.a.doc_matrix() + 0.5 * self.b.doc_matrix()

def build_backends(force=None):
    bs = {"tfidf": TfidfBackend(corpus)}
    emb = {}
    if force in (None, "word2vec", "all"): emb["word2vec"] = Word2VecBackend(corpus, topics)
    if force in (None, "transformer", "all"):
        try: emb["transformer"] = TransformerBackend(corpus)
        except Exception as e:
            if force == "transformer": raise SystemExit(f"Transformer backend unavailable: {type(e).__name__}: {e}\n"
                                                       "Install with: pip install sentence-transformers (needs internet to download the model).")
            print(f"[info] transformer backend not available ({type(e).__name__}); using offline Word2Vec only.")
    bs.update(emb)
    if emb:
        main = emb.get("transformer") or emb["word2vec"]
        bs["hybrid"] = Hybrid(bs["tfidf"], main)
    return bs

# ------------------------------------------------------------------ evaluation
def evaluate(backends):
    rows, detail = [], []
    for bname, b in backends.items():
        for q, rel, kind in QUERIES:
            s = b.scores([q])[0]
            order = np.argsort(-s, kind="stable")
            rank = next(i for i, d in enumerate(order, 1) if d in rel) if s.max() > 0 else len(s)
            top = order[0]; zero = s.max() <= 1e-9
            rows.append(dict(method=b.name, kind=kind, query=q, hit1=int((top in rel) and not zero), rr=1 / rank))
            detail.append(dict(method=b.name, query=q, kind=kind, top_score=round(float(s[top]), 3),
                               top_doc=("(no match: all scores 0)" if zero else corpus[top]), correct=bool((top in rel) and not zero)))
    return pd.DataFrame(rows), pd.DataFrame(detail)

def show(query, backends, top=3):
    print(f"\nQuery: {query!r}")
    for b in backends.values():
        s = b.scores([query])[0]; order = np.argsort(-s)[:top]
        print(f"  {b.name:<22}" + " | ".join(f"{s[i]:.2f} [{topics[i]}] {corpus[i][:42]}..." for i in order[:1]))
        for i in order[1:]: print(f"  {'':<22}{s[i]:.2f} [{topics[i]}] {corpus[i][:42]}...")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--query"); ap.add_argument("--top", type=int, default=3)
    ap.add_argument("--backend", choices=["word2vec", "transformer", "all"])
    ap.add_argument("--strict", action="store_true",
                    help="Word2Vec trained ONLY on words from the demo documents (no seeded synonym lists): no leakage, "
                         "but query words never seen in training are out-of-vocabulary")
    args = ap.parse_args()
    SEED_SYNONYMS = not args.strict
    if args.strict: OUT = os.path.join(OUT, "strict"); os.makedirs(OUT, exist_ok=True)
    B = build_backends(args.backend)
    if args.query: show(args.query, B, args.top); raise SystemExit

    res, detail = evaluate(B)
    summary = res.groupby(["method", "kind"]).agg(hit_at_1=("hit1", "mean"), MRR=("rr", "mean")).round(3).reset_index()
    overall = res.groupby("method").agg(hit_at_1=("hit1", "mean"), MRR=("rr", "mean")).round(3)
    order = [b.name for b in B.values()]
    print("=== Retrieval quality (higher is better) ===")
    print(summary.pivot(index="method", columns="kind", values=["hit_at_1", "MRR"]).loc[order].to_string())
    print("\nOverall:\n" + overall.loc[order].to_string())
    summary.to_csv(os.path.join(OUT, "benchmark_summary.csv"), index=False)
    detail.to_csv(os.path.join(OUT, "per_query_results.csv"), index=False)

    print("\n=== Side-by-side examples ===")
    for q in ["my computer is acting up", "feeling unwell and need treatment", "ERR_5021"]: show(q, B, 2)

    # ---- Fig 1: benchmark bars
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
    piv = res.groupby(["kind", "method"]).hit1.mean().unstack()[order]
    piv.plot.bar(ax=ax[0], rot=0); ax[0].set_title("Hit@1 by query type"); ax[0].set_ylim(0, 1.05); ax[0].legend(fontsize=8)
    piv2 = res.groupby(["kind", "method"]).rr.mean().unstack()[order]
    piv2.plot.bar(ax=ax[1], rot=0); ax[1].set_title("MRR by query type"); ax[1].set_ylim(0, 1.05); ax[1].legend(fontsize=8)
    plt.tight_layout(); plt.savefig(os.path.join(OUT, "benchmark.png"), dpi=130); plt.close()

    # ---- Fig 2: doc-doc similarity heatmaps (docs sorted by topic -> diagonal blocks = good semantic grouping)
    show_b = [B["tfidf"]] + [B[k] for k in ("word2vec", "transformer") if k in B]
    fig, ax = plt.subplots(1, len(show_b), figsize=(6 * len(show_b), 5.4))
    ax = np.atleast_1d(ax)
    for a, b in zip(ax, show_b):
        im = a.imshow(b.doc_matrix(), cmap="viridis", vmin=0, vmax=1); a.set_title(f"{b.name}: doc-doc cosine similarity")
        for edge in range(4, 28, 4): a.axhline(edge - .5, color="w", lw=.6); a.axvline(edge - .5, color="w", lw=.6)
        a.set_xticks(range(2, 28, 4)); a.set_xticklabels(DOCS.keys(), rotation=45, fontsize=8)
        a.set_yticks(range(2, 28, 4)); a.set_yticklabels(DOCS.keys(), fontsize=8)
    plt.colorbar(im, ax=ax.tolist(), shrink=.8); plt.savefig(os.path.join(OUT, "similarity_heatmaps.png"), dpi=130, bbox_inches="tight"); plt.close()

    # ---- Fig 3: score of the BEST relevant doc for each query (shows TF-IDF zeros)
    names = [q for q, _, _ in QUERIES]; x = np.arange(len(names)); w = .8 / len(B)
    fig, ax = plt.subplots(figsize=(13, 4.6))
    for i, b in enumerate(B.values()):
        sc = [b.scores([q])[0][list(rel)].max() for q, rel, _ in QUERIES]
        ax.bar(x + i * w, sc, w, label=b.name)
    ax.set_xticks(x + .4 - w / 2); ax.set_xticklabels(names, rotation=40, ha="right", fontsize=8)
    ax.set_ylabel("cosine score of best relevant doc"); ax.set_title("How strongly does each method 'see' the correct answer?")
    ax.legend(fontsize=8); plt.tight_layout(); plt.savefig(os.path.join(OUT, "query_scores.png"), dpi=130); plt.close()
    print("\nSaved reports/: benchmark.png, similarity_heatmaps.png, query_scores.png, benchmark_summary.csv, per_query_results.csv")
