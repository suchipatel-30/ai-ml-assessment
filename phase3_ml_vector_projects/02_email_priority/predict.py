"""Score new emails with the trained model.
Usage:
  python predict.py                       # runs built-in examples
  python predict.py "Subject" "Body text" [sender_type] [num_recipients] [is_reply] [hour_sent]
"""
import sys, warnings, numpy as np, pandas as pd, joblib
warnings.filterwarnings("ignore")
model = joblib.load("models/email_priority_model.joblib")

def predict(subject, body, sender="teammate", n_rec=3, is_reply=0, hour=10):
    row = pd.DataFrame([dict(text=f"{subject} \n {body}", sender_type=sender,
                             log_recipients=np.log1p(n_rec), is_reply=is_reply, hour_sent=hour)])
    return model.predict(row)[0]

if len(sys.argv) >= 3:
    a = sys.argv
    print(predict(a[1], a[2], a[3] if len(a) > 3 else "teammate", int(a[4]) if len(a) > 4 else 3,
                  int(a[5]) if len(a) > 5 else 0, int(a[6]) if len(a) > 6 else 10))
else:
    demo = [("URGENT: server down", "Customers are affected. Join the incident call immediately.", "manager", 2, 0, 9),
            ("Weekly status update: release 4.2", "Please review the draft when you get a chance.", "teammate", 4, 0, 11),
            ("Flash sale: 20% off", "Save now! Unsubscribe at any time.", "marketing", 300, 0, 15)]
    for d in demo:
        print(f"{predict(*d):<7} <- {d[0]}")
