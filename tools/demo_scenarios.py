
import sys, time, requests
URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5678/webhook/crisislens"
ONLY = [int(x) for x in sys.argv[2].split(",")] if len(sys.argv) > 2 else None
SCENARIOS = [
 ("0 U5 vie en danger", "URGENT: water is up to the ceiling, my grandmother cannot move and we are trapped on the first floor, please send a boat"),
 ("1 U3 dégâts graves", "The bridge on the main road collapsed after the flood, the road is cut but nobody is hurt"),
 ("2 U1 soutien",       "Thoughts and prayers to everyone affected by the floods"),
 ("3 spam / douteux",   "WIN a free phone!!! click here http://bit.ly/xxx #flood #giveaway"),
 ("4 incendie",         "Huge wildfire behind our village, flames are 100 m from the houses, children are still here, smoke everywhere"),
 ("5 doublon A",        "Street flooded near the school, water 1 meter high, cars floating"),
 ("6 doublon B",        "Street flooded near the school, water 1 meter high, cars floating"),
 ("7 doublon C",        "Water 1 meter high near the school, cars are floating, street flooded"),
]
for k, (name, text) in enumerate(SCENARIOS):
    if ONLY is not None and k not in ONLY: continue
    t0 = time.time()
    try:
        r = requests.post(URL, data={"text": text, "chat_id": "demo"}, timeout=900)
        j = r.json() if r.ok else {}
        d = j.get("dispatch", {})
        print(f"{name:20s} -> HTTP {r.status_code} | statut={j.get('status')} | U{d.get('urgency')} {d.get('team')} "
              f"| doublon={j.get('duplicate')} | {time.time() - t0:.0f}s")
        if not r.ok: print("   ", r.text[:300])
    except Exception as e:
        print(f"{name:20s} -> ERREUR {e}")
    time.sleep(3)