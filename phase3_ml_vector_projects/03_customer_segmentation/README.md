# Customer Segmentation

Uses K-Means to group customers from recency, frequency, spend, tenure, discount use, and return rate. The included dataset is synthetic.

## Run

Install the shared requirements from the Phase 3 directory. Then, from this folder:

```bash
python -m pip install -r ../requirements.txt
python generate_data.py
python segment.py
```

To use your own data, replace `data/customers.csv` with columns `customer_id`, `recency_days`, `frequency`, `monetary`, `tenure_months`, `discount_share`, and `return_rate`. `true_group` is optional and is used only for a synthetic-data sanity check.

## Outputs

`segment.py` selects a cluster count, assigns descriptive segment names, and writes profiles, plots, and a business playbook under `reports/`. The segment names and actions are rule-based suggestions; review them against real customer data before using them.
