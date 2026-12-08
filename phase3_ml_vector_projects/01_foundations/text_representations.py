"""
Task 2 - TF-IDF vs Word2Vec vs Transformer embeddings (runnable intuition).
Run: python 01_foundations/text_representations.py
(Transformer part runs only if `sentence-transformers` is installed and the model can be downloaded.)
"""
import math, warnings
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
warnings.filterwarnings("ignore")

docs = ["the cat sat on the mat",
        "the dog chased the cat",
        "dogs and cats are pets",
        "stock markets fell sharply today"]

print("=== A. TF-IDF from scratch, verified against scikit-learn ===")
tok = [d.split() for d in docs]
vocab = sorted({w for t in tok for w in t})
N = len(docs)
df = {w: sum(w in t for t in tok) for w in vocab}
idf = {w: math.log((1 + N) / (1 + df[w])) + 1 for w in vocab}          # sklearn's smoothed idf
def tfidf_vec(t):
    v = np.array([t.count(w) * idf[w] for w in vocab], float)
    return v / np.linalg.norm(v)                                          # L2 norm (sklearn default)
mine = np.vstack([tfidf_vec(t) for t in tok])
sk = TfidfVectorizer(token_pattern=r"(?u)\b\w+\b").fit(docs)
print("vocab matches sklearn:", sorted(sk.vocabulary_) == vocab)
print("max abs diff vs sklearn:", float(np.abs(mine - sk.transform(docs).toarray()[:, [sk.vocabulary_[w] for w in vocab]]).max()))
print("idf('the')=%.3f  idf('stock')=%.3f   -> rare words get higher weight\n" % (idf["the"], idf["stock"]))

print("=== B. TF-IDF limitation: no notion of meaning ===")
X = TfidfVectorizer().fit_transform(["the car is fast", "the automobile is quick", "the car is red"])
print("cos(car-fast , automobile-quick) = %.3f   (synonyms, but only 'the','is' overlap)" % (X[0] @ X[1].T).toarray()[0, 0])
print("cos(car-fast , car-red)          = %.3f   (shares the word 'car')\n" % (X[0] @ X[2].T).toarray()[0, 0])

print("=== C. Word2Vec (skip-gram) trained on a toy corpus ===")
try:
    from gensim.models import Word2Vec
    rng = np.random.default_rng(1)
    animals = ["cat", "dog", "rabbit", "hamster"]; foods = ["apple", "bread", "cheese", "rice"]
    a_ctx = ["pet", "fur", "cute", "plays", "sleeps"]; f_ctx = ["eat", "tasty", "fresh", "cook", "meal"]
    sents = []
    for _ in range(1500):
        if rng.random() < .5:
            sents.append([str(rng.choice(animals))] + [str(x) for x in rng.choice(a_ctx, 3)])
        else:
            sents.append([str(rng.choice(foods))] + [str(x) for x in rng.choice(f_ctx, 3)])
    w2v = Word2Vec(sents, vector_size=30, window=3, min_count=1, sg=1, epochs=30, seed=1, workers=1)
    print("most_similar('cat'):", [(str(w), round(float(s), 2)) for w, s in w2v.wv.most_similar("cat", topn=3)])
    print("sim(cat,dog)=%.2f   sim(cat,bread)=%.2f  -> words used in similar CONTEXTS get similar vectors"
          % (w2v.wv.similarity("cat", "dog"), w2v.wv.similarity("cat", "bread")))
    print("Sentence vector = mean of word vectors (loses word order, one vector per word regardless of context).\n")
except Exception as e:
    print("gensim unavailable:", e, "\n")

print("=== D. Transformer sentence embeddings (contextual) ===")
try:
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer("all-MiniLM-L6-v2")
    E = m.encode(["I deposited money at the bank", "She sat on the river bank", "I opened a savings account"],
                 normalize_embeddings=True)
    print("cos(bank=finance, savings account) = %.3f" % float(E[0] @ E[2]))
    print("cos(bank=river  , savings account) = %.3f   -> same word 'bank', different vectors (context-aware)" % float(E[1] @ E[2]))
except Exception as e:
    print("Skipped (install `sentence-transformers` + internet for first download):", type(e).__name__)
