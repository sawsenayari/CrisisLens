# src/build_sft.py   —   python -m src.build_sft
import json, random
from .data_prep import load_humaid
from .config import DATA
URG = {"injured_or_dead_people": 5, "requests_or_urgent_needs": 4, "missing_or_found_people": 4,
       "infrastructure_and_utility_damage": 3, "displaced_people_and_evacuations": 3,
       "rescue_volunteering_or_donation_effort": 2, "caution_and_advice": 2,
       "other_relevant_information": 2, "sympathy_and_support": 1, "not_humanitarian": 1}
rows = []
for _, r in load_humaid()["train"].sample(8000, random_state=0).iterrows():
    t, lab = r["tweet_text"], r["class_label"]
    rows.append({"prompt": f"Classify this disaster tweet into one humanitarian category.\nTweet: {t}\nCategory:", "completion": f" {lab}"})
    rows.append({"prompt": f"Rate the urgency (1-5) of this disaster tweet for rescue teams.\nTweet: {t}\nUrgency:", "completion": f" {URG.get(lab, 2)}"})
random.shuffle(rows)
with open(DATA/"sft_humaid.jsonl", "w", encoding="utf-8") as f:
    for x in rows: f.write(json.dumps(x, ensure_ascii=False) + "\n")