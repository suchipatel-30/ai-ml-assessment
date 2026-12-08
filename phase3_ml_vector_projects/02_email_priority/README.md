# Email Priority Classifier

Trains a three-class classifier to label emails as High, Medium, or Low priority. The included data is synthetic; use your own labeled data before relying on predictions.

## Run

Install the shared requirements from the Phase 3 directory. Then, from this folder:

```bash
python -m pip install -r ../requirements.txt
python generate_data.py
python train.py
python predict.py
```

To classify an email:

```bash
python predict.py "Server is down" "Please investigate now" manager 2 0 9
```

Arguments are subject, body, sender type, recipient count, reply flag, and hour sent. Valid sender types are `manager`, `client`, `teammate`, `hr`, `automated`, and `marketing`.

## Outputs

`train.py` saves the model under `models/` and metrics, a confusion matrix, and feature summaries under `reports/`. The primary metric is macro-F1 because the generated classes are imbalanced.
