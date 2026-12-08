# Tasks 1 & 2 — Study Notes: Vectors, Metrics and Text Embeddings

Runnable companions: `vectors_and_metrics.py`, `text_representations.py`.

## 1. Vectors, cosine similarity, distance metrics

A **vector** is an ordered list of numbers = a point (or an arrow) in n-dimensional space. In ML, *anything* (a customer, an email, a word) becomes a vector so that "similar" turns into "close".

| Metric | Formula | Measures | Sensitive to length? | Typical use |
|---|---|---|---|---|
| Dot product | Σ aᵢbᵢ | direction **and** magnitude | yes | attention scores, ranking with normalised vectors |
| **Cosine similarity** | a·b / (‖a‖‖b‖) | angle only (−1…1) | **no** | text, embeddings, search |
| Cosine distance | 1 − cos | dissimilarity (0…2) | no | clustering text |
| **Euclidean (L2)** | √Σ(aᵢ−bᵢ)² | straight-line distance | yes | K-Means, numeric features |
| Manhattan (L1) | Σ|aᵢ−bᵢ| | grid distance | yes | sparse/high-dim, outlier-robust |
| Chebyshev (L∞) | max|aᵢ−bᵢ| | largest single-feature gap | yes | worst-case tolerance |

Key facts to remember
* Cosine ignores length: a short and a long document on the same topic have cosine ≈ 1 but a large Euclidean distance.
* For **L2-normalised** vectors: ‖a−b‖² = 2(1 − cos(a,b)), so Euclidean and cosine rank neighbours identically.
* **Scale matters** for Euclidean/K-Means (income in ₹ would swamp "visits per month") → standardise first (used in Project 2).
* **Curse of dimensionality**: in very high dimensions all points look equally far; this is why we reduce dimensions (SVD/PCA) or use dense embeddings.

## 2. Text representations

### TF-IDF (sparse, lexical)
* TF = how often a term appears in the document; IDF = log(N/df): rare terms count more, words like "the" count less.
* Vector length = vocabulary size (thousands), mostly zeros. Compare with cosine similarity.
* ✅ Fast, no training, interpretable, excellent for keyword/exact-term matching and strong baselines for classification.
* ❌ No meaning: "car" and "automobile" are unrelated dimensions; no word order; vocabulary mismatch yields similarity 0.

### Word2Vec (dense, static word embeddings)
* A shallow neural net (CBOW: predict word from context; **Skip-gram**: predict context from word) learns 50–300-dim vectors where words in similar contexts end up close ("distributional hypothesis").
* Sentence/document vector is usually the **average** of word vectors.
* ✅ Captures synonyms/analogies (king − man + woman ≈ queen), small and fast.
* ❌ One vector per word (no context: "bank" river vs money), averaging loses order, needs a large corpus or pretrained vectors, out-of-vocabulary words have no vector.

### Transformer embeddings (dense, contextual)
* Models such as BERT / Sentence-BERT / MiniLM / modern embedding APIs use self-attention so each token's vector depends on the **whole sentence**; pooling gives one sentence vector (384–1536 dims). Sentence-Transformers are trained contrastively so paraphrases land close together.
* ✅ Best semantic matching, handles paraphrase, polysemy, multilingual variants.
* ❌ Heavier (CPU/GPU, latency), less interpretable, can miss exact identifiers (error codes, SKUs) that TF-IDF/BM25 catches.

### Quick comparison
| | TF-IDF | Word2Vec | Transformer |
|---|---|---|---|
| Vector | sparse, vocab-sized | dense 50–300 | dense 384–1536 |
| Semantics | none | word-level, static | sentence-level, contextual |
| Context ("bank") | no | no | **yes** |
| Training | none | on your corpus / pretrained | pretrained (fine-tune optional) |
| Cost | very low | low | high |
| Best for | keywords, baselines, classification | small semantic tasks | semantic search, RAG, paraphrase |

**Practical rule:** start with TF-IDF as a baseline; move to embeddings when users phrase things differently from documents; in production, *hybrid* (TF-IDF/BM25 + embeddings) is often best. Project 3 demonstrates exactly this trade-off.
