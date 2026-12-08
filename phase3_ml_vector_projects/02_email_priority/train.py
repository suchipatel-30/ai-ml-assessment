"""
Project 1 - Email Priority Prediction (High / Medium / Low)
Pipeline: TF-IDF (word 1-2grams + char 3-5grams) + metadata -> classifier.
Evaluation: macro-F1 (primary: classes are imbalanced), per-class P/R/F1, confusion matrix.
Run: python generate_data.py && python train.py
"""
import json, os, warnings
import numpy as np, pandas as pd, joblib
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, seaborn as sns
from sklearn.model_selection import train_test_split, StratifiedKFold, cross_val_score
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline, FeatureUnion
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import OneHotEncoder, StandardScaler, FunctionTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC
from sklearn.naive_bayes import ComplementNB
from sklearn.dummy import DummyClassifier
from sklearn.metrics import (classification_report, confusion_matrix, f1_score,
                             accuracy_score, ConfusionMatrixDisplay)
warnings.filterwarnings("ignore")
SEED = 42
LABELS = ["High", "Medium", "Low"]            # ordered by priority
os.makedirs("reports", exist_ok=True); os.makedirs("models", exist_ok=True)

df = pd.read_csv("data/emails.csv")
df["text"] = (df["subject"].fillna("") + " \n " + df["body"].fillna(""))
df["log_recipients"] = np.log1p(df["num_recipients"])
X, y = df[["text", "sender_type", "log_recipients", "is_reply", "hour_sent"]], df["priority"]
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, stratify=y, random_state=SEED)
print(f"train={len(X_train)} test={len(X_test)}  class share:\n{y.value_counts(normalize=True).round(3)}\n")

def text_features():
    return FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, lowercase=True)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=3, sublinear_tf=True)),
    ])

def make_pre(use_meta=True):
    tr = [("text", text_features(), "text")]
    if use_meta:
        tr += [("sender", OneHotEncoder(handle_unknown="ignore"), ["sender_type"]),
               ("num", StandardScaler(), ["log_recipients", "is_reply", "hour_sent"])]
    return ColumnTransformer(tr)

def make_model(clf, use_meta=True):
    return Pipeline([("pre", make_pre(use_meta)), ("clf", clf)])

candidates = {
    "Majority baseline":            (DummyClassifier(strategy="most_frequent"), True),
    "ComplementNB (text only)":     (ComplementNB(), False),
    "LogReg (text only)":           (LogisticRegression(max_iter=2000, class_weight="balanced", C=5), False),
    "LinearSVC (text+meta)":        (LinearSVC(class_weight="balanced", C=0.5), True),
    "LogReg (text+meta)":           (LogisticRegression(max_iter=2000, class_weight="balanced", C=5), True),
}

# ---- model selection with 5-fold CV on the TRAIN split only (test set stays untouched) ----
cv = StratifiedKFold(5, shuffle=True, random_state=SEED)
rows = []
for name, (clf, meta) in candidates.items():
    m = make_model(clf, meta)
    if name.startswith("ComplementNB"):      # NB needs non-negative features -> text only, no scaler
        m = Pipeline([("pre", ColumnTransformer([("text", text_features(), "text")])), ("clf", clf)])
    s = cross_val_score(m, X_train, y_train, cv=cv, scoring="f1_macro", n_jobs=-1)
    rows.append(dict(model=name, cv_f1_macro_mean=s.mean(), cv_f1_macro_std=s.std()))
    print(f"{name:<28} CV macro-F1 = {s.mean():.4f} +/- {s.std():.4f}")
cmp = pd.DataFrame(rows).sort_values("cv_f1_macro_mean", ascending=False)
cmp.to_csv("reports/model_comparison.csv", index=False)
best_name = cmp.iloc[0]["model"]; print("\nSelected by CV:", best_name)

best_clf, best_meta = candidates[best_name]
final = make_model(best_clf, best_meta)
final.fit(X_train, y_train)

# ---- final, one-time evaluation on the held-out test set ----
pred = final.predict(X_test)
macro = f1_score(y_test, pred, average="macro", labels=LABELS)
weighted = f1_score(y_test, pred, average="weighted", labels=LABELS)
acc = accuracy_score(y_test, pred)
rep = classification_report(y_test, pred, labels=LABELS, digits=3)
print("\n=== TEST SET ===\n" + rep)
print(f"macro-F1={macro:.4f}  weighted-F1={weighted:.4f}  accuracy={acc:.4f}")
open("reports/classification_report.txt", "w").write(f"Model: {best_name}\n\n{rep}\n"
        f"macro-F1={macro:.4f}\nweighted-F1={weighted:.4f}\naccuracy={acc:.4f}\n")
json.dump(dict(model=best_name, macro_f1=macro, weighted_f1=weighted, accuracy=acc,
               per_class_f1=dict(zip(LABELS, f1_score(y_test, pred, average=None, labels=LABELS)))),
          open("reports/metrics.json", "w"), indent=2)

# ---- confusion matrix (counts + row-normalised recall view) ----
cm = confusion_matrix(y_test, pred, labels=LABELS)
fig, ax = plt.subplots(1, 2, figsize=(12, 4.8))
ConfusionMatrixDisplay(cm, display_labels=LABELS).plot(ax=ax[0], cmap="Blues", colorbar=False)
ax[0].set_title(f"Confusion matrix (counts)\n{best_name}")
sns.heatmap(cm / cm.sum(1, keepdims=True), annot=True, fmt=".2f", cmap="Blues", cbar=False,
            xticklabels=LABELS, yticklabels=LABELS, ax=ax[1])
ax[1].set_title("Row-normalised (= recall per true class)"); ax[1].set_xlabel("Predicted"); ax[1].set_ylabel("True")
plt.tight_layout(); plt.savefig("reports/confusion_matrix.png", dpi=140); plt.close()

# ---- cost-aware view: how bad are the mistakes? ----
order = {l: i for i, l in enumerate(LABELS)}
gap = np.abs(np.array([order[a] for a in y_test]) - np.array([order[b] for b in pred]))
print(f"\nExact: {(gap==0).mean():.1%} | off by one level: {(gap==1).mean():.1%} | High<->Low flips: {(gap==2).mean():.1%}")
hi_missed = ((y_test.values == "High") & (pred != "High")).sum() / (y_test == "High").sum()
print(f"Urgent mails NOT flagged High (miss rate): {hi_missed:.1%}")

# ---- interpretability: strongest words per class (word-only LogReg, easy to read) ----
vec = TfidfVectorizer(ngram_range=(1, 1), min_df=3, sublinear_tf=True, stop_words="english")
lr = LogisticRegression(max_iter=2000, class_weight="balanced", C=2).fit(vec.fit_transform(X_train["text"]), y_train)
feat = np.array(vec.get_feature_names_out()); classes = list(lr.classes_)
with open("reports/top_features.txt", "w") as f:
    for lab in LABELS:
        f.write(f"{lab:<7}: {', '.join(feat[np.argsort(lr.coef_[classes.index(lab)])[::-1][:12]])}\n")
print("\nTop words per class:\n" + open("reports/top_features.txt").read())

joblib.dump(final, "models/email_priority_model.joblib")
print("Saved model -> models/email_priority_model.joblib")
