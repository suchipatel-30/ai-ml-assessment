# Phase 3 — Vectors, Embeddings, and Classical ML

This phase contains vector and text-representation examples, an email-priority classifier, a customer-segmentation project, and a similarity-search demo.

## Requirements

- Python 3.10 or newer
- The similarity demo can use Word2Vec offline. The optional transformer backend downloads a model the first time it runs.

## Install and run all projects

From this directory:

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
bash run_all.sh
```

The script generates the sample datasets and writes outputs under each project's `reports/` directory. To run one project, follow its README:

- [Vector and text foundations](01_foundations/README.md)
- [Email-priority classifier](02_email_priority/README.md)
- [Customer segmentation](03_customer_segmentation/README.md)
- [Similarity search demo](04_similarity_demo/README.md)

## Data note

The email and customer datasets are synthetic. Their scores demonstrate the workflows and should not be treated as expected performance on real data.
