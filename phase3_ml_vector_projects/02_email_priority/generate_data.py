"""
Generates a realistic SYNTHETIC email dataset (data/emails.csv) with 3 priority classes.
Realism features: class imbalance, overlapping vocabulary ("urgent" appears in Low promos),
off-topic filler, mixed sender types and ~6% label noise, so the task is NOT trivially 100%.
To use your own data, create data/emails.csv with columns:
  subject, body, sender_type, num_recipients, is_reply, hour_sent, priority
"""
import random, os
import pandas as pd

SEED, N = 42, 3600
random.seed(SEED)

TOPICS = ["Q3 budget", "client onboarding", "release 4.2", "vendor contract", "payroll run",
          "data migration", "audit report", "marketing launch", "server upgrade", "hiring plan"]
CLIENTS = ["Acme Corp", "Globex", "Initech", "Umbrella Ltd", "Stark Industries"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

HIGH_SUBJ = ["URGENT: {t} needs your approval today", "Production outage - immediate action required",
             "Escalation from {c}: service down", "Action required by EOD: {t}",
             "Security alert: suspicious login on your account", "Contract signature needed before 5 PM",
             "Critical: {t} deadline is tomorrow", "{c} is threatening to cancel - call me now"]
HIGH_BODY = ["We need your decision on {t} within the next two hours or we miss the deadline.",
             "The system is down and customers are affected. Please join the incident call immediately.",
             "{c} has escalated to their VP. I need you to respond as soon as you see this.",
             "This is blocking the release. Please approve or reject asap.",
             "Failure to act today will result in penalties. Your sign-off is required now.",
             "Please call me right away, this cannot wait."]
MED_SUBJ = ["Weekly status update: {t}", "Please review draft: {t}", "Meeting rescheduled to {d}",
            "Question about invoice for {c}", "Feedback requested on {t} proposal",
            "Follow-up on {t}", "Agenda for {d} sync", "Can you share the numbers for {t}?"]
MED_BODY = ["Please review the attached draft and share feedback by end of the week.",
            "Here is the weekly update on {t}. No blockers, a few items need your input when you have time.",
            "Could we move our sync to {d}? Let me know what works for you.",
            "I had a question about the {c} invoice. Can you check when convenient?",
            "Sharing the agenda for {d}. Add anything you would like to discuss.",
            "When you get a chance, please send me the latest figures for {t}."]
LOW_SUBJ = ["Newsletter: top 10 productivity tips", "Company picnic RSVP", "Your order has shipped",
            "Webinar invitation: future of cloud", "Weekly digest from the engineering blog",
            "Flash sale: 20% off accessories", "FYI: office plants are being watered", "Thanks for attending!",
            "Last chance! Urgent offer inside", "New cafeteria menu for {d}"]
LOW_BODY = ["Join us for the annual picnic. Please RSVP whenever you can, no rush.",
            "Here are this week's top stories from our blog. Unsubscribe at any time.",
            "Your package is on its way. Track it using the link below.",
            "Save 20% on all items this weekend only. Click here to shop now!",
            "Just a heads up for your information, no action needed.",
            "Thanks for joining the webinar. Slides and recording are attached for later.",
            "The cafeteria menu for {d} is attached. Enjoy your lunch!"]
FILLER = ["Thanks!", "Best regards,", "Let me know if you have questions.", "Sent from my phone.",
          "Please see below.", "Hope you are doing well."]

# sender distribution per class (mild signal, NOT deterministic)
SENDERS = ["manager", "client", "teammate", "hr", "automated", "marketing"]
SENDER_W = {"High":   [.34, .30, .20, .04, .10, .02],
            "Medium": [.17, .12, .45, .08, .14, .04],
            "Low":    [.04, .02, .14, .16, .24, .40]}

def fill(s):
    return s.format(t=random.choice(TOPICS), c=random.choice(CLIENTS), d=random.choice(DAYS))

def make(label):
    subj_pool, body_pool = {"High": (HIGH_SUBJ, HIGH_BODY), "Medium": (MED_SUBJ, MED_BODY),
                            "Low": (LOW_SUBJ, LOW_BODY)}[label]
    subject = fill(random.choice(subj_pool))
    body = [fill(random.choice(body_pool)) for _ in range(random.randint(1, 3))]
    # vocabulary overlap / confusion: borrow a sentence from another class
    if random.random() < 0.18:
        other = random.choice([k for k in ("High", "Medium", "Low") if k != label])
        body.append(fill(random.choice({"High": HIGH_BODY, "Medium": MED_BODY, "Low": LOW_BODY}[other])))
    if random.random() < 0.5:
        body.append(random.choice(FILLER))
    random.shuffle(body)
    sender = random.choices(SENDERS, SENDER_W[label])[0]
    rec = max(1, int(random.gauss({"High": 2, "Medium": 4, "Low": 25}[label], 3 if label != "Low" else 15)))
    return dict(subject=subject, body=" ".join(body), sender_type=sender, num_recipients=rec,
                is_reply=int(random.random() < {"High": .45, "Medium": .5, "Low": .1}[label]),
                hour_sent=int(min(23, max(0, random.gauss({"High": 12, "Medium": 11, "Low": 14}[label], 5)))),
                priority=label)

rows = [make(random.choices(["High", "Medium", "Low"], [.2, .35, .45])[0]) for _ in range(N)]
df = pd.DataFrame(rows)

# ~6% label noise toward the adjacent priority (humans disagree on borderline mails)
adj = {"High": "Medium", "Medium": random.choice(["High", "Low"]), "Low": "Medium"}
noisy = df.sample(frac=0.06, random_state=SEED).index
df.loc[noisy, "priority"] = [random.choice(["High", "Medium", "Low"]) if random.random() < .3
                             else adj[p] for p in df.loc[noisy, "priority"]]

os.makedirs("data", exist_ok=True)
df.to_csv("data/emails.csv", index=False)
print("Saved data/emails.csv", df.shape); print(df.priority.value_counts(normalize=True).round(3))
