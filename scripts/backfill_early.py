"""Eenmalig (21-12-2026): vroege papieren bets voor events vóór de start van de 'early'-strategie,
gereconstrueerd uit de git-historie van docs/data/site.json. Per versie van het dashboard wordt dezelfde
regel toegepast als in de site (edge >= 3%, Unibet-prijs, positieve ¼ Kelly, max 2% per bet, 6% per event);
de eerste versie waarin een gevecht 'inzetten' gaf, telt. Niets van later wordt gebruikt.

    .venv/bin/python scripts/backfill_early.py ufc-fn-2026-12-05 ufc-335
"""
import json
import subprocess
import sys
from datetime import datetime

sys.path.insert(0, ".")
from src import db  # noqa: E402

EDGE, KELLY, MAX_BET, MAX_EVENT, BANK = 0.03, 0.25, 0.02, 0.06, 1000.0
dec = lambda o: 1 + o / 100 if o > 0 else 1 + 100 / abs(o)


def advice(f):
    oi = f.get("odds_info") or {}
    if f.get("p_final") is None or f.get("odds_a") is None or oi.get("kind") != "sportsbooks" or not oi.get("bet_odds"):
        return None
    a, b = 1 / dec(f["odds_a"]), 1 / dec(f["odds_b"])
    mkt, p = a / (a + b), f["p_final"]
    side_a = p - mkt >= 0
    edge, pp = abs(p - mkt), (p if side_a else 1 - p)
    d = dec(oi["bet_odds"][0] if side_a else oi["bet_odds"][1])
    k = ((d - 1) * pp - (1 - pp)) / (d - 1)
    stake = max(0.0, min(k * KELLY, MAX_BET)) * BANK
    if edge < EDGE or pp * d - 1 <= 0 or stake <= 0:
        return None
    return {"side_a": side_a, "dec": d, "prob": pp, "stake": round(stake, 2)}


def main(event_ids):
    commits = subprocess.run(["git", "log", "--reverse", "--format=%h", "--", "docs/data/site.json"],
                             capture_output=True, text=True, check=True).stdout.split()
    con = db.connect()
    con.execute("ALTER TABLE bets ADD COLUMN IF NOT EXISTS strategy VARCHAR")
    preds = con.execute("SELECT fight_id, model_version, fighter_a_id, fighter_b_id, fighter_a_name, fighter_b_name "
                        "FROM predictions WHERE locked_at IS NOT NULL").df().set_index("fight_id")
    placed, ev_stake = {}, {}
    for c in commits:
        try:
            site = json.loads(subprocess.run(["git", "show", f"{c}:docs/data/site.json"], capture_output=True,
                                             text=True, check=True).stdout)
        except (subprocess.CalledProcessError, json.JSONDecodeError):
            continue
        when = site["meta"]["generated_at"]
        for e in site["events"]:
            if e.get("id") not in event_ids:
                continue
            for f in e["fights"]:
                if f.get("locked") or f["id"] in placed or f["id"] not in preds.index:
                    continue
                adv = advice(f)
                if not adv:
                    continue
                room = MAX_EVENT * BANK - ev_stake.get(e["id"], 0)
                stake = round(min(adv["stake"], room), 2)
                if stake <= 0:
                    continue
                p = preds.loc[f["id"]]
                placed[f["id"]] = {
                    "bet_id": f"{f['id']}-{p.model_version}-early", "fight_id": f["id"], "model_version": p.model_version,
                    "placed_at": datetime.fromisoformat(when), "pick_id": p.fighter_a_id if adv["side_a"] else p.fighter_b_id,
                    "pick_name": p.fighter_a_name if adv["side_a"] else p.fighter_b_name, "odds_taken": adv["dec"],
                    "prob": adv["prob"], "stake": stake, "result": "open", "strategy": "early",
                    "note": f"achteraf gereconstrueerd uit dashboard-versie {c}"}
                ev_stake[e["id"]] = ev_stake.get(e["id"], 0) + stake
    for b in placed.values():
        con.execute(f"INSERT OR REPLACE INTO bets ({', '.join(b)}) VALUES ({', '.join('?' * len(b))})", list(b.values()))
        print(f"  {b['placed_at']:%d-%m %H:%M}  {b['pick_name']:<20} @ {b['odds_taken']:.2f}  €{b['stake']:.2f}")
    print(f"{len(placed)} vroege bets vastgelegd")


if __name__ == "__main__":
    main(sys.argv[1:])
