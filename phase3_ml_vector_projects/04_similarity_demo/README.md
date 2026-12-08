# Similarity Search Demo

Compares TF-IDF, Word2Vec, transformer embeddings, and a hybrid score for ranking documents against a query.

## Run

Install the shared requirements from the Phase 3 directory. Then, from this folder:

```bash
python -m pip install -r ../requirements.txt
python similarity_demo.py
python similarity_demo.py --query "my computer is acting up" --top 3
```

The default benchmark uses TF-IDF and offline Word2Vec. To try transformer embeddings, install `sentence-transformers` and run:

```bash
python -m pip install sentence-transformers
python similarity_demo.py --backend transformer
```

The first transformer run downloads a model. Use `--strict` to run Word2Vec without its seeded synonym corpus.

## Outputs and caveat

Benchmark tables and plots are written under `reports/`. This is a small demonstration dataset, not a general retrieval benchmark. The offline Word2Vec corpus includes seeded synonyms, so its semantic score is illustrative rather than a reliable estimate of real-world performance.
