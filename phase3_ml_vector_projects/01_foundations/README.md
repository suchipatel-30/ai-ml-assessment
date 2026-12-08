# Vector and Text Representation Foundations

Runnable examples and notes covering vector distances, TF-IDF, Word2Vec, and transformer embeddings.

## Run

Install the shared Phase 3 requirements from the project directory, then run from this folder:

```bash
python -m pip install -r ../requirements.txt
python vectors_and_metrics.py
python text_representations.py
```

`vectors_and_metrics.py` writes `reports/metrics_geometry.png`. Transformer embeddings are optional; install `sentence-transformers` to run that part of `text_representations.py`. The first transformer run downloads its model.

## Files

- `NOTES.md` explains the concepts and when to use each representation.
- `vectors_and_metrics.py` demonstrates cosine, Euclidean, Manhattan, and other distances.
- `text_representations.py` compares TF-IDF, Word2Vec, and optional transformer embeddings.
